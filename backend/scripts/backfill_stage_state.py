"""
Backfills `extraction`/`compliance` StageState on contracts created before
those fields existed on ContractDocument (#50/#51). Such a contract has no
`extraction`/`compliance` key in Mongo at all — Beanie silently fills the
Python object with the default (`pending`) on read, so a contract that
genuinely finished both stages under the old pipeline (it has real
`clauses`, `risks`/`compliance_score`, and a `status` past `draft`) reports
as "not started" (#73).

Idempotent: a contract that already has `extraction`/`compliance` (created
after the schema change, or already backfilled) is left untouched.

Run with: uv run python scripts/backfill_stage_state.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymongo import AsyncMongoClient
from beanie import init_beanie

from app.config import settings
from app.models.documentUploaded import ContractDocument, ContractStatus, StageStatus

# Reaching one of these means compliance already ran under the old
# pipeline — a fresh contract only ever starts at DRAFT.
TREATED_STATUSES = {
    ContractStatus.UNDER_REVIEW,
    ContractStatus.APPROVED,
    ContractStatus.REJECTED,
    ContractStatus.SIGNED,
}


def _stage(done: bool, stamp) -> dict:
    return {
        "status": StageStatus.DONE if done else StageStatus.PENDING,
        "error": None,
        "updated_at": stamp,
        "policy_ids": None,
    }


async def backfill_stage_state() -> None:
    mongo_client = AsyncMongoClient(settings.MONGO_URI)
    mongo_db = mongo_client[settings.MONGO_DB]
    await init_beanie(database=mongo_db, document_models=[ContractDocument])

    contracts = await ContractDocument.find({"extraction": {"$exists": False}}).to_list()
    if not contracts:
        print("Nothing to backfill — every contract already has stage state.")
        return

    for contract in contracts:
        extraction_done = bool(contract.clauses)
        # Compliance can't have run without clauses to check.
        compliance_done = extraction_done and (
            contract.status in TREATED_STATUSES
            or bool(contract.risks)
            or contract.compliance_score is not None
        )
        stamp = contract.last_updated or contract.created_at

        await contract.update(
            {
                "$set": {
                    "extraction": _stage(extraction_done, stamp),
                    "compliance": _stage(compliance_done, stamp),
                }
            }
        )

    print(f"Backfilled stage state for {len(contracts)} contract(s).")


if __name__ == "__main__":
    asyncio.run(backfill_stage_state())
