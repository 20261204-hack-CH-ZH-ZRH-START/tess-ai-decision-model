"""Optional Gemini semantic ambiguity scorer reading GOOGLE_API_KEY solely from Config."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from config import Config
from infrastructure.logging_redactor import get_structured_logger

_PLACEHOLDER_KEYS = frozenset(
    {"", "changeme", "replace-with-real-key", "your-api-key", "none", "null"}
)


def _has_real_api_key(raw_key: str) -> bool:
    cleaned = raw_key.strip()
    return bool(cleaned) and cleaned.lower() not in _PLACEHOLDER_KEYS


class GeminiSemanticCalibrator:
    """Optional bounded semantic ambiguity scorer; never overrides deterministic safety."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._logger = get_structured_logger(__name__, config.log_level)

    @property
    def enabled(self) -> bool:
        return bool(
            self._config.gemini_calibration_enabled
            and _has_real_api_key(self._config.google_api_key)
        )

    def score_ambiguity(self, text: str, language: str) -> float:
        """Return semantic ambiguity penalty in [0.0, 0.25]; 0.0 when disabled or unreachable."""
        if not self.enabled or not text.strip():
            return 0.0
        try:
            raw_json = self._invoke_gemini(text[:600], language)
            return _extract_bounded_score(raw_json)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
            self._logger.warning(
                "Gemini semantic ambiguity scorer unavailable; using deterministic baseline.",
                extra={"context": {"reason": type(exc).__name__}},
            )
            return 0.0

    def _invoke_gemini(self, snippet: str, language: str) -> dict[str, Any]:
        base = self._config.gemini_api_base_url.rstrip("/")
        url = f"{base}/models/{self._config.gemini_model_id}:generateContent"
        prompt = (
            "Score clinical ambiguity of this Swiss pharmacy vaccination query on [0.0, 0.25]. "
            f"Respond ONLY with JSON {{\"ambiguity\": <float>}}.\nLanguage: {language}\nQuery: {snippet}"
        )
        gen_cfg = {"temperature": 0.0, "maxOutputTokens": 32, "responseMimeType": "application/json"}
        body = json.dumps({"contents": [{"parts": [{"text": prompt}]}], "generationConfig": gen_cfg}).encode("utf-8")
        headers = {"Content-Type": "application/json", "x-goog-api-key": self._config.google_api_key}
        req = urllib.request.Request(url=url, data=body, method="POST", headers=headers)
        with urllib.request.urlopen(req, timeout=self._config.gemini_timeout_seconds) as resp:
            return json.loads(resp.read().decode("utf-8"))


def _extract_bounded_score(response_json: dict[str, Any]) -> float:
    candidates = response_json.get("candidates") or []
    if not candidates:
        return 0.0
    parts = candidates[0].get("content", {}).get("parts") or []
    if not parts:
        return 0.0
    parsed = json.loads(str(parts[0].get("text", "{}")))
    score = float(parsed.get("ambiguity", 0.0))
    return max(0.0, min(0.25, score))
