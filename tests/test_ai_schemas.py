"""Tests for AI output schema validation and markdown fence stripping."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.schemas.responses import strip_markdown_fences, validate_ai_output


def _valid_payload() -> dict:
    return {
        "explanation": "Calculates a bill total and applies a 10% discount when total > 1000.",
        "issues": [
            {
                "category": "readability",
                "severity": "medium",
                "description": "Single-letter parameter and variable names (p, q, t, d).",
                "status": "potential issue",
            },
            "Possible floating-point rounding inaccuracy for currency.",
        ],
        "modernized_code": (
            "public class Bill {\n"
            "    public double calculate(double price, int quantity) {\n"
            "        double total = price * quantity;\n"
            "        double discount = total > 1000 ? total * 0.10 : 0;\n"
            "        return total - discount;\n"
            "    }\n"
            "}"
        ),
        "changes": [
            {
                "summary": "Renamed variables p, q, t, d to price, quantity, total, discount.",
                "reason": "Improves code clarity without changing behavior.",
            }
        ],
        "test_cases": [
            {
                "name": "testExactThreshold",
                "description": "Total exactly 1000 receives no discount.",
                "java_test_method": (
                    "@Test\n"
                    "void testExactThreshold() {\n"
                    "    Bill bill = new Bill();\n"
                    "    assertEquals(1000.0, bill.calculate(100.0, 10), 0.001);\n"
                    "}"
                ),
            }
        ],
        "assumptions_and_risks": [
            "Negative price or quantity behavior is unspecified in the original code."
        ],
    }


def test_valid_json_passes_validation():
    raw = json.dumps(_valid_payload())
    validated, error = validate_ai_output(raw)
    assert error is None
    assert validated is not None
    assert validated.explanation.startswith("Calculates")
    assert len(validated.issues) == 2
    assert all("potential" in issue.status.lower() for issue in validated.issues)


def test_fenced_json_is_stripped_and_validated():
    raw = "```json\n" + json.dumps(_valid_payload(), indent=2) + "\n```"
    assert strip_markdown_fences(raw).startswith("{")
    validated, error = validate_ai_output(raw)
    assert error is None
    assert validated is not None
    assert validated.test_cases[0].name == "testExactThreshold"


def test_plain_fenced_json_is_stripped_and_validated():
    raw = "```\n" + json.dumps(_valid_payload()) + "\n```"
    validated, error = validate_ai_output(raw)
    assert error is None
    assert validated is not None


def test_malformed_json_returns_clear_error():
    validated, error = validate_ai_output("{not valid json")
    assert validated is None
    assert error is not None
    assert error.ok is False
    assert "not valid JSON" in error.error
    assert error.details


def test_missing_required_keys_returns_clear_error():
    partial = {"explanation": "Only explanation present."}
    validated, error = validate_ai_output(json.dumps(partial))
    assert validated is None
    assert error is not None
    assert "missing required keys" in error.error.lower()
    assert any("modernized_code" in d for d in error.details)


def test_non_object_json_returns_clear_error():
    validated, error = validate_ai_output("[1, 2, 3]")
    assert validated is None
    assert error is not None
    assert "must be an object" in error.error


def test_empty_output_returns_clear_error():
    validated, error = validate_ai_output("   ")
    assert validated is None
    assert error is not None
    assert "empty" in error.error.lower()
