# Law library source files (FR-LAW-04, #24)

One YAML file per law, imported into Neo4j (the law graph) and Qdrant
`law_articles_bge_m3` with `make law-import` (idempotent: re-run after any edit).

**Article text comes only from the official Journal Officiel (joradp.dz). Never
type, paraphrase or generate it, and never fill it from memory or an AI.**

## Workflow

1. Draft from the JORADP corpus export (files in `backend/data/jo/`):
   `uv run python scripts/law_build.py --text-id <SGG id> --domain <slug> --expected-last <N> --out app/law_corpus/dz/<kind>-<number>.yaml`
   `--domain` is the law's domain in `domains.yaml` (see below).
   The report lists missing or duplicate articles, and Arabic articles with
   extraction defects (`needs_review_ar`: reversed amounts like `000.100`, a
   word split across a line, a cut-off letter).
2. Review every article against the JO PDF (`source_url_fr/ar` + `page_fr/ar`).
   Fix the text by copying from the PDF, clear `needs_review_ar` once fixed, and
   check `refers_to` (filled from "article N de la présente loi").
3. Set `review.status: reviewed` and `review.reviewed_by: <name>` only after that
   review. `machine_verified` means complete and verbatim against the extraction,
   not checked by a person. `draft` means problems remain.
4. `make law-check` validates, `make law-import` loads.

## Law domains (FR-FIELD-01, #48)

`domains.yaml` registers the law domains: `civil` (the base domain, general
contract law, applies to every clause), `labor`, `commercial`, `data`. Every
law file names one in `domain:`. An article that also belongs elsewhere lists
it in `also_domains:` (for example a labor-code article on employee data:
`also_domains: [data]`). `make law-check` rejects an unknown domain. A new
domain is data, not code: add it to `domains.yaml` with its keywords, law
reference patterns and default contract categories, then point its laws at it.
`GET /law/articles?domain=<slug>` lists a domain's articles.

## Numeric limits

A limit the law sets on contracts (a trial period, a notice period, a deadline)
goes on its article, so the rule engine can check clauses against it without
an LLM (FR-LAW-07):

```yaml
  numeric_limits:
  - topic: data.rectification_delay   # a topic of rule_engine.LAW_TOPICS
    max: 10                           # or min:, or both
    unit: day                         # day | week | month | year
    quote: dans un délai de dix (10) jours de sa saisine   # verbatim from the article
    exceptions: []                    # cases where another limit applies, in words
```

`make law-check` refuses a quote that is not in the article. Add a limit only
when the article states it, and review it like the text.

## When French and Arabic disagree

Keep both texts as printed, and say on the article which one governs:
`reading_note:`. It follows the text into the agents' prompts, the chat and the
UI. A numeric limit then quotes the prevailing (Arabic) text. Compare every
figure of the two versions: Loi 90-11 art. 18 prints ten months in French and
six in Arabic.

## Nature

Whether a contract can set an article aside (FR-LAW-14): `default_nature:` on the
law (`imperative` or `suppletive`), and `nature:` on an article that differs from
it. An imperative article (d'ordre public) binds whatever the contract says; a
suppletive one applies only when the contract is silent, so the legal-reasoning
agent reports a clause that departs from it as `deviation_allowed`, never as a
violation. Unset means unknown: the agent is told so. Set it only from the law
itself (« nonobstant toute clause contraire », « sauf convention contraire »…)
or the doctrine, and review it like the text.

## Mandatory elements

What a contract must contain because an article says so goes on that article,
for the checklist (FR-LAW-15). A contract the element applies to and that lacks
it gets a `missing_mandatory` finding citing the quote:

```yaml
  mandatory_elements:
  - key: processor_acts_on_instructions       # unique across the file
    element: The processor acts only on the controller's instructions
    applies_when: One party processes personal data on behalf of the other
    quote: le sous-traitant n’agit que sous la seule instruction du responsable du traitement
    categories: []                            # contract categories; empty = every contract of the law's domains
```

`make law-check` refuses a quote that is not in the article, word for word.

`consolidated: false` means amending laws (in `relations`) are not folded into
the text yet: the text is the original version, and retrieval must say so.

## Status

| File | Law | Status |
|---|---|---|
| `dz/loi-18-07.yaml` | Loi 18-07, personal data protection (JO n°34, 2018) | draft: French complete; 35 Arabic articles need fixing against the PDF; not consolidated with Loi 25-11 (2025) |
| `dz/loi-90-11.yaml` | Loi 90-11, relations de travail (JO n°17, 1990) | draft: French read by OCR (Tesseract best `fra`) from the JO scan (#42); original 1990 text, not consolidated (Loi 91-29, Ord. 96-21…); arts 48, 54, 82, 96, 153, 155 missing; Arabic for art 18 only |
| `dz/loi-23-12.yaml` | Loi 23-12, règles générales des marchés publics (JO n°51, 2023) | draft: French and Arabic complete; 26 Arabic articles need fixing against the PDF |
| `dz/dp-15-247.yaml` | Décret présidentiel 15-247, marchés publics (JO n°50, 2015) | draft: French only (Arabic 2015 text layer is broken); art 28 missing; check list items against the PDF |

Code civil (Ord. 75-58) and the Code de commerce (Ord. 75-59) have no
full text in the corpus (pre-2002 issues): see #42 (targeted OCR) and #9 (the
reviewed pack).
