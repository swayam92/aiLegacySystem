"""Flask application factory for LegacyLift AI."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template

# Ensure legacylift-ai root is on sys.path when invoked as `python backend/app.py`
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.routes.analysis import analysis_bp
from backend.routes.modernization import modernization_bp


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the LegacyLift AI Flask application."""
    load_dotenv(PROJECT_ROOT / ".env", override=True)

    frontend_dir = PROJECT_ROOT / "frontend"
    app = Flask(
        __name__,
        template_folder=str(frontend_dir / "templates"),
        static_folder=str(frontend_dir / "static"),
    )

    app.config.update(
        MAX_CODE_CHARS=int(os.environ.get("MAX_CODE_CHARS", "20000")),
        JAVA_TIMEOUT_SECONDS=int(os.environ.get("JAVA_TIMEOUT_SECONDS", "10")),
        USE_DOCKER_RUNNER=_parse_bool(os.environ.get("USE_DOCKER_RUNNER"), default=False),
        DEMO_SAMPLES_DIR=str(PROJECT_ROOT / "demo_samples"),
        REPORTS_DIR=str(PROJECT_ROOT / "reports"),
    )

    if test_config:
        app.config.update(test_config)

    app.register_blueprint(analysis_bp)
    app.register_blueprint(modernization_bp)

    # Phase 2 testing blueprint (registered when available)
    try:
        from backend.routes.testing import testing_bp

        app.register_blueprint(testing_bp)
    except ImportError:
        pass

    @app.get("/")
    def index():
        return render_template(
            "index.html",
            max_code_chars=app.config["MAX_CODE_CHARS"],
        )

    @app.get("/health")
    def health():
        return jsonify({"ok": True, "service": "LegacyLift AI"}), 200

    return app


if __name__ == "__main__":
    application = create_app()
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    debug = _parse_bool(os.environ.get("FLASK_DEBUG"), default=False)
    application.run(host=host, port=port, debug=debug)
