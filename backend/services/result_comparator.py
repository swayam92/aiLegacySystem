"""Compares JUnit test execution results between original and modernized Java code and writes reports."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.routes.validation import compute_code_hash, is_trusted_sample_code
from backend.services.java_runner import JavaRunner, UnsafeExecutionError


LIMITATION_NOTICE = (
    "Passing a finite test suite does not prove program equivalence or that either version is bug-free. "
    "This report reflects only the executed test cases."
)


class ResultComparator:
    """Executes identical tests against original and modernized code and flags behavior differences."""

    def __init__(self, java_runner: JavaRunner | None = None, reports_dir: Path | None = None):
        self.java_runner = java_runner or JavaRunner()
        self.reports_dir = reports_dir or (Path(__file__).resolve().parents[2] / "reports")

    def compare(
        self,
        original_code: str,
        modernized_code: str,
        test_code: str,
        save_report: bool = True,
    ) -> dict[str, Any]:
        """Run test_code on both versions, compare per-test outcomes, and optionally save reports."""
        started = time.perf_counter()
        orig_trusted = is_trusted_sample_code(original_code)

        # Original runs under strict trust/Docker policy; modernized variant shares trust only if
        # original is a trusted sample (to allow the demo '>' -> '>=' comparison) or Docker is active.
        with ThreadPoolExecutor(max_workers=2) as pool:
            orig_future = pool.submit(
                self.java_runner.run_tests,
                source_code=original_code,
                test_code=test_code,
                trusted_override=orig_trusted,
            )
            mod_future = pool.submit(
                self.java_runner.run_tests,
                source_code=modernized_code,
                test_code=test_code,
                trusted_override=orig_trusted,
            )
            original_run = orig_future.result()
            modernized_run = mod_future.result()

        orig_by_name = {t["name"]: t for t in original_run.get("tests", [])}
        mod_by_name = {t["name"]: t for t in modernized_run.get("tests", [])}
        all_names = list(dict.fromkeys([*orig_by_name.keys(), *mod_by_name.keys()]))

        comparisons: list[dict[str, Any]] = []
        diff_count = 0

        for name in all_names:
            orig_t = orig_by_name.get(name)
            mod_t = mod_by_name.get(name)
            orig_passed = bool(orig_t and orig_t["passed"])
            mod_passed = bool(mod_t and mod_t["passed"])

            reason = ""
            behavior_diff = False
            if orig_t is None or mod_t is None:
                behavior_diff = True
                reason = "Test did not execute on both versions."
            elif orig_passed != mod_passed:
                behavior_diff = True
                if orig_passed and not mod_passed:
                    reason = f"Passed on original, failed on modernized: {mod_t.get('message', '')}".strip()
                else:
                    reason = f"Failed on original, passed on modernized: {orig_t.get('message', '')}".strip()

            if behavior_diff:
                diff_count += 1

            comparisons.append(
                {
                    "test_name": name,
                    "original_passed": orig_passed,
                    "original_status": orig_t["status"] if orig_t else "not_run",
                    "original_message": orig_t.get("message", "") if orig_t else "",
                    "modernized_passed": mod_passed,
                    "modernized_status": mod_t["status"] if mod_t else "not_run",
                    "modernized_message": mod_t.get("message", "") if mod_t else "",
                    "behavior_difference": behavior_diff,
                    "difference_reason": reason,
                }
            )

        if not original_run.get("compiled") or not modernized_run.get("compiled"):
            if original_run.get("compiled") != modernized_run.get("compiled"):
                diff_count += 1

        warnings: list[str] = []
        for run in (original_run, modernized_run):
            w = run.get("warning")
            if w and w not in warnings:
                warnings.append(w)

        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        orig_hash = compute_code_hash(original_code)
        mod_hash = compute_code_hash(modernized_code)

        result: dict[str, Any] = {
            "ok": True,
            "timestamp": timestamp,
            "original_hash": orig_hash,
            "modernized_hash": mod_hash,
            "runner_mode": original_run.get("runner_mode", "local_fallback"),
            "warning": " ".join(warnings) if warnings else None,
            "warnings": warnings,
            "limitation_notice": LIMITATION_NOTICE,
            "summary": {
                "total_tests": len(all_names),
                "original_compiled": original_run.get("compiled", False),
                "modernized_compiled": modernized_run.get("compiled", False),
                "original_passed": original_run.get("passed_count", 0),
                "original_failed": original_run.get("failed_count", 0),
                "modernized_passed": modernized_run.get("passed_count", 0),
                "modernized_failed": modernized_run.get("failed_count", 0),
                "behavior_differences_count": diff_count,
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
            },
            "comparisons": comparisons,
            "original_run": original_run,
            "modernized_run": modernized_run,
            "test_code": test_code,
        }

        if save_report:
            result["report_files"] = self._save_reports(result)

        return result

    def _save_reports(self, report_data: dict[str, Any]) -> dict[str, str]:
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        short_hash = report_data["original_hash"][:8]
        report_id = f"report_{stamp}_{short_hash}"

        json_filename = f"{report_id}.json"
        md_filename = f"{report_id}.md"
        json_path = self.reports_dir / json_filename
        md_path = self.reports_dir / md_filename

        json_payload = {k: v for k, v in report_data.items() if k != "report_files"}
        json_path.write_text(json.dumps(json_payload, indent=2), encoding="utf-8")

        summary = report_data["summary"]
        lines = [
            f"# LegacyLift AI Verification Report ({report_id})",
            "",
            f"- **Timestamp (UTC):** {report_data['timestamp']}",
            f"- **Original Code SHA-256:** `{report_data['original_hash']}`",
            f"- **Modernized Code SHA-256:** `{report_data['modernized_hash']}`",
            f"- **Runner Mode:** `{report_data['runner_mode']}`",
            "",
            "## Summary Counts",
            f"- Total tests: {summary['total_tests']}",
            f"- Original passed / failed: {summary['original_passed']} / {summary['original_failed']}",
            f"- Modernized passed / failed: {summary['modernized_passed']} / {summary['modernized_failed']}",
            f"- Behavior differences detected: {summary['behavior_differences_count']}",
            "",
            "## Warnings & Limitations",
        ]
        for w in report_data.get("warnings", []):
            lines.append(f"- **Warning:** {w}")
        lines.append(f"- **Limitation:** {report_data['limitation_notice']}")
        lines.extend(
            [
                "",
                "## Per-Test Comparison",
                "| Test | Original | Modernized | Difference | Notes |",
                "| --- | --- | --- | --- | --- |",
            ]
        )
        for row in report_data.get("comparisons", []):
            orig_lbl = "PASS" if row["original_passed"] else "FAIL"
            mod_lbl = "PASS" if row["modernized_passed"] else "FAIL"
            diff_lbl = "FLAGGED" if row["behavior_difference"] else "Match"
            note = row.get("difference_reason", "").replace("|", "\\|")
            lines.append(
                f"| `{row['test_name']}` | {orig_lbl} | {mod_lbl} | {diff_lbl} | {note} |"
            )

        md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {
            "report_id": report_id,
            "json_filename": json_filename,
            "markdown_filename": md_filename,
            "json_path": str(json_path),
            "markdown_path": str(md_path),
        }
