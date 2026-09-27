"""Direct checks against the Brev vLLM endpoint (issue #63 §8.3), run by
`scripts/brev.sh smoke` through the tunnel. Stdlib only, so it runs on the
host's python3. Never prints the API key.

1. /v1/models with the key -> 200 and the served model is listed
2. strict json_schema output with thinking off -> valid JSON, no reasoning
3. reasoning_effort=medium -> separate reasoning_content + schema-valid content
4. a tool-call request -> a structured tool_calls entry
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ["BREV_SMOKE_BASE"].rstrip("/")
KEY = os.environ["BREV_SMOKE_KEY"]
MODEL = os.environ.get("BREV_SMOKE_MODEL") or "qwen3.8-27b"
failures = 0


def call(path, body=None, timeout=300):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    started = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read()), round(time.monotonic() - started, 2)


def check(name, passed, detail=""):
    global failures
    failures += 0 if passed else 1
    print(f"  {'✓' if passed else '✗'} {name}" + (f" — {detail}" if detail else ""))


SCHEMA = {
    "type": "object",
    "properties": {
        "clause_id": {"type": "string"},
        "risk": {"type": "string", "enum": ["low", "medium", "high"]},
        "reason": {"type": "string"},
    },
    "required": ["clause_id", "risk", "reason"],
    "additionalProperties": False,
}
PROMPT = "Clause 4.2: 'Customer shall pay each invoice within ninety (90) days.' Company policy caps payment terms at 30 days. Assess it."


def structured(kwargs):
    return {
        "model": MODEL,
        "messages": [{"role": "user", "content": PROMPT}],
        "response_format": {"type": "json_schema", "json_schema": {"name": "assessment", "schema": SCHEMA, "strict": True}},
        **kwargs,
    }


try:
    models, _ = call("/models")
    ids = [m["id"] for m in models.get("data", [])]
    check("/v1/models with key lists the served model", MODEL in ids, f"served={ids}")

    resp, secs = call("/chat/completions", structured({
        "temperature": 0.1, "chat_template_kwargs": {"enable_thinking": False},
    }))
    msg = resp["choices"][0]["message"]
    parsed = json.loads(msg["content"])
    check("json_schema output, thinking off", set(parsed) == {"clause_id", "risk", "reason"} and parsed["risk"] in ("low", "medium", "high"),
          f"{secs}s, {resp['usage']['completion_tokens']} tokens")
    check("no reasoning when thinking is off", not (msg.get("reasoning_content") or msg.get("reasoning")))

    resp, secs = call("/chat/completions", structured({
        "temperature": 1.0, "top_p": 0.95, "top_k": 20,
        "chat_template_kwargs": {"enable_thinking": True, "reasoning_effort": "medium"},
    }))
    msg = resp["choices"][0]["message"]
    reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
    parsed = json.loads(msg["content"])
    check("reasoning_effort=medium returns separate reasoning + schema-valid content",
          bool(reasoning) and parsed.get("risk") in ("low", "medium", "high"),
          f"{secs}s, {resp['usage']['completion_tokens']} tokens ({len(reasoning)} reasoning chars)")

    resp, secs = call("/chat/completions", {
        "model": MODEL,
        "messages": [{"role": "user", "content": "Look up our company policy on payment terms."}],
        "tools": [{"type": "function", "function": {
            "name": "search_knowledge_base",
            "description": "Search the company policy library.",
            "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
        }}],
        "tool_choice": "auto",
        "chat_template_kwargs": {"enable_thinking": False},
    })
    calls = resp["choices"][0]["message"].get("tool_calls") or []
    ok = bool(calls) and calls[0]["function"]["name"] == "search_knowledge_base" and "query" in json.loads(calls[0]["function"]["arguments"])
    check("tool call parsed into structured tool_calls", ok, f"{secs}s")
except (urllib.error.URLError, KeyError, ValueError, IndexError) as e:
    check("direct API smoke", False, f"{type(e).__name__}: {e}")

sys.exit(1 if failures else 0)
