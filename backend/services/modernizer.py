"""Service for generating modernized Java code while preserving public signatures."""

from __future__ import annotations

from typing import Any

from backend.services.gemini_service import GeminiService


class CodeModernizer:
    """Coordinates Java code modernization and change summaries."""

    def __init__(self, gemini_service: GeminiService | None = None):
        self.gemini_service = gemini_service or GeminiService()

    def modernize(
        self,
        source_code: str,
        filename: str | None = None,
        preserve_signatures: bool = True,
    ) -> dict[str, Any]:
        """Generate a modernized version of the Java code and summarize changes."""
        result = self.gemini_service.analyze_and_modernize(
            source_code=source_code,
            filename=filename,
            preserve_signatures=preserve_signatures,
        )
        return {
            "ok": True,
            "original_code": source_code,
            "modernized_code": result["modernized_code"],
            "changes": result["changes"],
            "explanation": result["explanation"],
            "issues": result["issues"],
            "test_cases": result["test_cases"],
            "assumptions_and_risks": result["assumptions_and_risks"],
            "elapsed_ms": result.get("elapsed_ms"),
            "model": result.get("model"),
        }
