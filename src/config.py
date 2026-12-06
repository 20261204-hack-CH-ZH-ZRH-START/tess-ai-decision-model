"""Centralized environment configuration for tess-ai-decision-model."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _parse_dotenv_file(env_path: Path) -> dict[str, str]:
    if not env_path.is_file():
        return {}
    parsed: dict[str, str] = {}
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        parsed[key.strip()] = value.strip().strip("'\"")
    return parsed


def _read_str(source: dict[str, str], key: str, default: str) -> str:
    raw = source.get(key)
    return raw.strip() if raw is not None and raw.strip() != "" else default


def _read_int(source: dict[str, str], key: str, default: int) -> int:
    raw = source.get(key)
    return int(raw.strip()) if raw is not None and raw.strip() != "" else default


def _read_float(source: dict[str, str], key: str, default: float) -> float:
    raw = source.get(key)
    return float(raw.strip()) if raw is not None and raw.strip() != "" else default


def _read_bool(source: dict[str, str], key: str, default: bool) -> bool:
    raw = source.get(key)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Config:
    """Immutable runtime settings loaded exclusively via Config.from_env()."""

    service_name: str
    environment: str
    host: str
    port: int
    log_level: str
    allowed_origins: tuple[str, ...]
    model_id: str
    conformal_alpha: float
    booklet_min_confidence: float
    booklet_relay_confidence: float
    pack_freeze_date: str
    reference_eval_date: str
    klv_effective_date: str
    link_l01_infovac: str
    link_l02_swissmedicinfo: str
    link_l03_bag_impfplan: str
    link_l04_bag_klv: str
    doc_d04_pharmasuisse: str
    gemini_calibration_enabled: bool
    google_api_key: str
    gemini_model_id: str
    gemini_api_base_url: str
    gemini_timeout_seconds: float

    @classmethod
    def from_env(
        cls,
        overrides: dict[str, str] | None = None,
        dotenv_path: Path | None = None,
    ) -> Config:
        repo_dotenv = dotenv_path or Path(__file__).resolve().parent.parent / ".env"
        merged: dict[str, str] = _parse_dotenv_file(repo_dotenv)
        merged.update(os.environ)
        if overrides:
            merged.update(overrides)
        return _config_from_map(merged)


def _parse_origins(merged: dict[str, str]) -> tuple[str, ...]:
    raw = _read_str(merged, "ALLOWED_ORIGINS", "")
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def _config_from_map(merged: dict[str, str]) -> Config:
    ps_default = (
        "https://pharmasuisse.org/system/files/media/documents/2026-11/"
        "261111_Erlaubte%20Impfungen%20in%20der%20Apotheke%20nach%20Kantonen.pdf"
    )
    return Config(
        service_name=_read_str(merged, "TESS_SERVICE_NAME", "tess-ai-decision-model"),
        environment=_read_str(merged, "TESS_ENV", "development"),
        host=_read_str(merged, "TESS_HOST", "0.0.0.0"),
        port=_read_int(merged, "TESS_DECISION_MODEL_PORT", 8084),
        log_level=_read_str(merged, "LOG_LEVEL", "INFO").upper(),
        allowed_origins=_parse_origins(merged),
        model_id=_read_str(merged, "SYSTEM_ONE_MODEL_ID", "tess/System-One-Conformal-Router-v1"),
        conformal_alpha=_read_float(merged, "CONFORMAL_ALPHA", 0.05),
        booklet_min_confidence=_read_float(merged, "BOOKLET_MIN_CONFIDENCE", 0.55),
        booklet_relay_confidence=_read_float(merged, "BOOKLET_RELAY_CONFIDENCE", 0.80),
        pack_freeze_date=_read_str(merged, "PACK_FREEZE_DATE", "2026-12-02"),
        reference_eval_date=_read_str(merged, "REFERENCE_EVAL_DATE", "2026-12-05"),
        klv_effective_date=_read_str(merged, "KLV_EFFECTIVE_DATE", "2027-01-01"),
        link_l01_infovac=_read_str(merged, "OFFICIAL_LINK_L01_INFOVAC", "https://www.infovac.ch"),
        link_l02_swissmedicinfo=_read_str(merged, "OFFICIAL_LINK_L02_SWISSMEDICINFO", "https://www.swissmedicinfo.ch"),
        link_l03_bag_impfplan=_read_str(merged, "OFFICIAL_LINK_L03_BAG_IMPFPLAN", "https://www.bag.admin.ch/de/schweizerischer-impfplan"),
        link_l04_bag_klv=_read_str(merged, "OFFICIAL_LINK_L04_BAG_KLV", "https://www.bag.admin.ch/de/prophylaktische-impfungen"),
        doc_d04_pharmasuisse=_read_str(merged, "OFFICIAL_DOC_D04_PHARMASUISSE", ps_default),
        gemini_calibration_enabled=_read_bool(merged, "GEMINI_CALIBRATION_ENABLED", False),
        google_api_key=_read_str(merged, "GOOGLE_API_KEY", ""),
        gemini_model_id=_read_str(merged, "GEMINI_MODEL_ID", "gemini-2.5-flash"),
        gemini_api_base_url=_read_str(merged, "GEMINI_API_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"),
        gemini_timeout_seconds=_read_float(merged, "GEMINI_TIMEOUT_SECONDS", 2.5),
    )
