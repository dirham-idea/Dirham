"""Round report (FR-REV-07): what a reviewer needs next to the approval
action, read off the stored `ReviewRound` only (no model call). Counts
come from the round's own lists, so they always match what it holds."""
from __future__ import annotations

from collections import Counter
from typing import Any

from app.models.review_round import ReviewRound

REQUIREMENT_STATUSES = ("met", "partial", "not_met", "not_demonstrated", "not_checked")
FINDING_STATUSES = ("carried", "persisting", "resolved", "regression", "new", "needs_review")


def build_report(round_: ReviewRound) -> dict[str, Any]:
    req_counts = Counter(r.get("status") for r in round_.requirement_results)
    finding_counts = Counter(f.get("status") for f in round_.findings)
    by_status: dict[str, list[dict[str, Any]]] = {s: [] for s in FINDING_STATUSES}
    for f in round_.findings:
        by_status.setdefault(f.get("status") or "unknown", []).append(f)
    return {
        "id": str(round_.id),
        "contract_id": round_.contract_id,
        "from_version": round_.from_version,
        "to_version": round_.to_version,
        "status": round_.status,
        "error": round_.error,
        "comparable": round_.comparable,
        "reason": round_.reason,
        "computed_at": round_.computed_at.isoformat(),
        "requirements": {
            "check": round_.requirement_check or {"status": "none"},
            "counts": {s: req_counts.get(s, 0) for s in REQUIREMENT_STATUSES},
            "results": round_.requirement_results,
        },
        "findings": {
            "counts": {s: finding_counts.get(s, 0) for s in FINDING_STATUSES},
            "by_status": by_status,
        },
        "new_risks": by_status.get("new", []) + by_status.get("regression", []),
        "unrequested_changes": round_.unrequested_changes,
        "clause_changes": round_.clause_changes,
    }


def round_summary(round_: ReviewRound) -> dict[str, Any]:
    """One row of the rounds timeline (FR-REV-07)."""
    req_counts = Counter(r.get("status") for r in round_.requirement_results)
    return {
        "id": str(round_.id),
        "from_version": round_.from_version,
        "to_version": round_.to_version,
        "status": round_.status,
        "comparable": round_.comparable,
        "computed_at": round_.computed_at.isoformat(),
        "counts": {s: Counter(f.get("status") for f in round_.findings).get(s, 0) for s in FINDING_STATUSES},
        "requirement_counts": {s: req_counts.get(s, 0) for s in REQUIREMENT_STATUSES},
        "requirement_check": (round_.requirement_check or {"status": "none"}).get("status"),
        "unrequested_changes": len(round_.unrequested_changes),
    }
