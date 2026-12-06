"""System-One Clinical Router and Split-Conformal Abstention application service."""

from __future__ import annotations

import time
from typing import Any

from application.verification_links import build_verification_links, select_referenced_documents
from config import Config
from domain.conformal_scorer import (
    audit_booklet_doses,
    compute_conformal_quantile,
    evaluate_conformal_metrics,
    residual_quantiles_summary,
    score_intent_probabilities,
)
from domain.errors import ValidationError
from domain.followup_ranker import rank_follow_up_questions
from domain.models import (
    IN_SCOPE_VACCINES,
    SUPPORTED_LANGUAGES,
    CalibrationReport,
    ExtractedDose,
    SystemOneDecision,
    normalize_language,
)
from domain.ports import SemanticCalibratorPort
from domain.swiss_regulatory_catalog import (
    OFFICIAL_DOCUMENTS,
    SWISS_CANTONS,
    cantonal_override_alerts_for,
    detect_out_of_scope_signals,
    extract_in_scope_vaccines,
    normalize_canton,
)
from infrastructure.calibration_benchmark import (
    DEFAULT_CALIBRATION_RESIDUALS,
    DEFAULT_OOD_PROBE_RESIDUALS,
)
from infrastructure.gemini_calibrator import GeminiSemanticCalibrator

_DOCTOR_RED_FLAGS = frozenset(
    {
        "pregnancy", "pregnant", "schwangerschaft", "grossesse", "gravidanza", "embarazo",
        "immunodeficiency", "immunosuppression", "immunschwäche", "immunodeficience",
        "unknown_vaccination_status", "post_exposure", "incomplete_dt_primary",
        "under_3_dt_doses", "live_vaccine_first_dose", "age_under_16", "autoimmune_disease",
    }
)


def _parse_doses(raw_doses: Any) -> list[ExtractedDose]:
    if not raw_doses:
        return []
    if not isinstance(raw_doses, list):
        raise ValidationError("'extracted_doses' must be a list of booklet dose objects.")
    doses: list[ExtractedDose] = []
    for item in raw_doses:
        if not isinstance(item, dict):
            raise ValidationError("Each item in 'extracted_doses' must be a JSON object.")
        hyps = tuple(str(h) for h in (item.get("hypotheses") or []))
        doses.append(
            ExtractedDose(
                vaccine=str(item.get("vaccine") or ""),
                date=str(item["date"]) if item.get("date") is not None else None,
                confidence=float(item.get("confidence", 1.0)),
                ambiguous=bool(item.get("ambiguous", False)),
                contradictory=bool(item.get("contradictory", False)),
                unreadable=bool(item.get("unreadable", False)),
                hypotheses=hyps,
            )
        )
    return doses


def _parse_age(raw_age: Any) -> int | None:
    if raw_age is None or raw_age == "":
        return None
    age = int(raw_age)
    if age < 0 or age > 125:
        raise ValidationError("'age' must be between 0 and 125 years.")
    return age


def _parse_red_flags(raw_flags: Any, text: str, age: int | None) -> tuple[tuple[str, ...], bool]:
    supplied = raw_flags is not None
    flags: list[str] = []
    if isinstance(raw_flags, list):
        flags.extend(str(f).strip().lower().replace(" ", "_") for f in raw_flags if str(f).strip())
    elif raw_flags is not None:
        raise ValidationError("'red_flags' must be a list of strings.")
    lower = text.lower()
    for token, norm in (
        ("pregnant", "pregnancy"), ("schwanger", "pregnancy"), ("enceinte", "pregnancy"),
        ("embarazada", "pregnancy"), ("incinta", "pregnancy"),
        ("immunodefic", "immunodeficiency"), ("immunschw", "immunodeficiency"),
    ):
        if token in lower and norm not in flags:
            flags.append(norm)
    if age is not None and age < 16 and "age_under_16" not in flags:
        flags.append("age_under_16")
    return tuple(flags), supplied


class SystemOneService:
    """Evaluates System-One routing, follow-up information gain, and conformal abstention."""

    def __init__(
        self,
        config: Config,
        semantic_calibrator: SemanticCalibratorPort | None = None,
    ) -> None:
        self._config = config
        self._calibrator = semantic_calibrator or GeminiSemanticCalibrator(config)
        self._residuals: list[float] = list(DEFAULT_CALIBRATION_RESIDUALS)
        self._alpha: float = config.conformal_alpha
        self._q_hat: float = compute_conformal_quantile(self._residuals, self._alpha)

    def health_status(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "service": self._config.service_name,
            "model_id": self._config.model_id,
            "conformal_alpha": self._alpha,
            "conformal_q_hat": round(self._q_hat, 4),
            "gemini_calibrator_active": self._calibrator.enabled,
            "zero_retention_ram_only": True,
        }

    def model_info(self) -> dict[str, Any]:
        return {
            "model_id": self._config.model_id,
            "architecture": "SystemOneCalibratedRouterWithSplitConformalAbstention",
            "supported_languages": list(SUPPORTED_LANGUAGES),
            "in_scope_vaccines": list(IN_SCOPE_VACCINES),
            "in_scope_documents": list(OFFICIAL_DOCUMENTS.keys()),
            "supported_cantons_count": len(SWISS_CANTONS),
            "conformal_calibration": {
                "alpha": self._alpha,
                "target_coverage": round(1.0 - self._alpha, 4),
                "q_hat": round(self._q_hat, 4),
                "n_calibration": len(self._residuals),
            },
            "clocks": {
                "pack_freeze_date": self._config.pack_freeze_date,
                "reference_eval_date": self._config.reference_eval_date,
                "klv_effective_date": self._config.klv_effective_date,
            },
            "gemini_semantic_calibrator_enabled": self._calibrator.enabled,
        }

    def evaluate_system_one(self, payload: dict[str, Any]) -> SystemOneDecision:
        """Score a counter, chat, or booklet query and enforce deterministic abstention."""
        started = time.perf_counter()
        text = str(payload.get("text") or "").strip()
        doses = _parse_doses(payload.get("extracted_doses"))
        if not text and not doses and not payload.get("vaccines"):
            raise ValidationError("Provide 'text', 'vaccines', or 'extracted_doses'.")
        language = normalize_language(payload.get("language"), default="DE")
        canton = normalize_canton(payload.get("canton"))
        age = _parse_age(payload.get("age"))
        red_flags, flags_supplied = _parse_red_flags(payload.get("red_flags"), text, age)
        explicit_vaccs = payload.get("vaccines") if isinstance(payload.get("vaccines"), list) else None
        vaccines = extract_in_scope_vaccines(text, explicit_vaccs, doses)
        oos_signals = detect_out_of_scope_signals(text, doses)
        booklet_issues = audit_booklet_doses(
            doses, self._config.booklet_min_confidence, self._config.reference_eval_date
        )
        return self._build_decision(
            text=text, language=language, canton=canton, age=age,
            red_flags=red_flags, flags_supplied=flags_supplied,
            vaccines=vaccines, doses=doses, oos_signals=oos_signals,
            booklet_issues=booklet_issues, started=started,
        )

    def _build_decision(
        self, *, text: str, language: str, canton: str | None, age: int | None,
        red_flags: tuple[str, ...], flags_supplied: bool, vaccines: tuple[str, ...],
        doses: list[ExtractedDose], oos_signals: dict[str, list[str]],
        booklet_issues: list[str], started: float,
    ) -> SystemOneDecision:
        probs = score_intent_probabilities(text, vaccines, canton, bool(doses), oos_signals)
        pen = 0.52 if (oos_signals or booklet_issues) else (0.12 if not vaccines and not doses else 0.0)
        top_intent, conformal = evaluate_conformal_metrics(
            probs, self._residuals, self._alpha, self._q_hat, pen, self._calibrator.score_ambiguity(text, language)
        )
        reasons = _collect_abstention_reasons(oos_signals, booklet_issues, conformal.in_prediction_set)
        abstain = bool(reasons)
        links = build_verification_links(self._config, canton, oos_signals, booklet_issues, text) if abstain else ()
        follow_ups = rank_follow_up_questions(language, age, canton, flags_supplied, vaccines, doses, self._config.booklet_relay_confidence)
        return SystemOneDecision(
            model_id=self._config.model_id, abstain=abstain, verdict=_resolve_verdict(abstain, red_flags, age, canton),
            calibrated_intent="out_of_scope_abstention" if abstain else top_intent,
            intent_probabilities=probs, language=language, canton=canton, age=age, detected_vaccines=vaccines,
            out_of_scope_topics=tuple(t for items in oos_signals.values() for t in items), active_red_flags=red_flags,
            cantonal_override_alerts=cantonal_override_alerts_for(canton, vaccines),
            referenced_documents=select_referenced_documents(vaccines, canton, text),
            follow_up_questions=follow_ups, conformal=conformal, abstention_reasons=reasons,
            verification_links=links, latency_ms=(time.perf_counter() - started) * 1000.0,
        )

    def calibrate(self, payload: dict[str, Any]) -> CalibrationReport:
        """Run split-conformal calibration over validation residuals and report coverage."""
        alpha = float(payload.get("alpha", self._alpha))
        raw_res = payload.get("residuals")
        residuals = (
            [float(x) for x in raw_res]
            if isinstance(raw_res, list) and raw_res
            else list(DEFAULT_CALIBRATION_RESIDUALS)
        )
        raw_ood = payload.get("ood_residuals")
        ood_scores = (
            [float(x) for x in raw_ood]
            if isinstance(raw_ood, list) and raw_ood
            else list(DEFAULT_OOD_PROBE_RESIDUALS)
        )
        q_hat = compute_conformal_quantile(residuals, alpha)
        covered = sum(1 for r in residuals if r <= q_hat)
        emp_cov = covered / len(residuals)
        ood_abstained = sum(1 for s in ood_scores if s > q_hat) / len(ood_scores)
        mean_set_size = round(1.0 + max(0.0, (q_hat - 0.35) * 1.15), 3)
        apply_update = bool(payload.get("apply", True))
        if apply_update:
            self._alpha, self._residuals, self._q_hat = alpha, residuals, q_hat
        return CalibrationReport(
            model_id=self._config.model_id, alpha=alpha, n_calibration=len(residuals),
            target_coverage=1.0 - alpha, empirical_coverage=emp_cov, q_hat=q_hat,
            mean_prediction_set_size=mean_set_size, ood_abstention_rate=ood_abstained,
            applied=apply_update, residual_quantiles=residual_quantiles_summary(residuals),
        )


def _collect_abstention_reasons(
    oos_signals: dict[str, list[str]], booklet_issues: list[str], in_pred_set: bool
) -> tuple[str, ...]:
    reasons: list[str] = []
    if "non_case_vaccine" in oos_signals:
        joined = ", ".join(oos_signals["non_case_vaccine"])
        reasons.append(f"Requested vaccine/topic ({joined}) is outside the verified 8-vaccine D01-D05/T01 scope.")
    if "product_smpc" in oos_signals:
        reasons.append("Brand-specific SmPC, excipient, or storage question requires official Swissmedicinfo verification.")
    if "clinical_diagnosis" in oos_signals:
        reasons.append("Diagnostic or prescribing request is outside pharmacy vaccination navigation scope.")
    if "foreign_jurisdiction" in oos_signals:
        reasons.append("Non-Swiss vaccination guideline requested; Tess is strictly grounded in Swiss BAG/T01 sources.")
    reasons.extend(booklet_issues)
    if not reasons and not in_pred_set:
        reasons.append("Split-conformal nonconformity score exceeded calibrated q_hat threshold (alpha = 0.05).")
    return tuple(reasons)


def _resolve_verdict(
    abstain: bool, red_flags: tuple[str, ...], age: int | None, canton: str | None
) -> str:
    if abstain:
        return "i_dont_know"
    if any(flag in _DOCTOR_RED_FLAGS for flag in red_flags):
        return "doctor_needed"
    if age is None or canton is None:
        return "information_missing"
    return "proceed_to_rule_engine"
