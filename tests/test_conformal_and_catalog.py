"""Unit tests for split-conformal math, Swiss regulatory catalog, and Gemini calibrator."""

from __future__ import annotations

import urllib.error
import unittest
from unittest.mock import patch

from config import Config
from domain.conformal_scorer import audit_booklet_doses, compute_conformal_quantile
from domain.errors import UnsupportedCantonError
from domain.models import ExtractedDose
from domain.swiss_regulatory_catalog import (
    cantonal_override_alerts_for,
    extract_in_scope_vaccines,
    normalize_canton,
)
from infrastructure.calibration_benchmark import DEFAULT_CALIBRATION_RESIDUALS
from infrastructure.gemini_calibrator import GeminiSemanticCalibrator
from infrastructure.logging_redactor import REDACTED_MASK, redact_value


class TestConformalAndSwissCatalog(unittest.TestCase):
    def test_split_conformal_quantile_guarantees_empirical_coverage(self) -> None:
        residuals = list(DEFAULT_CALIBRATION_RESIDUALS)
        q_hat = compute_conformal_quantile(residuals, alpha=0.05)
        covered = sum(1 for r in residuals if r <= q_hat) / len(residuals)
        self.assertGreaterEqual(covered, 0.95)
        self.assertGreater(q_hat, 0.60)
        self.assertLess(q_hat, 0.75)

    def test_brand_neutral_vaccine_normalization_and_cantonal_overrides(self) -> None:
        doses = [
            ExtractedDose(vaccine="Boostrix", date="14.05.2016"),
            ExtractedDose(vaccine="Encepur", date="10.04.2021"),
            ExtractedDose(vaccine="Shingrix", date="01.09.2025"),
            ExtractedDose(vaccine="Pneumovax 23", date="02.11.2022"),
            ExtractedDose(vaccine="Bexsero", date="19.03.2024"),
        ]
        mapped = extract_in_scope_vaccines("Grippe et RSV", None, doses)
        for expected in ("influenza", "fsme", "zoster", "dtpa", "pneumococcal", "meningococcal", "rsv"):
            self.assertIn(expected, mapped)

        ne_alerts = cantonal_override_alerts_for("NE", ("zoster", "pneumococcal"))
        self.assertEqual(len(ne_alerts), 2)
        self.assertTrue(any("over 65" in a for a in ne_alerts))
        self.assertTrue(any("cantonal text prevails" in a for a in ne_alerts))

        with self.assertRaises(UnsupportedCantonError):
            normalize_canton("XX")

    def test_booklet_auditor_flags_unreadable_future_and_contradictory_doses(self) -> None:
        bad_doses = [
            ExtractedDose(vaccine="dTpa", date="12.03.2020", confidence=0.39),
            ExtractedDose(vaccine="FSME", date="01.05.2029", confidence=0.95),
            ExtractedDose(vaccine="Zoster", date="99.99.2024", confidence=0.92, contradictory=True),
        ]
        issues = audit_booklet_doses(bad_doses, min_confidence=0.55, reference_date_str="2026-12-05")
        self.assertGreaterEqual(len(issues), 3)

    def test_gemini_calibrator_placeholder_guard_and_secret_redaction(self) -> None:
        placeholder_cfg = Config.from_env(
            overrides={
                "GEMINI_CALIBRATION_ENABLED": "true",
                "GOOGLE_API_KEY": "replace-with-real-key",
            }
        )
        cal_disabled = GeminiSemanticCalibrator(placeholder_cfg)
        self.assertFalse(cal_disabled.enabled)
        self.assertEqual(cal_disabled.score_ambiguity("Grippe Impfung?", "DE"), 0.0)

        live_cfg = Config.from_env(
            overrides={
                "GEMINI_CALIBRATION_ENABLED": "true",
                "GOOGLE_API_KEY": "AIzaSyTestKeyForUnitVerificationOnly1234",
            }
        )
        cal_live = GeminiSemanticCalibrator(live_cfg)
        self.assertTrue(cal_live.enabled)
        with patch(
            "urllib.request.urlopen",
            side_effect=urllib.error.URLError("simulated offline network"),
        ):
            self.assertEqual(cal_live.score_ambiguity("Grippe Impfung?", "DE"), 0.0)

        scrubbed = redact_value(
            None,
            {
                "google_api_key": "AIzaSyTestKeyForUnitVerificationOnly1234",
                "trace": "Key AIzaSyTestKeyForUnitVerificationOnly1234 was blocked",
            },
        )
        self.assertEqual(scrubbed["google_api_key"], REDACTED_MASK)
        self.assertIn(REDACTED_MASK, scrubbed["trace"])
