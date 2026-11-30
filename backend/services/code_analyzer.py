"""Service for explaining legacy Java code and identifying potential issues."""

from __future__ import annotations

from typing import Any

from backend.services.gemini_service import GeminiService


class CodeAnalyzer:
    """Coordinates legacy code explanation and potential issue identification."""

    def __init__(self, gemini_service: GeminiService | None = None):
        self.gemini_service = gemini_service or GeminiService()

    def analyze(self, source_code: str, filename: str | None = None) -> dict[str, Any]:
        """Analyze legacy Java source code and return explanation, potential issues, and risks."""
        result = self.gemini_service.analyze_and_modernize(
            source_code=source_code,
            filename=filename,
            preserve_signatures=True,
        )
        return {
            "ok": True,
            "explanation": result["explanation"],
            "issues": result["issues"],
            "assumptions_and_risks": result["assumptions_and_risks"],
            "elapsed_ms": result.get("elapsed_ms"),
            "model": result.get("model"),
            # Include full validated payload so callers can avoid duplicate AI round-trips if desired
            "modernized_code": result["modernized_code"],
            "changes": result["changes"],
            "test_cases": result["test_cases"],
        }
