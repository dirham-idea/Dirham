import difflib
import hashlib
from typing import Any, Optional

from app.models.contract_version import ContractVersion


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
) -> ContractVersion:
    entry = ContractVersion(
        contract_id=contract_id,
        version=version,
        content_hash=compute_content_hash(new_content),
        author_id=author_id,
        diff_summary=summarize_diff(old_content, new_content),
        changed_fields=changed_fields,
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
