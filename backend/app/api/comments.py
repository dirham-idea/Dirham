from typing import Optional

from beanie import PydanticObjectId
from fastapi import APIRouter, Body, Depends, HTTPException

from app.deps.deps import get_current_user
from app.deps.roles import check_contract_access, require_contract_role
from app.models.comment import Comment
from app.models.documentUploaded import ContractDocument
from app.models.organization import Role
from app.models.user import User
from app.repositories.contract import ContractRepository
from app.services.activity import log_activity
from app.services.comments import add_comment, delete_comment, get_comment, list_comments, resolve_comment
from app.services.notifications import notify_mentions

router = APIRouter(tags=["Comments"])


def _comment_response(comment: Comment) -> dict:
    return {
        "id": str(comment.id),
        "contract_id": comment.contract_id,
        "author_id": comment.author_id,
        "text": comment.text,
        "clause_id": comment.clause_id,
        "resolved": comment.resolved,
        "created_at": comment.created_at.isoformat(),
    }


@router.post("/contract/{contract_id}/comments")
async def create_comment(
    contract_id: PydanticObjectId,
    text: str = Body(..., embed=True),
    clause_id: Optional[str] = Body(None, embed=True),
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    if not text.strip():
        raise HTTPException(status_code=400, detail="Comment text cannot be empty")

    comment = await add_comment(str(contract_id), str(user.id), text.strip(), clause_id)

    org_id = getattr(contract, "org_id", None)
    if org_id:
        await log_activity(
            org_id=org_id,
            actor_id=str(user.id),
            action_type="comment.created",
            target_type="contract",
            target_id=str(contract_id),
            metadata={"comment_id": str(comment.id), "clause_id": clause_id},
        )
        await notify_mentions(
            text=comment.text,
            org_id=org_id,
            contract_id=str(contract_id),
            actor_id=str(user.id),
        )
    return _comment_response(comment)


@router.get("/contract/{contract_id}/comments")
async def get_comments(
    contract_id: PydanticObjectId,
    _contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    comments = await list_comments(str(contract_id))
    return [_comment_response(c) for c in comments]


@router.put("/comments/{comment_id}/resolve")
async def resolve_comment_endpoint(
    comment_id: PydanticObjectId,
    user: User = Depends(get_current_user),
):
    existing = await get_comment(str(comment_id))
    if not existing:
        raise HTTPException(status_code=404, detail="Comment not found")

    contract = await ContractRepository.get_contract_by_id(PydanticObjectId(existing.contract_id))
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")
    await check_contract_access(contract, user, Role.EDITOR)

    comment = await resolve_comment(str(comment_id))
    return _comment_response(comment)


@router.delete("/comments/{comment_id}")
async def delete_comment_endpoint(
    comment_id: PydanticObjectId,
    user: User = Depends(get_current_user),
):
    """Only the comment's author can delete it — no admin override needed
    here since resolving (not deleting) is the moderation path for
    everyone else."""
    from app.services.comments import get_comment

    comment = await get_comment(str(comment_id))
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.author_id != str(user.id):
        raise HTTPException(status_code=403, detail="Only the comment's author can delete it")

    await delete_comment(str(comment_id))
    return {"status": "ok"}
