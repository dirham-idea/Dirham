from app.models.policy import Template
from app.repositories import policy as policy_repo
from scripts import seed_policies


async def test_seeding_twice_creates_each_starter_policy_once(db, monkeypatch):
    indexed = []

    async def fake_reindex(template):
        indexed.append(template.name)

    monkeypatch.setattr(policy_repo, "_reindex", fake_reindex)
    corpus = seed_policies.POLICY_SEED_CORPUS[:2]

    assert await seed_policies.seed_corpus(corpus) == (2, 0)
    assert await seed_policies.seed_corpus(corpus) == (0, 2)

    seeded = await Template.find(Template.created_by == seed_policies.SEED_CREATED_BY).to_list()
    assert sorted(t.name for t in seeded) == sorted(e["name"] for e in corpus)
    assert sorted(indexed) == sorted(e["name"] for e in corpus)  # indexed once, on creation


async def test_same_name_in_another_country_is_its_own_policy(db, monkeypatch):
    async def fake_reindex(template):
        pass

    monkeypatch.setattr(policy_repo, "_reindex", fake_reindex)
    entry = seed_policies.POLICY_SEED_CORPUS[0]
    other = {**entry, "country": "ZZ"}
    assert await seed_policies.seed_corpus([entry, other]) == (2, 0)
