"""Lawyer directory (FR-LAW-19): a lawyer lists themself, people find them by
area of law and wilaya, and the law assistant's tool suggests only real,
published profiles."""
from app.models.lawyer import LawyerProfile
from app.services import lawyers
from app.services.mcp_identity import McpIdentity
from tests.conftest import register

PROFILE = {
    "full_name": "Maître Test Avocat",
    "bar": "Barreau d'Alger",
    "bar_number": "A-1234",
    "wilaya": "Alger",
    "domains": ["data", "commercial"],
    "languages": ["fr", "ar"],
    "bio": "Protection des données et contrats d'hébergement.",
    "email": "avocat@example.com",
}
ME = McpIdentity(user_id="u", email="u@example.com")


async def test_a_lawyer_lists_edits_and_removes_their_profile(api):
    await register(api)
    assert (await api.get("/lawyers/me")).status_code == 404

    saved = (await api.put("/lawyers/me", json=PROFILE)).json()
    assert saved["full_name"] == "Maître Test Avocat" and saved["bar_verified"] is False
    assert "user_id" not in saved

    edited = (await api.put("/lawyers/me", json={**PROFILE, "wilaya": "Oran"})).json()
    assert edited["id"] == saved["id"] and edited["wilaya"] == "Oran"
    assert await LawyerProfile.count() == 1

    assert (await api.delete("/lawyers/me")).json() == {"deleted": True}
    assert await LawyerProfile.count() == 0


async def test_a_profile_needs_known_domains_and_a_real_email(api):
    await register(api)
    assert (await api.put("/lawyers/me", json={**PROFILE, "domains": ["astrology"]})).status_code == 422
    assert (await api.put("/lawyers/me", json={**PROFILE, "domains": []})).status_code == 422
    assert (await api.put("/lawyers/me", json={**PROFILE, "email": "not-an-email"})).status_code == 422
    assert (await api.put("/lawyers/me", json={**PROFILE, "website": "javascript:alert(1)"})).status_code == 422


async def test_editing_the_bar_drops_the_verification(api):
    await register(api)
    await api.put("/lawyers/me", json=PROFILE)
    p = await LawyerProfile.find_one()
    p.bar_verified = True
    await p.save()
    assert (await api.put("/lawyers/me", json={**PROFILE, "bio": "new"})).json()["bar_verified"] is True
    assert (await api.put("/lawyers/me", json={**PROFILE, "bar_number": "B-9"})).json()["bar_verified"] is False


async def _lawyer(name, wilaya, domains, published=True, verified=False):
    p = LawyerProfile(user_id=name, full_name=name, bar="Barreau", wilaya=wilaya, domains=domains,
                      published=published, bar_verified=verified)
    await p.insert()
    return p


async def test_the_directory_filters_and_hides_unpublished_profiles(api, db):
    await _lawyer("A", "Alger", ["data"])
    await _lawyer("B", "Oran", ["data", "labor"], verified=True)
    await _lawyer("C", "Alger", ["labor"])
    await _lawyer("Hidden", "Alger", ["data"], published=False)
    await register(api)

    every = (await api.get("/lawyers")).json()
    assert every["total"] == 3 and every["lawyers"][0]["full_name"] == "B"  # verified first
    data = (await api.get("/lawyers", params={"domain": "data"})).json()
    assert sorted(x["full_name"] for x in data["lawyers"]) == ["A", "B"]
    alger = (await api.get("/lawyers", params={"domain": "data", "wilaya": "alger"})).json()
    assert [x["full_name"] for x in alger["lawyers"]] == ["A"]


async def test_suggestions_put_the_wilaya_first_and_say_when_none_is_listed(db):
    await _lawyer("Oran1", "Oran", ["labor"], verified=True)
    await _lawyer("Alger1", "Alger", ["labor"])

    got = await lawyers.suggest_lawyers(ME, "labor", "Alger")
    assert [x["full_name"] for x in got["lawyers"]] == ["Alger1", "Oran1"]

    elsewhere = await lawyers.suggest_lawyers(ME, "labor", "Tlemcen")
    assert "No lawyer is listed in Tlemcen" in elsewhere["note"]

    none = await lawyers.suggest_lawyers(ME, "procurement")
    assert none["lawyers"] == [] and "No lawyer is listed" in none["note"]
    assert "Unknown law domain" in (await lawyers.suggest_lawyers(ME, "astrology"))["note"]


async def test_the_directory_needs_a_login(api):
    assert (await api.get("/lawyers")).status_code == 401
