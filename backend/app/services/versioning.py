import difflib
import hashlib
from dataclasses import asdict
from typing import Any, Optional

from app.models.contract_analysis import ContractAnalysis
from app.models.contract_version import ClauseSnapshot, ContractVersion
from app.models.review_round import ReviewRound
from app.config import settings
from app.services import owner_feedback
from app.services import round_reconciliation as rr
from app.services.rule_engine import normalize


def compute_content_hash(content: Optional[str]) -> str:
    """SHA-256 of a version's actual content — real, reproducible from the
    stored text, never a fabricated/placeholder value (#47)."""
    return hashlib.sha256((content or "").encode()).hexdigest()


def summarize_diff(old_content: Optional[str], new_content: Optional[str]) -> dict[str, Any]:
    """Line-level diff summary vs. the previous version. Uses stdlib
    difflib rather than a new dependency — a contract's content diff
    doesn't need anything smarter than line counts."""
    old_lines = (old_content or "").splitlines()
    new_lines = (new_content or "").splitlines()
    diff = list(difflib.unified_diff(old_lines, new_lines, lineterm=""))
    added = sum(1 for line in diff if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in diff if line.startswith("-") and not line.startswith("---"))
    return {
        "lines_added": added,
        "lines_removed": removed,
        "changed": added > 0 or removed > 0,
    }


async def record_contract_version(
    contract_id: str,
    version: int,
    author_id: str,
    old_content: Optional[str],
    new_content: Optional[str],
    changed_fields: list[str],
    **upload_fields: Any,
) -> ContractVersion:
    entry = ContractVersion(
        contract_id=contract_id,
        version=version,
        content_hash=compute_content_hash(new_content),
        author_id=author_id,
        diff_summary=summarize_diff(old_content, new_content),
        changed_fields=changed_fields,
        **upload_fields,
    )
    await entry.insert()
    return entry


async def get_contract_versions(
    contract_id: str, skip: int = 0, limit: int = 50
) -> list[ContractVersion]:
    return (
        await ContractVersion.find(ContractVersion.contract_id == contract_id)
        .sort("-version")
        .skip(skip)
        .limit(limit)
        .to_list()
    )


# FR-PIPE-01: the file types and size a contract upload accepts. A new
# version (FR-REV-01) goes through the same gate as a first upload.
CONTRACT_FILE_EXTENSIONS = frozenset(
    {"pdf", "docx", "doc", "jpg", "jpeg", "png", "webp", "heic", "bmp", "tif", "tiff", "txt"}
)
MAX_CONTRACT_FILE_BYTES = 50 * 1024 * 1024


def contract_file_error(filename: Optional[str], size: Optional[int]) -> Optional[str]:
    """Why a contract file is refused, or None when it is accepted."""
    ext = (filename or "").rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    if ext not in CONTRACT_FILE_EXTENSIONS:
        return "Unsupported file type. Upload a PDF, Word document, image or text file."
    if size is not None and size > MAX_CONTRACT_FILE_BYTES:
        return "The file is larger than 50 MB."
    return None


def stored_file_id(file_id: Optional[str]) -> Optional[str]:
    """`file_id` when it names an object in storage, else None.

    A contract drafted from a template records `template:<id>` and the demo
    seed `demo-seed`: markers, not files. Treated as files, the UI offered a
    download that could only 404.
    """
    if not file_id or file_id == "demo-seed" or file_id.startswith("template:"):
        return None
    return file_id


def file_for_version(
    version: int,
    current_version: int,
    current_file_id: Optional[str],
    uploads: list[ContractVersion],
) -> Optional[str]:
    """The file that was current at `version` (FR-REV-01), or None.

    `uploads` are the contract's upload records. The latest one at or before
    `version` owns it; before the first upload, the file is the one that
    upload replaced. A contract never re-uploaded still has its first file.
    """
    if version < 1 or version > current_version:
        return None
    ordered = sorted((u for u in uploads if u.source == "upload"), key=lambda u: u.version)
    at_or_before = [u for u in ordered if u.version <= version]
    if at_or_before:
        return stored_file_id(at_or_before[-1].file_id)
    if ordered:
        return stored_file_id(ordered[0].previous_file_id)
    return stored_file_id(current_file_id)


def clause_text_hash(text: Optional[str]) -> str:
    """SHA-256 of a clause's normalized text (rule_engine.normalize, the one
    the citation checks use): case, accents, Arabic diacritics, apostrophes
    and whitespace do not make two clause texts differ."""
    return hashlib.sha256(normalize(text or "").encode()).hexdigest()


def clauses_snapshot(clauses: Optional[list[Any]]) -> list[ClauseSnapshot]:
    """The snapshot of a contract's clauses (model objects or dicts)."""
    out = []
    for c in clauses or []:
        get = c.get if isinstance(c, dict) else (lambda k, _c=c: getattr(_c, k, None))
        text = get("text") or ""
        out.append(ClauseSnapshot(
            clause_id=str(get("clause_id")), heading=get("heading"), text=text, text_hash=clause_text_hash(text),
        ))
    return out


async def attach_clauses_snapshot(
    contract_id: str,
    version: int,
    clauses: Optional[list[Any]],
    author_id: str,
    content: Optional[str],
) -> ContractVersion:
    """Records the clauses extraction produced for `version` (FR-REV-02) on
    that version's record. A version with no record yet (the first upload,
    or a status change bumped the number) gets one, marked
    `source="extraction"`, so every analysed version has a snapshot."""
    snapshot = clauses_snapshot(clauses)
    entry = await ContractVersion.find_one(
        ContractVersion.contract_id == contract_id, ContractVersion.version == version
    )
    if entry:
        entry.clauses_snapshot = snapshot
        await entry.save()
        return entry
    entry = ContractVersion(
        contract_id=contract_id,
        version=version,
        content_hash=compute_content_hash(content),
        author_id=author_id,
        changed_fields=[],
        source="extraction",
        clauses_snapshot=snapshot,
    )
    await entry.insert()
    return entry


def _as_dicts(items: list[Any]) -> list[dict[str, Any]]:
    return [asdict(i) for i in items]


async def record_review_round(
    analysis: ContractAnalysis, addressed: Optional[dict[str, int]] = None
) -> Optional[ReviewRound]:
    """Reconciles `analysis` with the latest analysis of an earlier version
    of the same contract (FR-REV-03/04) and stores the round. None when the
    contract has no earlier version analysed: there is no round yet.

    Earlier rounds' resolved fingerprints make a returning finding a
    `regression`. `addressed` maps a previous finding's fingerprint to the
    version whose clause fix addressed it (set on the contract's findings,
    not on the stored analysis). Owner decisions and requirements arrive
    with #79."""
    previous = await ContractAnalysis.find(
        ContractAnalysis.contract_id == analysis.contract_id,
        ContractAnalysis.version < analysis.version,
    ).sort("-version", "-checked_at").first_or_none()
    if previous is None:
        return None

    base = dict(
        contract_id=analysis.contract_id, org_id=analysis.org_id,
        from_version=previous.version, to_version=analysis.version,
        from_analysis_id=str(previous.id), to_analysis_id=str(analysis.id),
    )
    if previous.clauses_snapshot is None or analysis.clauses_snapshot is None:
        findings = _as_dicts([
            rr.FindingStatus(
                status=rr.NEW, fingerprint=f.get("fingerprint") or rr.fingerprint(f, analysis.clauses_snapshot or []),
                finding_id=f.get("finding_id"), title=f.get("title"),
                severity=rr._plain(f.get("severity")) or None,
                clause_ids=[str(a.get("clause_id")) for a in f.get("affected_clauses") or []],
            )
            for f in analysis.findings
        ])
        round_ = ReviewRound(
            **base, comparable=False, reason="No previous analysis to compare: it was made before review rounds.",
            findings=findings, counts={rr.NEW: len(findings)} if findings else {},
        )
        await round_.insert()
        return round_

    earlier = await ReviewRound.find(
        ReviewRound.contract_id == analysis.contract_id, ReviewRound.status == "done"
    ).to_list()
    earlier_resolved = {f["fingerprint"] for r in earlier for f in r.findings if f.get("status") == rr.RESOLVED}
    # Owner decisions (FR-REV-05) feed the follow-up only: never the agent.
    previous_decisions = await owner_feedback.decisions_for(analysis.contract_id, previous.version)
    dismissed = await owner_feedback.dismissed_fingerprints(analysis.contract_id, analysis.version)
    required = await owner_feedback.requirement_clause_ids(analysis.contract_id, previous.version)

    previous_findings = [
        {**f, "addressed_in_version": (addressed or {}).get(f.get("fingerprint") or "")}
        if (addressed or {}).get(f.get("fingerprint") or "") else f
        for f in previous.findings
    ]
    result = rr.reconcile(
        previous_findings, previous.clauses_snapshot, analysis.findings, analysis.clauses_snapshot,
        threshold=settings.ROUND_CLAUSE_MATCH_THRESHOLD, earlier_resolved=earlier_resolved,
        dismissed=dismissed, requirement_clause_ids=required,
    )
    round_findings = _as_dicts(result.findings)
    owner_feedback.annotate_round(round_findings, previous_decisions)
    await owner_feedback.carry_decisions(
        analysis.contract_id, analysis.version, owner_feedback.carry_plan(round_findings, previous_decisions)
    )
    round_ = ReviewRound(
        **base,
        findings=round_findings,
        clause_changes=_as_dicts(result.clause_changes),
        unrequested_changes=_as_dicts(result.unrequested_changes),
        counts=result.counts(),
    )
    await round_.insert()
    return round_
