"""DEMO DATA (see the "Demo data" exception in AGENTS.md): the dashboard's
Settings page's buttons for `make seed-demo` / `make unseed-demo`, so the
scripted Batimed chantiers can be loaded or removed without a terminal, on
the deployed server too. Same code as the script, scoped to the caller:
loading gives them their own demo org, and removing deletes only the
`demo_seed: True` documents they seeded and that org. On everywhere unless
DEMO_SEED_ENABLED=false."""
from fastapi import APIRouter, Depends

from app.config import settings
from app.deps.deps import get_current_user
from app.exceptions import Forbidden
from app.models.project import Project
from app.models.user import User
from app.services.projects import user_org_ids

router = APIRouter(prefix="/demo", tags=["Demo data"])


def demo_seed_enabled() -> bool:
    return settings.DEMO_SEED_ENABLED


def _require_enabled() -> None:
    if not demo_seed_enabled():
        raise Forbidden("Demo data is turned off on this server (DEMO_SEED_ENABLED).")


async def _status(user: User) -> dict:
    org_ids = await user_org_ids(str(user.id))
    projects = await Project.find(Project.demo_seed == True, {"org_id": {"$in": org_ids}}).to_list()  # noqa: E712
    return {
        "enabled": demo_seed_enabled(),
        "seeded": bool(projects),
        "projects": [{"id": str(p.id), "reference": p.reference, "name": p.name} for p in projects],
    }


@router.get("/seed")
async def demo_seed_status(user: User = Depends(get_current_user)):
    return await _status(user)


@router.post("/seed")
async def load_demo_data(user: User = Depends(get_current_user)):
    """Seeds (or reseeds, with fresh dates) the demo for the caller, who
    becomes admin of the demo org."""
    _require_enabled()
    from scripts.seed_demo import seed

    await seed(user.email)
    return await _status(user)


@router.delete("/seed")
async def remove_demo_data(user: User = Depends(get_current_user)):
    """Deletes the caller's demo: what they seeded and their demo org."""
    _require_enabled()
    from scripts.seed_demo import remove

    await remove(quiet=True, user_id=str(user.id))
    return await _status(user)
