"""Modernization API routes."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from backend.routes.validation import (
    InputValidationError,
    extract_java_input,
    is_trusted_sample_code,
)
from backend.services.gemini_service import GeminiServiceError
from backend.services.modernizer import CodeModernizer


modernization_bp = Blueprint("modernization", __name__)


def _get_modernizer() -> CodeModernizer:
    factory = current_app.config.get("MODERNIZER_FACTORY")
    if callable(factory):
        return factory()
    return CodeModernizer()


@modernization_bp.post("/modernize")
def modernize_code():
    """Generate a modernized version of Java source code and explain changes."""
    try:
        source_code, filename = extract_java_input(request)
        payload = request.get_json(silent=True) or {}
        preserve_signatures = bool(payload.get("preserve_signatures", True))
        modernizer = _get_modernizer()
        result = modernizer.modernize(
            source_code=source_code,
            filename=filename,
            preserve_signatures=preserve_signatures,
        )
        result["is_trusted_sample"] = is_trusted_sample_code(source_code)
        return jsonify(result), 200
    except InputValidationError as exc:
        return jsonify({"ok": False, "error": exc.message}), exc.status_code
    except GeminiServiceError as exc:
        return jsonify(exc.to_dict()), exc.status_code
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Unexpected modernization error: {exc}"}), 500
