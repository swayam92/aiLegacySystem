"""Analysis API routes (explanation, potential issues, and sample listing)."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from backend.routes.validation import (
    InputValidationError,
    extract_java_input,
    is_trusted_sample_code,
    list_trusted_samples,
)
from backend.services.code_analyzer import CodeAnalyzer
from backend.services.gemini_service import GeminiServiceError


analysis_bp = Blueprint("analysis", __name__)


def _get_analyzer() -> CodeAnalyzer:
    factory = current_app.config.get("ANALYZER_FACTORY")
    if callable(factory):
        return factory()
    return CodeAnalyzer()


@analysis_bp.get("/samples")
def get_samples():
    """Return all built-in trusted demo samples."""
    samples = list_trusted_samples()
    return jsonify({"ok": True, "samples": samples}), 200


@analysis_bp.post("/analyze")
def analyze_code():
    """Explain legacy Java source code and list potential issues."""
    try:
        source_code, filename = extract_java_input(request)
        analyzer = _get_analyzer()
        result = analyzer.analyze(source_code=source_code, filename=filename)
        result["is_trusted_sample"] = is_trusted_sample_code(source_code)
        return jsonify(result), 200
    except InputValidationError as exc:
        return jsonify({"ok": False, "error": exc.message}), exc.status_code
    except GeminiServiceError as exc:
        return jsonify(exc.to_dict()), exc.status_code
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Unexpected analysis error: {exc}"}), 500
