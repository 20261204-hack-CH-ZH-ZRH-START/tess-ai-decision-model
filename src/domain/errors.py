"""Typed domain exceptions for System-One clinical routing and calibration."""

from __future__ import annotations


class DecisionModelError(Exception):
    """Base error for System-One domain and calibration failures."""

    status_code: int = 500
    error_code: str = "decision_model_error"


class ValidationError(DecisionModelError):
    """Raised when request fields fail schema or domain validation."""

    status_code: int = 422
    error_code: str = "validation_error"


class UnsupportedLanguageError(ValidationError):
    """Raised when language is outside EN, ES, DE, FR, IT."""

    error_code: str = "unsupported_language"


class UnsupportedCantonError(ValidationError):
    """Raised when canton is not one of the 26 Swiss cantons."""

    error_code: str = "unsupported_canton"
