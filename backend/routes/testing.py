"""Testing, comparison, combined verify, and report download routes."""

from __future__ import annotations

from pathlib import Path
import re

from flask import Blueprint, current_app, jsonify, request, send_from_directory

from backend.routes.validation import (
    InputValidationError,
    extract_java_input,
    is_trusted_sample_code,
    list_trusted_samples,
)
from backend.services.gemini_service import GeminiServiceError
from backend.services.java_runner import JavaRunner, UnsafeExecutionError
from backend.services.modernizer import CodeModernizer
from backend.services.result_comparator import ResultComparator
from backend.services.test_generator import TestGenerator


testing_bp = Blueprint("testing", __name__)
_SAFE_REPORT_NAME_RE = re.compile(r"^report_[A-Za-z0-9_]+\.(?:json|md)$")


def _build_runner() -> JavaRunner:
    return JavaRunner(
        timeout_seconds=int(current_app.config.get("JAVA_TIMEOUT_SECONDS", 10)),
        use_docker=bool(current_app.config.get("USE_DOCKER_RUNNER", False)),
    )


def _get_modernizer() -> CodeModernizer:
    factory = current_app.config.get("MODERNIZER_FACTORY")
    if callable(factory):
        return factory()
    return CodeModernizer()


def _get_reports_dir() -> Path:
    configured = current_app.config.get("REPORTS_DIR")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[2] / "reports"


@testing_bp.post("/generate-tests")
def generate_tests():
    """Generate a JUnit 5 test class from AI test_cases and validate compilation."""
    payload = request.get_json(silent=True) or {}
    original_code = payload.get("original_code") or payload.get("code") or ""
    test_cases = payload.get("test_cases") or []

    if not isinstance(original_code, str) or not original_code.strip():
        return jsonify({"ok": False, "error": "'original_code' is required."}), 400
    if not isinstance(test_cases, list):
        return jsonify({"ok": False, "error": "'test_cases' must be a list."}), 400

    try:
        runner = _build_runner()
        generator = TestGenerator(java_runner=runner)
        result = generator.generate_and_validate(
            original_code=original_code,
            test_cases=test_cases,
            allow_local_compile=True,
        )
        return jsonify(result), 200
    except UnsafeExecutionError as exc:
        return jsonify({"ok": False, "error": exc.message}), 403
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Test generation failed: {exc}"}), 500


@testing_bp.post("/run-tests")
def run_tests():
    """Compile and execute JUnit 5 tests against a single Java source file."""
    payload = request.get_json(silent=True) or {}
    source_code = payload.get("code") or payload.get("source_code") or ""
    test_code = payload.get("test_code") or ""

    if not isinstance(source_code, str) or not source_code.strip():
        return jsonify({"ok": False, "error": "'code' is required."}), 400
    if not isinstance(test_code, str) or not test_code.strip():
        return jsonify({"ok": False, "error": "'test_code' is required."}), 400

    try:
        runner = _build_runner()
        result = runner.run_tests(source_code=source_code, test_code=test_code)
        return jsonify(result), 200
    except UnsafeExecutionError as exc:
        return jsonify({"ok": False, "error": exc.message}), 403
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Test execution failed: {exc}"}), 500


@testing_bp.post("/compare")
def compare_versions():
    """Run identical JUnit 5 tests on original and modernized code and flag differences."""
    payload = request.get_json(silent=True) or {}
    original_code = payload.get("original_code") or ""
    modernized_code = payload.get("modernized_code") or ""
    test_code = payload.get("test_code") or ""
    test_cases = payload.get("test_cases") or []

    if not isinstance(original_code, str) or not original_code.strip():
        return jsonify({"ok": False, "error": "'original_code' is required."}), 400
    if not isinstance(modernized_code, str) or not modernized_code.strip():
        return jsonify({"ok": False, "error": "'modernized_code' is required."}), 400

    runner = _build_runner()
    if not isinstance(test_code, str) or not test_code.strip():
        if not isinstance(test_cases, list) or not test_cases:
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": "Provide either 'test_code' or non-empty 'test_cases'.",
                    }
                ),
                400,
            )
        generator = TestGenerator(java_runner=runner)
        _, _, test_code = generator.build_junit_source(original_code, test_cases)

    try:
        comparator = ResultComparator(java_runner=runner, reports_dir=_get_reports_dir())
        report = comparator.compare(
            original_code=original_code,
            modernized_code=modernized_code,
            test_code=test_code,
            save_report=True,
        )
        return jsonify(report), 200
    except UnsafeExecutionError as exc:
        return jsonify({"ok": False, "error": exc.message}), 403
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Comparison failed: {exc}"}), 500


@testing_bp.post("/modernize-and-verify")
def modernize_and_verify():
    """Run the full pipeline: validate -> analyze/modernize -> generate tests -> compare -> report."""
    try:
        source_code, filename = extract_java_input(request)
        payload = request.get_json(silent=True) or {}
        use_sample_tests = bool(payload.get("use_sample_tests", False))

        modernizer = _get_modernizer()
        mod_result = modernizer.modernize(source_code=source_code, filename=filename)
        mod_result["is_trusted_sample"] = is_trusted_sample_code(source_code)

        runner = _build_runner()
        generator = TestGenerator(java_runner=runner)

        chosen_test_code = None
        generated_tests = None
        if use_sample_tests and mod_result["is_trusted_sample"]:
            for sample in list_trusted_samples():
                if sample.get("test_code") and sample["source_code"].replace("\r\n", "\n").strip() == source_code.replace("\r\n", "\n").strip():
                    chosen_test_code = sample["test_code"]
                    break

        if chosen_test_code is None:
            generated_tests = generator.generate_and_validate(
                original_code=source_code,
                test_cases=mod_result.get("test_cases", []),
                allow_local_compile=True,
            )
            chosen_test_code = generated_tests["test_code"]

        comparator = ResultComparator(java_runner=runner, reports_dir=_get_reports_dir())
        comparison = comparator.compare(
            original_code=source_code,
            modernized_code=mod_result["modernized_code"],
            test_code=chosen_test_code,
            save_report=True,
        )

        return (
            jsonify(
                {
                    "ok": True,
                    "modernization": mod_result,
                    "generated_tests": generated_tests,
                    "comparison": comparison,
                }
            ),
            200,
        )
    except InputValidationError as exc:
        return jsonify({"ok": False, "error": exc.message}), exc.status_code
    except GeminiServiceError as exc:
        return jsonify(exc.to_dict()), exc.status_code
    except UnsafeExecutionError as exc:
        return jsonify({"ok": False, "error": exc.message}), 403
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Pipeline failed: {exc}"}), 500


@testing_bp.get("/reports")
def list_reports():
    """List recent saved JSON/Markdown verification reports."""
    reports_dir = _get_reports_dir()
    if not reports_dir.exists():
        return jsonify({"ok": True, "reports": []}), 200

    items = []
    for json_path in sorted(reports_dir.glob("report_*.json"), reverse=True)[:15]:
        report_id = json_path.stem
        md_path = reports_dir / f"{report_id}.md"
        items.append(
            {
                "report_id": report_id,
                "json_filename": json_path.name,
                "markdown_filename": md_path.name if md_path.is_file() else None,
            }
        )
    return jsonify({"ok": True, "reports": items}), 200


@testing_bp.get("/reports/<filename>")
def download_report(filename: str):
    """Serve a generated JSON or Markdown report from reports/."""
    if not _SAFE_REPORT_NAME_RE.match(filename):
        return jsonify({"ok": False, "error": "Invalid report filename."}), 400
    reports_dir = _get_reports_dir()
    target = reports_dir / filename
    if not target.is_file():
        return jsonify({"ok": False, "error": "Report not found."}), 404
    return send_from_directory(str(reports_dir), filename, as_attachment=True)
