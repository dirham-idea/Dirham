from tests.conftest import register


async def test_register_sets_session_and_me_returns_user(api):
    user = await register(api, email="alice@example.com", name="Alice")
    me = await api.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com" == user["email"]


async def test_duplicate_email_rejected(api):
    await register(api, email="dup@example.com")
    res = await api.post("/auth/register", json={"email": "dup@example.com", "password": "password123", "full_name": "X"})
    assert res.status_code >= 400


async def test_login_wrong_password_rejected(api, make_client):
    await register(api, email="bob@example.com", password="correct-horse")
    other = make_client()
    res = await other.post("/auth/login", json={"email": "bob@example.com", "password": "wrong-pass"})
    assert res.status_code == 401
    assert (await other.get("/auth/me")).status_code == 401


async def test_protected_route_requires_auth(api):
    assert (await api.get("/organizations/me")).status_code == 401
