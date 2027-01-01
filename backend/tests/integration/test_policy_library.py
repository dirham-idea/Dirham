"""The shared policy library: a user sees and can check against their own,
their teammates' and the starter policies, never a stranger's; and earlier
policy searches stay available after the dialog closes."""

from app.models.job import JobStatus, JobType, ProcessingJob
from app.models.organization import Membership
from app.models.policy import Clause, PoStatus, Template
from app.models.user import User
from app.services.policy_access import SEED_CREATED_BY
from tests.conftest import register


async def _user(email):
    return await User(email=email, hashed_password="x", full_name="Someone").insert()


async def _policy(owner, name):
    return await Template(
        name=name, country="Algeria", policy_type="Finance", status=PoStatus.ACTIVE, created_by=owner,
        clauses=[Clause(title="Cap", text="Capped at 50%")],
    ).insert()


async def _team(api):
    me = await register(api)
    mate = await _user("mate@example.com")
    await _user("stranger@example.com")
    await Membership(user_id=me["id"], org_id="org-1").insert()
    await Membership(user_id=str(mate.id), org_id="org-1").insert()
    return me


async def test_library_lists_mine_my_teammates_and_the_starter_policies(api):
    me = await _team(api)
    for owner, name in [(me["email"], "Mine"), ("mate@example.com", "Teammate's"),
                        (SEED_CREATED_BY, "Starter"), ("stranger@example.com", "Stranger's")]:
        await _policy(owner, name)

    res = await api.get("/templates/", params={"library": "true"})
    assert res.status_code == 200, res.text
    assert sorted(p["name"] for p in res.json()) == ["Mine", "Starter", "Teammate's"]

    # Without library the filters behave as before.
    res = await api.get("/templates/", params={"created_by": me["email"]})
    assert [p["name"] for p in res.json()] == ["Mine"]


async def test_recent_discoveries_keep_the_teams_found_policies_once(api):
    me = await _team(api)
    found = {"name": "Loi 05-01", "country": "Algeria", "policy_type": "Anti-Money Laundering",
             "source_url": "https://www.joradp.dz/a.pdf", "source_title": "JO", "clauses": []}
    for owner, status, candidates in [
        (me["email"], JobStatus.COMPLETED, [found]),
        ("mate@example.com", JobStatus.COMPLETED, [found, {**found, "name": "Loi 06-01"}]),
        ("stranger@example.com", JobStatus.COMPLETED, [{**found, "name": "Not ours"}]),
        (me["email"], JobStatus.FAILED, [{**found, "name": "Failed run"}]),
    ]:
        await ProcessingJob(job_type=JobType.DISCOVER_POLICIES, status=status, created_by=owner,
                            result={"candidates": candidates}).insert()

    res = await api.get("/templates/discover/recent")
    assert res.status_code == 200, res.text
    names = [c["name"] for c in res.json()["candidates"]]
    assert sorted(names) == ["Loi 05-01", "Loi 06-01"]
    assert all(c["searched_at"] for c in res.json()["candidates"])
