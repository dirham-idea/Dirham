import difflib
import hashlib
from typing import Any, Optional

from app.models.contract_version import ClauseSnapshot, ContractVersion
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
        return at_or_before[-1].file_id
    if ordered:
        return ordered[0].previous_file_id
    return current_file_id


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
