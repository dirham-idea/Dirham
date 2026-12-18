"""The law domain registry (FR-FIELD-01, #48).

Code civil, labor, commercial and data protection articles used to share one
undifferentiated library, so nothing could scope a domain specialist to its
own laws. `app/law_corpus/domains.yaml` lists the domains; every law source
file names its domain, and the import carries it onto each article (Neo4j
`Article.domains`, Qdrant payload `domains`).

Read-only and global, like the law library: loaded once from the repo and
validated (one base domain, unique slugs, known contract categories,
compilable patterns), so a bad registry fails `make law-check` and CI, not a
compliance run.
"""
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from app.services.rule_engine import normalize
from app.services.segmenter import ContractCategory

REGISTRY_PATH = Path(__file__).resolve().parent.parent / "law_corpus" / "domains.yaml"


class LawDomain(BaseModel):
    slug: str
    name: str
    name_fr: Optional[str] = None
    name_ar: Optional[str] = None
    is_base: bool = False
    facts_schema: Optional[str] = None
    default_for_categories: List[str] = []
    keywords: Dict[str, List[str]] = {}
    law_reference_patterns: List[str] = []

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        if not re.fullmatch(r"[a-z][a-z0-9_]*", v):
            raise ValueError(f"domain slug {v!r} must be lowercase letters, digits or _")
        return v

    @field_validator("default_for_categories")
    @classmethod
    def _categories(cls, v: List[str]) -> List[str]:
        known = {c.value for c in ContractCategory}
        unknown = [c for c in v if c not in known]
        if unknown:
            raise ValueError(f"unknown contract categories {unknown} (known: {sorted(known)})")
        return v

    @field_validator("keywords")
    @classmethod
    def _keyword_langs(cls, v: Dict[str, List[str]]) -> Dict[str, List[str]]:
        unknown = sorted(set(v) - {"fr", "ar", "en"})
        if unknown:
            raise ValueError(f"keyword languages must be fr, ar or en, not {unknown}")
        return v

    @field_validator("law_reference_patterns")
    @classmethod
    def _patterns(cls, v: List[str]) -> List[str]:
        for pattern in v:
            try:
                re.compile(pattern)
            except re.error as e:
                raise ValueError(f"law reference pattern {pattern!r} is not a valid regex: {e}") from e
        return v


class DomainRegistry(BaseModel):
    domains: List[LawDomain] = Field(min_length=1)

    @model_validator(mode="after")
    def _consistent(self):
        slugs = [d.slug for d in self.domains]
        dupes = sorted({s for s in slugs if slugs.count(s) > 1})
        if dupes:
            raise ValueError(f"duplicate domain slugs {dupes}")
        bases = [d.slug for d in self.domains if d.is_base]
        if len(bases) != 1:
            raise ValueError(f"exactly one base domain is required, found {bases or 'none'}")
        return self

    @property
    def slugs(self) -> List[str]:
        return [d.slug for d in self.domains]

    @property
    def base(self) -> LawDomain:
        return next(d for d in self.domains if d.is_base)

    def get(self, slug: str) -> Optional[LawDomain]:
        return next((d for d in self.domains if d.slug == slug), None)

    def require(self, slug: str) -> LawDomain:
        domain = self.get(slug)
        if domain is None:
            raise ValueError(f"unknown law domain {slug!r} (registered: {', '.join(self.slugs)})")
        return domain

    def domains_for_category(self, category: Optional[str]) -> List[str]:
        """The base domain, then every domain that defaults to `category`.
        Per-clause routing (FR-FIELD-02) adds others, e.g. `data` for a
        clause about personal data in any contract."""
        out = [self.base.slug]
        if category:
            out += [d.slug for d in self.domains if category in d.default_for_categories and not d.is_base]
        return out


    def domains_for_contract(self, category: Optional[str], texts: Iterable[str]) -> List[str]:
        """`domains_for_category`, plus the domains the texts call for: a
        domain with no default category (e.g. `data`: any contract can carry
        data clauses) through its keywords or law reference patterns; a domain
        tied to categories only through an explicit legal reference (a
        subcontract that says "marché public" is under procurement law; one
        that only says "sous-traitance" is not). A deterministic first pass;
        per-clause routing (FR-FIELD-02) refines it."""
        out = self.domains_for_category(category)
        folded = [normalize(t) for t in texts if t]
        for d in self.domains:
            if d.slug in out:
                continue
            referenced = any(re.search(p, t, re.IGNORECASE) for p in d.law_reference_patterns for t in folded)
            words = [normalize(k) for ks in d.keywords.values() for k in ks]
            named = not d.default_for_categories and any(w and w in t for t in folded for w in words)
            if referenced or named:
                out.append(d.slug)
        return out


def load_registry(path: Path = REGISTRY_PATH) -> DomainRegistry:
    return DomainRegistry.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def registry() -> DomainRegistry:
    """The repo's registry, loaded once."""
    return load_registry()
