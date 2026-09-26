from typing import Optional

from app.models.comment import Comment


async def add_comment(
    contract_id: str, author_id: str, text: str, clause_id: Optional[str] = None
) -> Comment:
    comment = Comment(contract_id=contract_id, author_id=author_id, text=text, clause_id=clause_id)
    await comment.insert()
    return comment


async def list_comments(contract_id: str) -> list[Comment]:
    return await Comment.find(Comment.contract_id == contract_id).sort("created_at").to_list()


async def get_comment(comment_id: str) -> Optional[Comment]:
    return await Comment.get(comment_id)


async def resolve_comment(comment_id: str) -> Optional[Comment]:
    comment = await Comment.get(comment_id)
    if not comment:
        return None
    comment.resolved = True
    await comment.save()
    return comment


async def delete_comment(comment_id: str) -> Optional[Comment]:
    """Returns the deleted comment (for its contract_id/author_id) so the
    caller can log the activity event and check authorization, or None if
    it didn't exist."""
    comment = await Comment.get(comment_id)
    if not comment:
        return None
    await comment.delete()
    return comment
