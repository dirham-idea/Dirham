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


def test_algeria_starters_use_catalog_fields_and_unique_names():
    from app.services.policy_catalog import POLICY_FIELDS
    from scripts.policy_seed_dz import ALGERIA_STARTER_POLICIES

    names = [p["name"] for p in ALGERIA_STARTER_POLICIES]
    assert len(names) == len(set(names)) and len(names) >= 15
    assert all(p["policy_type"] in POLICY_FIELDS and p["country"] == "Algeria" for p in ALGERIA_STARTER_POLICIES)
    assert all(p["clauses"] and all(c["title"] and c["text"] for c in p["clauses"]) for p in ALGERIA_STARTER_POLICIES)
    assert set(names) <= {p["name"] for p in seed_policies.POLICY_SEED_CORPUS}
