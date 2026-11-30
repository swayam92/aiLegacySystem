"""API endpoint and input validation tests using Flask test client with mocked Gemini."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app import create_app
from backend.services.code_analyzer import CodeAnalyzer
from backend.services.modernizer import CodeModernizer


class FakeGeminiService:
    """Deterministic mock for GeminiService."""

    def analyze_and_modernize(
        self,
        source_code: str,
        filename: str | None = None,
        preserve_signatures: bool = True,
    ) -> dict:
        return {
            "explanation": "Computes total price * quantity with a 10% discount when total > 1000.",
            "issues": [
                {
                    "category": "readability",
                    "severity": "medium",
                    "description": "Single-letter identifiers (p, q, t, d) reduce clarity.",
                    "status": "potential issue",
                }
            ],
            "modernized_code": (
                "public class Bill {\n"
                "    public double calculate(double price, int quantity) {\n"
                "        double total = price * quantity;\n"
                "        double discount = 0;\n"
                "        if (total > 1000) {\n"
                "            discount = total * 0.10;\n"
                "        }\n"
                "        return total - discount;\n"
                "    }\n"
                "}"
            ),
            "changes": [
                {
                    "summary": "Renamed variables for clarity.",
                    "reason": "Improves maintainability while preserving strict > 1000 boundary.",
                }
            ],
            "test_cases": [
                {
                    "name": "testBelowThreshold",
                    "description": "Total below 1000 gets no discount.",
                    "java_test_method": (
                        "@Test\n"
                        "void testBelowThreshold() {\n"
                        "    Bill bill = new Bill();\n"
                        "    assertEquals(900.0, bill.calculate(100.0, 9), 0.001);\n"
                        "}"
                    ),
                },
                {
                    "name": "testEqualThreshold",
                    "description": "Total equal to 1000 gets no discount.",
                    "java_test_method": (
                        "@Test\n"
                        "void testEqualThreshold() {\n"
                        "    Bill bill = new Bill();\n"
                        "    assertEquals(1000.0, bill.calculate(100.0, 10), 0.001);\n"
                        "}"
                    ),
                },
                {
                    "name": "testAboveThreshold",
                    "description": "Total above 1000 gets 10% discount.",
                    "java_test_method": (
                        "@Test\n"
                        "void testAboveThreshold() {\n"
                        "    Bill bill = new Bill();\n"
                        "    assertEquals(1080.0, bill.calculate(120.0, 10), 0.001);\n"
                        "}"
                    ),
                },
            ],
            "assumptions_and_risks": [
                "Negative inputs are not guarded in the original implementation."
            ],
            "elapsed_ms": 12.5,
            "model": "mock-gemini",
        }


@pytest.fixture()
def client(tmp_path: Path):
    fake_gemini = FakeGeminiService()
    app = create_app(
        {
            "TESTING": True,
            "MAX_CODE_CHARS": 2000,
            "JAVA_TIMEOUT_SECONDS": 10,
            "USE_DOCKER_RUNNER": False,
            "REPORTS_DIR": str(tmp_path),
            "ANALYZER_FACTORY": lambda: CodeAnalyzer(gemini_service=fake_gemini),
            "MODERNIZER_FACTORY": lambda: CodeModernizer(gemini_service=fake_gemini),
        }
    )
    return app.test_client()


def _bill_code() -> str:
    return (PROJECT_ROOT / "demo_samples" / "billing" / "Bill.java").read_text(encoding="utf-8")


def test_index_contains_safety_banner_and_no_api_key(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "AI suggestions require human review." in html
    assert "Do not submit confidential or client code" in html
    assert "GEMINI_API_KEY" not in html


def test_samples_endpoint_lists_five_samples(client):
    res = client.get("/samples")
    assert res.status_code == 200
    data = res.get_json()
    assert data["ok"] is True
    ids = {s["id"] for s in data["samples"]}
    assert ids == {"billing", "order_total", "csv_parser", "shipping", "date_eligibility"}


def test_analyze_rejects_empty_and_oversized_input(client):
    res_empty = client.post("/analyze", json={"code": "   "})
    assert res_empty.status_code == 400
    assert res_empty.get_json()["ok"] is False

    res_big = client.post("/analyze", json={"code": "x" * 2001})
    assert res_big.status_code == 400
    assert "MAX_CODE_CHARS" in res_big.get_json()["error"]


def test_analyze_rejects_non_java_file_upload(client):
    res = client.post(
        "/analyze",
        data={"file": (io.BytesIO(b"print('hi')"), "script.py")},
        content_type="multipart/form-data",
    )
    assert res.status_code == 400
    assert ".java" in res.get_json()["error"]


def test_analyze_accepts_valid_java_file_upload(client):
    res = client.post(
        "/analyze",
        data={"file": (io.BytesIO(_bill_code().encode("utf-8")), "Bill.java")},
        content_type="multipart/form-data",
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["ok"] is True
    assert data["is_trusted_sample"] is True
    assert data["issues"][0]["status"] == "potential issue"


def test_modernize_endpoint_returns_modernized_code(client):
    res = client.post("/modernize", json={"code": _bill_code(), "filename": "Bill.java"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["ok"] is True
    assert "double price" in data["modernized_code"]
    assert len(data["changes"]) == 1


def test_modernize_and_verify_full_pipeline_and_report_download(client):
    res = client.post(
        "/modernize-and-verify",
        json={"code": _bill_code(), "filename": "Bill.java"},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["ok"] is True
    assert data["generated_tests"]["compiles"] is True

    comparison = data["comparison"]
    assert comparison["summary"]["total_tests"] == 3
    assert comparison["summary"]["original_passed"] == 3
    assert comparison["summary"]["modernized_passed"] == 3
    assert comparison["summary"]["behavior_differences_count"] == 0

    md_file = comparison["report_files"]["markdown_filename"]
    dl = client.get(f"/reports/{md_file}")
    assert dl.status_code == 200
    assert "LegacyLift AI Verification Report" in dl.get_data(as_text=True)

    listing = client.get("/reports")
    assert listing.status_code == 200
    reports = listing.get_json()["reports"]
    assert len(reports) >= 1
    assert reports[0]["markdown_filename"] == md_file


def test_compare_rejects_untrusted_code_when_docker_disabled(client):
    res = client.post(
        "/compare",
        json={
            "original_code": "public class Arbitrary { public int f() { return 1; } }",
            "modernized_code": "public class Arbitrary { public int f() { return 1; } }",
            "test_code": "import org.junit.jupiter.api.Test; public class ArbitraryTest { @Test void t() {} }",
        },
    )
    assert res.status_code == 403
    assert "Docker" in res.get_json()["error"]
