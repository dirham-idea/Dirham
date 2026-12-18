# Legal engine: multilingual hybrid search + Neo4j law graph + Algerian law library

Status: proposed · 2026-12-18 · PRD: FR-LAW-01..08 (new, v3.7)

## Intent

Derham's compliance check today only knows the policies users typed in
themselves, and searches them with an English-only embedding model
(`nomic-embed-text`). Algerian contracts are written in Arabic and French, and
Derham knows no Algerian law at all.

The demo moment we are building toward:

> A user uploads an Algerian employment contract (Arabic or French). Within
> about a minute every risky clause is flagged with **the exact article of
> Algerian law it conflicts with**: quoted in its original language, with the
> article number and Journal Officiel reference, the version in force, and a
> suggested fix.

Cited, checkable law is what makes a legal tool credible. A vague "this seems
non-compliant" is not.

## Goals

- A built-in, versioned **law library**, starting with Algeria: Labour law
  90-11, Civil Code (obligations and contracts book), Commercial Code, personal
  data law 18-07. Article-level, Arabic and French text where both exist.
- **Multilingual hybrid retrieval**: a contract clause in Arabic finds the
  right French article and vice versa; exact references ("Art. 18", "6 mois")
  match by keyword, meaning matches by vector.
- A **law graph** (Neo4j) holding the relations between articles: cross
  references, amendments, repeals, topics, and clause-to-article findings.
  Retrieval expands through it so the LLM always sees the **version in force**
  plus the articles it refers to, and never a repealed article.
- **Validated citations**: every article a finding cites must be one that was
  actually retrieved, and its quote must match the stored text; otherwise the
  citation is dropped (NFR-01: never present invented law as real).
- **Deterministic numeric checks** for limits stated in law (trial period,
  notice period, working hours), so the easy, high-stakes cases do not depend
  on the LLM.
- Countries other than Algeria plug in by adding a corpus; nothing is
  hard-coded to Algeria beyond the seed data.

## Non-goals

- Legal advice (PRD N-3). Findings stay decision support and say so.
- Full coverage of Algerian law. Four laws, done properly, beat forty done badly.
- A public law search product. The library serves compliance and the
  contract page.
- Translating law. Articles are stored and quoted in their official language(s).

## Anti-goals (would be failure even if it "works")

- Citing an article number or quote that is not in the stored corpus.
- Citing a repealed or superseded version as current.
- Seeding law text that was not taken from an official source
  (joradp.dz / official consolidated texts). Each article stores `source_url`.

## Constraints

- Shared Contabo VPS: 8 GB RAM, ~2.6 GB free with the current stack. Neo4j
  must run with a capped heap and page cache (≈1 GB total).
- The LLM runs on Brev (vLLM, one GPU). The embedding model runs on the same
  instance, since compliance cannot run without the GPU anyway.
- Changing the embedding model means a new Qdrant collection (AGENTS.md "ask
  first"); approved as part of this design.
- Neo4j is a new runtime dependency (AGENTS.md "ask first"); chosen by the
  team over a Mongo-only graph on 2026-12-18 for its query power and its
  visual graph browser in the demo.
- Every query stays org-scoped where data is org-owned. The law library is
  global read-only data; clause-to-article findings are org-scoped.

## Approaches considered

1. **Built-in law library + multilingual hybrid engine + graph** (chosen).
   Most credible demo; 3–4 days; needs official texts collected.
2. **Engine upgrade only, users import their own law as policies.** ~1 day,
   but the product is empty until someone loads law. This is the fallback if
   time runs out: it is exactly phases 1–2 below.
3. **No retrieval; let the LLM answer from memory.** Invents article numbers.
   Rejected (NFR-01).

Graph storage: **Neo4j** (chosen by the team) vs. a `law_links` collection in
Mongo with `$graphLookup` (no new service, no built-in visualisation).

## Design

### Data model

Neo4j (graph of record for law structure):

```
(:Jurisdiction {code:"DZ"})
(:Law {law_id:"DZ-90-11", title_fr, title_ar, kind:"loi|ordonnance|decret",
       jo_ref:"JO n°17 1990", date, source_url})
(:Article {article_id:"DZ-90-11-art-18", number:"18", text_fr, text_ar,
           version:2, in_force:true, valid_from, valid_to, source_url})
(:Topic {key:"employment.trial_period"})

(:Law)-[:IN]->(:Jurisdiction)
(:Law)-[:HAS_ARTICLE]->(:Article)
(:Article)-[:REFERS_TO]->(:Article)
(:Article)-[:AMENDED_BY {date}]->(:Article)      // old version -> new version
(:Article)-[:REPEALED_BY {date}]->(:Article|:Law)
(:Article)-[:COVERS]->(:Topic)
(:Finding {org_id, contract_id, clause_id})-[:CONFLICTS_WITH|:COMPLIES_WITH]->(:Article)
```

Qdrant (vectors): new collection `law_articles_bge_m3` with a dense
`bge-m3` vector (1024-dim) and a sparse `bge-m3` lexical vector per article
**version**, payload `{article_id, law_id, jurisdiction, lang, in_force,
topics}`. User policies move to `template_clauses_bge_m3` with the same
dense+sparse layout. The old `template_clauses_1` collection is dropped after
re-embedding.

Mongo keeps what it has today (contracts, policies, jobs). Neo4j `Finding`
nodes are written by the compliance job and are rebuildable from the
contract's stored compliance results.

### Retrieval pipeline (one function, used by compliance and the AI Chat)

1. **Query building**: for each contract clause, the clause text (any
   language) plus the contract's jurisdiction and detected topics.
2. **Hybrid search** in Qdrant: dense + sparse `bge-m3` queries fused with
   RRF, filtered to `jurisdiction` and `in_force=true`, top 20.
3. **Rerank** the 20 with `bge-reranker-v2-m3` (multilingual, on the GPU);
   keep those above a score threshold (setting), max 8.
4. **Graph expansion** in Neo4j from the kept articles: follow
   `AMENDED_BY` to the current version, drop anything `REPEALED_BY`, add
   `REFERS_TO` neighbours (depth 1), cap the context size.
5. Return articles with their law, number, JO reference, version and
   `source_url`. Policies from the user's library are retrieved the same way
   from their own collection and merged, labelled as policy, not law.

Embedding + reranking are served on the Brev instance next to vLLM
(Hugging Face TEI or vLLM's embedding/score endpoints, one decision for the
builder), behind `services/embedding.py`. When they are unreachable the call
raises `LLMUnavailable`: no silent empty retrieval.

### Validation

- **Citation check** (deterministic, after the LLM): every finding's
  `article_id` must be in the retrieved set for that clause, and its quote
  must be a substring (normalised for whitespace/diacritics) of the stored
  article text. Failing citations are dropped and counted in the job result;
  a finding left with no valid citation is kept but marked "uncited".
- **Numeric rules**: articles carry optional structured limits
  (`{topic:"employment.trial_period", max:6, unit:"month", exceptions:[…]}`).
  The existing rule engine (`services/rule_engine.py`, resolving FR-COMP-07)
  evaluates extracted contract values against them before the LLM runs, and
  its results are findings with a deterministic citation.

### Ingestion

A CLI/job (`make law-import f=…`) loads one law from a structured source file
(YAML/JSON per law, committed under `backend/app/law_corpus/dz/`) with article
text, number, JO reference, `source_url`, references, amendments and topics.
An Arabic/French article splitter helps turn an official text into that file,
and a human reviews the output before commit. Import is idempotent: stable IDs
mean re-running updates rather than duplicates (this also fixes today's random
point IDs).

### UI

- Findings show the cited article: number, law, quote in the original
  language, JO reference, "in force since", link to the source.
- A "Law" tab on the contract page shows the slice of the graph that the
  check used (clause → articles → references/amendments), rendered with a
  graph component. The Neo4j Browser stays internal (not exposed publicly).

### Phases (each a GitHub issue; order = dependency order)

1. Multilingual embeddings: `bge-m3` dense+sparse + reranker on Brev;
   re-embed policies; drop debug prints of vectors and clause text.
2. Hybrid retrieval (RRF + rerank + threshold) for policies, used by
   compliance. *Fallback stopping point (approach 2).*
3. Neo4j service: compose (capped memory, internal network only), client,
   `GET /health` field, worker init.
4. Law library model + idempotent importer + Algerian seed corpus
   (90-11, Civil Code contracts book, Commercial Code, 18-07).
5. Graph-expanded law retrieval wired into compliance (law + policies).
6. Citation validation + numeric law rules in the rule engine.
7. Frontend: cited-article display + contract "Law" graph tab.

## Left to the builder

- TEI vs. vLLM for serving `bge-m3` and the reranker on the Brev instance.
- Exact Neo4j memory settings on the VPS and the Python driver choice
  (official `neo4j` async driver expected).
- Reranker threshold and top-k defaults (settings, tuned on the seed corpus).
- The graph rendering library on the frontend (must fit `frontend/DESIGN.md`).
- The per-law source file schema details.
