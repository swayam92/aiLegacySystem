"""Tests for Java execution, test generation, and original-vs-modernized comparison."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.services.java_runner import JavaRunner, UnsafeExecutionError
from backend.services.result_comparator import ResultComparator
from backend.services.test_generator import TestGenerator


BILLING_DIR = PROJECT_ROOT / "demo_samples" / "billing"


def _load_billing_files() -> tuple[str, str]:
    bill_code = (BILLING_DIR / "Bill.java").read_text(encoding="utf-8")
    bill_test = (BILLING_DIR / "BillTest.java").read_text(encoding="utf-8")
    return bill_code, bill_test


def test_matching_modernized_bill_passes_all_tests(tmp_path: Path):
    original_code, test_code = _load_billing_files()
    clean_modernized = """public class Bill {
    public double calculate(double price, int quantity) {
        double total = price * quantity;
        double discount = 0;

        if (total > 1000) {
            discount = total * 0.10;
        }

        return total - discount;
    }
}
"""
    comparator = ResultComparator(
        java_runner=JavaRunner(timeout_seconds=10, use_docker=False),
        reports_dir=tmp_path,
    )
    report = comparator.compare(
        original_code=original_code,
        modernized_code=clean_modernized,
        test_code=test_code,
        save_report=True,
    )

    assert report["ok"] is True
    assert report["summary"]["total_tests"] == 4
    assert report["summary"]["original_passed"] == 4
    assert report["summary"]["modernized_passed"] == 4
    assert report["summary"]["behavior_differences_count"] == 0
    assert "does not prove program equivalence" in report["limitation_notice"].lower()
    assert Path(report["report_files"]["json_path"]).is_file()
    assert Path(report["report_files"]["markdown_path"]).is_file()


def test_wrong_boundary_modernization_is_flagged(tmp_path: Path):
    """Changing strict `>` to `>=` must be flagged on the exact-1000 boundary test."""
    original_code, test_code = _load_billing_files()
    buggy_modernized = original_code.replace("t > 1000", "t >= 1000")
    assert buggy_modernized != original_code

    comparator = ResultComparator(
        java_runner=JavaRunner(timeout_seconds=10, use_docker=False),
        reports_dir=tmp_path,
    )
    report = comparator.compare(
        original_code=original_code,
        modernized_code=buggy_modernized,
        test_code=test_code,
        save_report=False,
    )

    assert report["summary"]["original_passed"] == 4
    assert report["summary"]["modernized_passed"] == 3
    assert report["summary"]["behavior_differences_count"] == 1

    flagged = [c for c in report["comparisons"] if c["behavior_difference"]]
    assert len(flagged) == 1
    assert flagged[0]["test_name"] == "testTotalEqualToThresholdGetsNoDiscount"
    assert flagged[0]["original_passed"] is True
    assert flagged[0]["modernized_passed"] is False


def test_test_generator_builds_and_compiles_junit5_class():
    original_code, _ = _load_billing_files()
    generator = TestGenerator(java_runner=JavaRunner(timeout_seconds=10, use_docker=False))
    test_cases = [
        {
            "name": "testBelowThreshold",
            "description": "Below 1000 gets no discount",
            "java_test_method": (
                "@Test\n"
                "void testBelowThreshold() {\n"
                "    Bill b = new Bill();\n"
                "    assertEquals(900.0, b.calculate(100.0, 9), 0.001);\n"
                "}"
            ),
        },
        {
            "name": "testAtThreshold",
            "description": "Equal to 1000 gets no discount",
            "java_test_method": (
                "@Test\n"
                "void testAtThreshold() {\n"
                "    Bill b = new Bill();\n"
                "    assertEquals(1000.0, b.calculate(100.0, 10), 0.001);\n"
                "}"
            ),
        },
    ]

    result = generator.generate_and_validate(
        original_code=original_code,
        test_cases=test_cases,
    )
    assert result["ok"] is True
    assert result["target_class"] == "Bill"
    assert result["test_class_name"] == "BillGeneratedTest"
    assert result["compiles"] is True
    assert result["compile_error"] == ""


def test_test_generator_preserves_java_util_imports_for_collections():
    source_with_map = (
        "import java.util.*;\n"
        "public class Cart {\n"
        "    public int count(List<String> items) { return items == null ? 0 : items.size(); }\n"
        "}\n"
    )
    generator = TestGenerator(java_runner=JavaRunner(timeout_seconds=10, use_docker=False))
    result = generator.generate_and_validate(
        original_code=source_with_map,
        test_cases=[
            {
                "name": "testEmptyList",
                "description": "Empty list returns zero",
                "java_test_method": (
                    "@Test\n"
                    "void testEmptyList() {\n"
                    "    Cart c = new Cart();\n"
                    "    assertEquals(0, c.count(Collections.emptyList()));\n"
                    "}"
                ),
            }
        ],
    )
    assert "import java.util.*;" in result["test_code"]
    assert result["compiles"] is True


def test_untrusted_code_blocked_without_docker():
    runner = JavaRunner(timeout_seconds=10, use_docker=False)
    arbitrary_code = "public class Untrusted { public int ping() { return 42; } }"
    test_code = (
        "import org.junit.jupiter.api.Test;\n"
        "import static org.junit.jupiter.api.Assertions.assertEquals;\n"
        "public class UntrustedTest {\n"
        "    @Test void testPing() { assertEquals(42, new Untrusted().ping()); }\n"
        "}"
    )
    with pytest.raises(UnsafeExecutionError):
        runner.run_tests(source_code=arbitrary_code, test_code=test_code)


def test_package_qualified_java_source_generates_and_runs():
    packaged_code = (
        "package com.acme.billing;\n\n"
        "public class PackagedCalc {\n"
        "    public int doubleIt(int x) { return x * 2; }\n"
        "}\n"
    )
    generator = TestGenerator(java_runner=JavaRunner(timeout_seconds=10, use_docker=False))
    gen = generator.generate_and_validate(
        original_code=packaged_code,
        test_cases=[
            {
                "name": "testDoubleIt",
                "description": "Doubles input value",
                "java_test_method": (
                    "@Test\n"
                    "void testDoubleIt() {\n"
                    "    assertEquals(14, new PackagedCalc().doubleIt(7));\n"
                    "}"
                ),
            }
        ],
    )
    assert gen["test_code"].startswith("package com.acme.billing;")
    assert gen["compiles"] is True

    runner = JavaRunner(timeout_seconds=10, use_docker=False)
    run_res = runner.run_tests(
        source_code=packaged_code,
        test_code=gen["test_code"],
        trusted_override=True,
    )
    assert run_res["compiled"] is True
    assert run_res["passed_count"] == 1
