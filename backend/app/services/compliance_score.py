"""Compliance score, recommendation and summary, computed from findings.

The agents used to report their own `compliance_score`, and the contract's
headline number was the average of those: three critical findings could
come with a green 92 % and APPROVE (#44, NFR-01). Here the number is derived
from what was actually found, the same way every time, and the
recommendation never depends on it alone.
"""

from dataclasses import dataclass
from typing import Iterable, Protocol

# Bump when the formula changes, so stored scores of different versions are
# never compared as if they were the same scale.
SCORE_VERSION = 1

# What one finding costs at full confidence. Five high findings, or two and a
# half critical ones, take a contract to 0.
SEVERITY_WEIGHTS = {"critical": 0.4, "high": 0.2, "medium": 0.08, "low": 0.03, "info": 0.0}

# A contract with a critical finding can never look "compliant" (>= 0.7 is
# the amber band in the UI, >= 0.9 the green one).
CRITICAL_CAP = 0.69

# APPROVE needs a score in the green band and nothing worse than medium.
APPROVE_MIN_SCORE = 0.9
BLOCKING_SEVERITIES = ("critical", "high")


class _Finding(Protocol):
    severity: object
    confidence_score: float


def _severity(finding: _Finding) -> str:
    # Severity is a str Enum on ComplianceFinding, a plain str elsewhere.
    return str(getattr(finding.severity, "value", finding.severity))


@dataclass(frozen=True)
class SeverityCounts:
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    info: int = 0

    @property
    def total(self) -> int:
        return self.critical + self.high + self.medium + self.low + self.info

    @property
    def blocking(self) -> int:
        return self.critical + self.high


def count_severities(findings: Iterable[_Finding]) -> SeverityCounts:
    counts = {key: 0 for key in SEVERITY_WEIGHTS}
    for finding in findings:
        counts[_severity(finding)] = counts.get(_severity(finding), 0) + 1
    return SeverityCounts(**{key: counts[key] for key in SEVERITY_WEIGHTS})


def score_findings(findings: Iterable[_Finding]) -> float:
    """1 minus the confidence-weighted severity of the findings, in [0, 1]."""
    findings = list(findings)
    penalty = sum(
        SEVERITY_WEIGHTS.get(_severity(f), 0.0) * max(0.0, min(1.0, f.confidence_score))
        for f in findings
    )
    score = max(0.0, 1.0 - penalty)
    if any(_severity(f) == "critical" for f in findings):
        score = min(score, CRITICAL_CAP)
    return round(score, 4)


def recommend(score: float, counts: SeverityCounts, *, failed_checks: int, rule_findings: int) -> str:
    """APPROVE only when every check ran and nothing serious was found."""
    if failed_checks or rule_findings or counts.blocking or score < APPROVE_MIN_SCORE:
        return "REVIEW_REQUIRED"
    return "APPROVE"


def summarize(counts: SeverityCounts, *, agents_run: int) -> str:
    """One sentence from the computed counts; never "minimal risk" next to a serious finding."""
    if counts.total == 0:
        return f"No compliance issues were found by the {agents_run} check(s) that ran."
    if counts.blocking:
        return (f"Contract has significant compliance issues: {counts.total} finding(s), including "
                f"{counts.critical} critical and {counts.high} high severity.")
    minor = f"{counts.medium} medium, {counts.low} low, {counts.info} informational"
    return f"Contract has {counts.total} finding(s) ({minor}) and no critical or high severity issue."
