"""Split-conformal quantile mathematics, intent probability scoring, and booklet audit."""

from __future__ import annotations

import math
import re
from datetime import date

from domain.errors import ValidationError
from domain.models import CLINICAL_INTENTS, ConformalMetrics, ExtractedDose

_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_CH_DATE_RE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})$")


def compute_conformal_quantile(residuals: list[float], alpha: float) -> float:
    """Compute finite-sample split-conformal quantile q_hat at ceil((n+1)*(1-alpha))."""
    if not residuals:
        raise ValidationError("Calibration residuals list must not be empty.")
    if alpha <= 0.0 or alpha >= 1.0:
        raise ValidationError("Conformal alpha must lie strictly in (0.0, 1.0).")
    ordered = sorted(max(0.0, min(1.5, float(r))) for r in residuals)
    n = len(ordered)
    rank = math.ceil((n + 1) * (1.0 - alpha))
    idx = max(0, min(n - 1, rank - 1))
    return ordered[idx]


def residual_quantiles_summary(residuals: list[float]) -> dict[str, float]:
    """Compute p50, p90, p95, and max summary statistics over calibration residuals."""
    ordered = sorted(float(r) for r in residuals)
    n = len(ordered)
    return {
        "p50": ordered[min(n - 1, n // 2)],
        "p90": ordered[min(n - 1, int(0.90 * (n - 1)))],
        "p95": ordered[min(n - 1, int(0.95 * (n - 1)))],
        "max": ordered[-1],
    }


def parse_clinical_date(raw_date: str | None) -> date | None:
    """Parse YYYY-MM-DD or Swiss DD.MM.YYYY booklet date; return None if malformed."""
    if not raw_date or not raw_date.strip():
        return None
    s = raw_date.strip()
    m_iso = _ISO_DATE_RE.match(s)
    if m_iso:
        return _safe_date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
    m_ch = _CH_DATE_RE.match(s)
    if m_ch:
        return _safe_date(int(m_ch.group(3)), int(m_ch.group(2)), int(m_ch.group(1)))
    return None


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def audit_booklet_doses(
    doses: list[ExtractedDose], min_confidence: float, reference_date_str: str
) -> list[str]:
    """Detect unreadable or contradictory booklet entries forcing deterministic abstention."""
    ref_date = parse_clinical_date(reference_date_str) or date(2026, 12, 5)
    issues: list[str] = []
    seen_dates_by_slot: dict[str, str] = {}
    for idx, dose in enumerate(doses):
        if dose.unreadable or dose.confidence < min_confidence:
            issues.append(
                f"Booklet entry #{idx + 1} ('{dose.vaccine or 'unknown'}') is unreadable or below OCR confidence floor ({dose.confidence:.2f} < {min_confidence:.2f})."
            )
            continue
        if dose.contradictory:
            issues.append(f"Booklet entry #{idx + 1} ('{dose.vaccine}') contains contradictory clinical annotations.")
        if dose.date is not None:
            parsed = parse_clinical_date(dose.date)
            if parsed is None:
                issues.append(f"Booklet entry #{idx + 1} has unreadable/malformed date '{dose.date}'.")
            elif parsed > ref_date:
                issues.append(f"Booklet entry #{idx + 1} date '{dose.date}' lies in the future relative to {reference_date_str}.")
            slot = f"{dose.vaccine.lower().strip()}#{idx}"
            seen_dates_by_slot[slot] = dose.date
    return issues


def score_intent_probabilities(
    text: str,
    vaccines: tuple[str, ...],
    canton: str | None,
    has_doses: bool,
    oos_signals: dict[str, list[str]],
) -> dict[str, float]:
    """Compute calibrated softmax probabilities across the 6 System-One intents."""
    lower = text.lower()
    logits = {intent: -1.4 for intent in CLINICAL_INTENTS}
    if oos_signals or (not vaccines and not has_doses and not _has_general_pharmacy_cue(lower)):
        logits["out_of_scope_abstention"] = 2.55
    else:
        logits["counter_triage"] = 1.95
        if has_doses or any(k in lower for k in ("booklet", "impfausweis", "carnet", "libretto", "cartilla")):
            logits["booklet_relay"] = 2.25
        if any(k in lower for k in ("klv", "okp", "insurance", "krankenkasse", "assurance", "2027", "reimburs", "kosten", "franchise")):
            logits["klv_reimbursement_check"] = 2.30
        if any(k in lower for k in ("patient", "handout", "explain", "qr", "nebenwirkung", "effets")):
            logits["patient_explainer"] = 2.20
        if canton and any(k in lower for k in ("canton", "kanton", "cantone", "allowed in", "erlaubt", "autoris")):
            logits["cantonal_authority_lookup"] = 2.22
    return _softmax(logits)


def _has_general_pharmacy_cue(lower: str) -> bool:
    cues = (
        "impfung", "impfplan", "vaccin", "vacuna", "apotheke", "pharmacie",
        "pharmacy", "farmacia", "booster", "auffrischung", "rappel", "richiamo", "refuerzo",
        "klv", "okp", "impfausweis", "carnet", "booklet",
    )
    return any(c in lower for c in cues)


def _softmax(logits: dict[str, float]) -> dict[str, float]:
    peak = max(logits.values())
    exps = {k: math.exp(v - peak) for k, v in logits.items()}
    denom = sum(exps.values())
    return {k: v / denom for k, v in exps.items()}


def evaluate_conformal_metrics(
    probs: dict[str, float],
    calibration_residuals: list[float],
    alpha: float,
    q_hat: float,
    evidence_penalty: float,
    semantic_delta: float,
) -> tuple[str, ConformalMetrics]:
    """Compute top intent, split-conformal nonconformity score, p-value, and prediction set."""
    top_intent = max(probs, key=lambda k: probs[k])
    total_penalty = evidence_penalty + semantic_delta
    score = min(1.5, (1.0 - probs[top_intent]) + total_penalty)
    greater_eq = sum(1 for r in calibration_residuals if r >= score)
    p_val = (greater_eq + 1.0) / (len(calibration_residuals) + 1.0)
    pred_set = tuple(
        intent
        for intent, p in sorted(probs.items(), key=lambda kv: kv[1], reverse=True)
        if intent != "out_of_scope_abstention" and ((1.0 - p) + total_penalty) <= q_hat
    )
    in_set = top_intent in pred_set and score <= q_hat
    return top_intent, ConformalMetrics(
        alpha=alpha,
        q_hat=q_hat,
        nonconformity_score=score,
        p_value=p_val,
        prediction_set=pred_set,
        in_prediction_set=in_set,
        semantic_ambiguity_delta=semantic_delta,
    )
