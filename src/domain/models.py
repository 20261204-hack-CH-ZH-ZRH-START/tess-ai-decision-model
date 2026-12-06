"""Domain entities and value objects for System-One routing and conformal abstention."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from domain.errors import UnsupportedLanguageError

SUPPORTED_LANGUAGES: tuple[str, ...] = ("EN", "ES", "DE", "FR", "IT")

IN_SCOPE_VACCINES: tuple[str, ...] = (
    "influenza",
    "covid19",
    "fsme",
    "zoster",
    "dtpa",
    "pneumococcal",
    "meningococcal",
    "rsv",
)

CLINICAL_INTENTS: tuple[str, ...] = (
    "counter_triage",
    "booklet_relay",
    "cantonal_authority_lookup",
    "klv_reimbursement_check",
    "patient_explainer",
    "out_of_scope_abstention",
)


def normalize_language(raw_language: str | None, default: str = "DE") -> str:
    """Validate and normalize ISO/BCP-47 language code into EN, ES, DE, FR, IT."""
    if raw_language is None or not raw_language.strip():
        return default
    code = raw_language.strip().replace("_", "-").split("-", 1)[0].upper()
    if code not in SUPPORTED_LANGUAGES:
        allowed = ", ".join(SUPPORTED_LANGUAGES)
        raise UnsupportedLanguageError(
            f"Unsupported language '{raw_language}'. Expected one of: {allowed}."
        )
    return code


@dataclass(frozen=True, slots=True)
class ExtractedDose:
    """Normalized vaccination booklet dose entry supplied for evidence screening."""

    vaccine: str
    date: str | None = None
    confidence: float = 1.0
    ambiguous: bool = False
    contradictory: bool = False
    unreadable: bool = False
    hypotheses: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class VerificationLink:
    """Approved official external source surfaced when System-One abstains."""

    id: str
    title: str
    url: str
    publisher: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "title": self.title,
            "url": self.url,
            "publisher": self.publisher,
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class FollowUpQuestion:
    """Outcome-changing follow-up question ranked by expected information gain."""

    id: str
    field: str
    question: str
    information_gain_bits: float
    outcome_axis: str
    priority_rank: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "field": self.field,
            "question": self.question,
            "information_gain_bits": round(self.information_gain_bits, 4),
            "outcome_axis": self.outcome_axis,
            "priority_rank": self.priority_rank,
        }


@dataclass(frozen=True, slots=True)
class ConformalMetrics:
    """Split-conformal nonconformity score and prediction set diagnostics."""

    alpha: float
    q_hat: float
    nonconformity_score: float
    p_value: float
    prediction_set: tuple[str, ...]
    in_prediction_set: bool
    semantic_ambiguity_delta: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha": round(self.alpha, 4),
            "target_coverage": round(1.0 - self.alpha, 4),
            "q_hat": round(self.q_hat, 4),
            "nonconformity_score": round(self.nonconformity_score, 4),
            "p_value": round(self.p_value, 4),
            "prediction_set": list(self.prediction_set),
            "in_prediction_set": self.in_prediction_set,
            "semantic_ambiguity_delta": round(self.semantic_ambiguity_delta, 4),
        }


@dataclass(frozen=True, slots=True)
class SystemOneDecision:
    """Full System-One routing, follow-up priority, and conformal abstention response."""

    model_id: str
    abstain: bool
    verdict: str
    calibrated_intent: str
    intent_probabilities: dict[str, float]
    language: str
    canton: str | None
    age: int | None
    detected_vaccines: tuple[str, ...]
    out_of_scope_topics: tuple[str, ...]
    active_red_flags: tuple[str, ...]
    cantonal_override_alerts: tuple[str, ...]
    referenced_documents: tuple[dict[str, str], ...]
    follow_up_questions: tuple[FollowUpQuestion, ...]
    conformal: ConformalMetrics
    abstention_reasons: tuple[str, ...] = field(default_factory=tuple)
    verification_links: tuple[VerificationLink, ...] = field(default_factory=tuple)
    latency_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "abstain": self.abstain,
            "verdict": self.verdict,
            "calibrated_intent": self.calibrated_intent,
            "intent_probabilities": {
                k: round(v, 4) for k, v in self.intent_probabilities.items()
            },
            "language": self.language,
            "canton": self.canton,
            "age": self.age,
            "detected_vaccines": list(self.detected_vaccines),
            "out_of_scope_topics": list(self.out_of_scope_topics),
            "active_red_flags": list(self.active_red_flags),
            "cantonal_override_alerts": list(self.cantonal_override_alerts),
            "referenced_documents": list(self.referenced_documents),
            "follow_up_questions": [q.to_dict() for q in self.follow_up_questions],
            "conformal": self.conformal.to_dict(),
            "abstention_reasons": list(self.abstention_reasons),
            "verification_links": [lnk.to_dict() for lnk in self.verification_links],
            "latency_ms": round(self.latency_ms, 3),
        }


@dataclass(frozen=True, slots=True)
class CalibrationReport:
    """Empirical coverage summary returned by POST /v1/calibrate."""

    model_id: str
    alpha: float
    n_calibration: int
    target_coverage: float
    empirical_coverage: float
    q_hat: float
    mean_prediction_set_size: float
    ood_abstention_rate: float
    applied: bool
    residual_quantiles: dict[str, float]

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "alpha": round(self.alpha, 4),
            "n_calibration": self.n_calibration,
            "target_coverage": round(self.target_coverage, 4),
            "empirical_coverage": round(self.empirical_coverage, 4),
            "q_hat": round(self.q_hat, 4),
            "mean_prediction_set_size": round(self.mean_prediction_set_size, 3),
            "ood_abstention_rate": round(self.ood_abstention_rate, 4),
            "applied": self.applied,
            "residual_quantiles": {
                k: round(v, 4) for k, v in self.residual_quantiles.items()
            },
        }
