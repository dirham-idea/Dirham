"""
Live accuracy + feature eval for the configured LLM provider (PRD FR-AI-11,
issue #63 §8.4–8.6). Drives the REAL running stack over HTTP — the same
endpoints the UI calls — with the synthetic fixtures in
tests/fixtures/brev_eval/, then scores the results against expected.json.

This calls a real model, so it is never part of `make test`/CI (NFR-10).
Only the pure scoring helpers below are unit-tested
(tests/unit/test_brev_eval_scoring.py).

It registers a throwaway account (random email/password, never printed or
stored), and deletes every contract and archives every policy it created
before exiting, pass or fail.

Run with: uv run python scripts/brev_eval.py [--api http://localhost:8000]
Exit code 0 only if every check passes.
"""
import argparse
import asyncio
import json
import re
import secrets
import sys
import time
import unicodedata
from pathlib import Path
from typing import Optional

import httpx

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "brev_eval"
ARABIC_INDIC = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
ARABIC_DIACRITICS = re.compile(r"[\u064B-\u0652\u0670\u0640]")
EDGE_PUNCT = " \t\n\r.;:,،؛-–—\"'“”‘’()"


# --- pure scoring helpers (unit-tested, no network) ---------------------------


def normalize_text(text: Optional[str]) -> str:
    """Whitespace-collapsed, quote-unified, edge-punctuation-trimmed text.
    The segmenter is told to "trim whitespace or extra punctuation", so a
    clause copied verbatim may lose a trailing ';' or '.' — that's not a
    transcription error and mustn't fail the verbatim check."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    # Arabic harakat (incl. tanween, e.g. وفقاً -> وفقا) and tatweel are
    # optional orthography: the model routinely drops them while copying the
    # words exactly, and they don't change a clause's meaning.
    text = ARABIC_DIACRITICS.sub("", text)
    text = text.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    text = re.sub(r"\s+", " ", text)
    return text.strip(EDGE_PUNCT)


def normalize_clause_id(clause_id) -> str:
    """'٥' -> '5', '4.2.' -> '4.2', '(a)' -> 'a', 'Clause 9.2' -> '9.2'."""
    cid = str(clause_id or "").translate(ARABIC_INDIC).strip()
    cid = re.sub(r"^(clause|section|article|البند|المادة)\s*", "", cid, flags=re.IGNORECASE)
    return cid.strip(EDGE_PUNCT).lower()


def score_extraction(expected: dict, extracted_clauses: list[dict], source_text: str) -> dict:
    """
    - every expected clause id is present, and its key text appears verbatim
      in the clause with that id
    - every `text_only` fragment appears verbatim somewhere (sub-items like
      (a)/(b) may legitimately be split out or kept inside their parent)
    - no invented clause: every extracted clause's text is a substring of
      the source contract
    """
    by_id: dict[str, str] = {}
    for c in extracted_clauses:
        cid = normalize_clause_id(c.get("clause_id"))
        by_id[cid] = (by_id.get(cid, "") + " " + normalize_text(c.get("text"))).strip()
    all_text = " ".join(by_id.values())
    source = normalize_text(source_text)

    missing_ids, not_verbatim = [], []
    for cid, key_text in expected["clauses"].items():
        norm_id = normalize_clause_id(cid)
        if norm_id not in by_id:
            missing_ids.append(cid)
        elif normalize_text(key_text) not in by_id[norm_id]:
            not_verbatim.append(cid)

    missing_fragments = [f for f in expected.get("text_only", []) if normalize_text(f) not in all_text]
    invented = [
        c.get("clause_id")
        for c in extracted_clauses
        if normalize_text(c.get("text")) and normalize_text(c.get("text")) not in source
    ]
    total = len(expected["clauses"])
    found = total - len(missing_ids) - len(not_verbatim)
    return {
        "clauses_expected": total,
        "clauses_ok": found,
        "missing_ids": missing_ids,
        "not_verbatim": not_verbatim,
        "missing_fragments": missing_fragments,
        "invented_clauses": invented,
        "passed": not (missing_ids or not_verbatim or missing_fragments or invented),
    }


def score_compliance(
    expected_violations: list[dict],
    findings: list[dict],
    real_clause_ids: list[str],
    allowed_policy_names: list[str],
) -> dict:
    """Every planted violation must be found (right clause id AND right
    policy name); no finding may cite a clause id or policy name that
    doesn't exist."""
    real_ids = {normalize_clause_id(c) for c in real_clause_ids}
    allowed = {p.lower() for p in allowed_policy_names}

    def finding_clause_ids(f):
        return {normalize_clause_id(a.get("clause_id")) for a in (f.get("affected_clauses") or [])}

    def finding_policies(f):
        return {(p.get("policy_name") or "").strip().lower() for p in (f.get("policy_violations") or [])} - {""}

    missed = []
    for v in expected_violations:
        cid, policy = normalize_clause_id(v["clause_id"]), v["policy"].lower()
        if not any(cid in finding_clause_ids(f) and policy in finding_policies(f) for f in findings):
            missed.append(v)

    invented_clause_ids = sorted({cid for f in findings for cid in finding_clause_ids(f)} - real_ids - {""})
    invented_policies = sorted({p for f in findings for p in finding_policies(f)} - allowed)
    return {
        "violations_expected": len(expected_violations),
        "violations_found": len(expected_violations) - len(missed),
        "missed": missed,
        "invented_clause_ids": invented_clause_ids,
        "invented_policy_names": invented_policies,
        "findings_total": len(findings),
        "passed": not (missed or invented_clause_ids or invented_policies),
    }


# --- live driver ---------------------------------------------------------------


class Eval:
    def __init__(self, api: str, timeout: float):
        self.client = httpx.AsyncClient(base_url=api, timeout=timeout)
        self.report: dict = {"checks": {}, "latency_s": {}}
        self.contract_ids: list[str] = []
        self.policy_ids: list[str] = []

    def check(self, name: str, passed: bool, **detail):
        self.report["checks"][name] = {"passed": bool(passed), **detail}
        mark = "✓" if passed else "✗"
        print(f"  {mark} {name}" + (f" — {json.dumps(detail, ensure_ascii=False)}" if detail and not passed else ""))

    async def wait_job(self, job_id: str, limit_s: float) -> dict:
        started = time.monotonic()
        while time.monotonic() - started < limit_s:
            job = (await self.client.get(f"/jobs/{job_id}")).json()
            if job.get("status") in ("completed", "failed"):
                return job
            await asyncio.sleep(3)
        return {"status": "timeout"}

    async def run(self, expected: dict) -> bool:
        c = self.client
        email = f"brev-eval-{secrets.token_hex(4)}@example.com"
        res = await c.post("/auth/register", json={"email": email, "password": secrets.token_urlsafe(16), "full_name": "Brev Eval"})
        res.raise_for_status()

        health = (await c.get("/health/llm")).json()
        self.report["health"] = {k: health.get(k) for k in ("provider", "active")}
        self.check("health: active provider", health.get("active") is not None, active=health.get("active"))

        # Policies (embeddings stay on local Ollama — this also proves indexing works).
        for p in expected["policies"]:
            res = await c.post("/templates/", json={**p, "status": "active"})
            self.check(f"policy created+indexed: {p['name']}", res.status_code == 200, status=res.status_code)
            if res.status_code == 200:
                self.policy_ids.append(res.json()["id"])
        allowed_names = [p["name"] for p in expected["policies"]]

        all_ok = True
        for spec in expected["contracts"]:
            label = spec["file"]
            source = (FIXTURES / spec["file"]).read_text(encoding="utf-8")
            res = await c.post("/contract/upload-contract", data={"content": source, "name": spec["name"]})
            res.raise_for_status()
            contract_id = res.json().get("_id") or res.json().get("id")
            self.contract_ids.append(contract_id)

            started = time.monotonic()
            job_id = (await c.post(f"/contract/{contract_id}/extract-clauses")).json()["job_id"]
            job = await self.wait_job(job_id, 900)
            self.report["latency_s"][f"extraction {label}"] = round(time.monotonic() - started, 1)
            self.check(f"extraction job completed: {label}", job.get("status") == "completed", error=job.get("error"))
            contract = (await c.get(f"/contract/{contract_id}")).json()
            clauses = contract.get("clauses") or []

            ex = score_extraction(spec, clauses, source)
            self.report[f"extraction {label}"] = ex
            self.check(f"extraction accuracy: {label} ({ex['clauses_ok']}/{ex['clauses_expected']})", ex["passed"],
                       missing=ex["missing_ids"], not_verbatim=ex["not_verbatim"],
                       fragments=ex["missing_fragments"], invented=ex["invented_clauses"])
            self.check(f"category: {label}", contract.get("category") == spec["category"],
                       got=contract.get("category"), want=spec["category"])

            started = time.monotonic()
            res = await c.post(f"/contract/{contract_id}/compliance-check", json={"policy_ids": self.policy_ids})
            job = await self.wait_job(res.json()["job_id"], 1200) if res.status_code == 202 else {"status": f"http {res.status_code}"}
            self.report["latency_s"][f"compliance {label}"] = round(time.monotonic() - started, 1)
            self.check(f"compliance job completed: {label}", job.get("status") == "completed", error=job.get("error"))
            contract = (await c.get(f"/contract/{contract_id}")).json()
            comp = score_compliance(spec["violations"], contract.get("risks") or [],
                                    [cl.get("clause_id") for cl in clauses], allowed_names)
            self.report[f"compliance {label}"] = comp
            self.check(f"compliance accuracy: {label} ({comp['violations_found']}/{comp['violations_expected']})",
                       comp["passed"], missed=comp["missed"], invented_ids=comp["invented_clause_ids"],
                       invented_policies=comp["invented_policy_names"])
            self.check(f"status stays human-owned: {label}", contract.get("status") == "under_review", got=contract.get("status"))
            all_ok = all_ok and ex["passed"] and comp["passed"]

        en_id = self.contract_ids[0]

        # Compliance WITHOUT selected policies: the knowledge-search tool path
        # plus the risk agent's check_external_web_data tool.
        started = time.monotonic()
        res = await c.post(f"/contract/{en_id}/compliance-check", json={})
        job = await self.wait_job(res.json()["job_id"], 1200) if res.status_code == 202 else {"status": f"http {res.status_code}"}
        self.report["latency_s"]["compliance (tool path, no policies)"] = round(time.monotonic() - started, 1)
        self.check("compliance tool path (no policies) completed", job.get("status") == "completed", error=job.get("error"))

        # Clause regeneration: returns a proposal, saves nothing.
        before = (await c.get(f"/contract/{en_id}")).json()
        finding_ids = {f.get("finding_id") for f in before.get("risks") or []}
        started = time.monotonic()
        res = await c.post(f"/contract/{en_id}/clauses/4.2/regenerate")
        self.report["latency_s"]["regeneration"] = round(time.monotonic() - started, 1)
        regen = res.json() if res.status_code == 200 else {}
        after = (await c.get(f"/contract/{en_id}")).json()
        self.check("regeneration returns text + rationale", bool(regen.get("text")) and bool(regen.get("rationale")), status=res.status_code)
        self.check("regeneration cites only real finding ids", set(regen.get("addressed_finding_ids") or []) <= finding_ids,
                   extra=sorted(set(regen.get("addressed_finding_ids") or []) - finding_ids))
        self.check("regeneration saves nothing", after.get("version") == before.get("version"))

        # Suggestions, non-streaming and streaming.
        body = {"content": (FIXTURES / "contract_en.txt").read_text(encoding="utf-8")[:3000], "query": "Strengthen the payment terms"}
        started = time.monotonic()
        res = await c.post("/suggestions/generate", json=body)
        self.report["latency_s"]["suggestions (non-stream)"] = round(time.monotonic() - started, 1)
        n = len((res.json() if res.status_code == 200 else {}).get("suggestions") or [])
        self.check("suggestions (non-stream) returns 3-5", 3 <= n <= 5, status=res.status_code, count=n)

        started, first, items, errors = time.monotonic(), None, 0, []
        async with c.stream("POST", "/suggestions/generate/stream", json=body) as stream:
            async for line in stream.aiter_lines():
                if not line.strip():
                    continue
                item = json.loads(line)
                if item.get("type") == "error":
                    errors.append(item.get("message"))
                elif item.get("type") == "suggestion":
                    items += 1
                    first = first or round(time.monotonic() - started, 2)
        self.report["latency_s"]["suggestions stream: first item"] = first
        self.report["latency_s"]["suggestions stream: total"] = round(time.monotonic() - started, 1)
        self.check("suggestions stream yields items, no error", items >= 3 and not errors, items=items, errors=errors)
        return all_ok

    async def cleanup(self):
        for cid in self.contract_ids:
            try:
                await self.client.delete(f"/contract/{cid}")
            except Exception:
                pass
        for pid in self.policy_ids:
            try:
                await self.client.patch(f"/templates/{pid}", json={"status": "deleted"})
            except Exception:
                pass
        await self.client.aclose()


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--report", default=None, help="write the JSON report here")
    args = parser.parse_args()

    expected = json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))
    ev = Eval(args.api, timeout=900)
    try:
        await ev.run(expected)
    finally:
        await ev.cleanup()

    checks = ev.report["checks"]
    passed = all(v["passed"] for v in checks.values())
    print("\nLatency (s):")
    for k, v in ev.report["latency_s"].items():
        print(f"  {k}: {v}")
    print(f"\n{sum(v['passed'] for v in checks.values())}/{len(checks)} checks passed")
    if args.report:
        Path(args.report).write_text(json.dumps(ev.report, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
