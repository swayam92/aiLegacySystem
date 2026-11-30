"""Sandboxed Java compiler and JUnit 5 test runner (Docker preferred, local javac fallback)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from backend.routes.validation import is_trusted_sample_code


_PUBLIC_CLASS_RE = re.compile(r"\b(?:public\s+)?class\s+([A-Za-z_][A-Za-z0-9_]*)\b")
_PACKAGE_RE = re.compile(r"^\s*package\s+([A-Za-z_][A-Za-z0-9_.]*)\s*;", re.MULTILINE)
DEFAULT_DOCKER_IMAGE = "legacylift-java-runner:latest"


class UnsafeExecutionError(Exception):
    """Raised when arbitrary untrusted code execution is attempted without Docker isolation."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def extract_class_name(java_code: str, default_name: str) -> str:
    match = _PUBLIC_CLASS_RE.search(java_code or "")
    return match.group(1) if match else default_name


def extract_package_name(java_code: str) -> str:
    match = _PACKAGE_RE.search(java_code or "")
    return match.group(1) if match else ""


def qualify_class_name(package_name: str, class_name: str) -> str:
    return f"{package_name}.{class_name}" if package_name else class_name


def class_file_path(classes_dir: Path, package_name: str, class_name: str) -> Path:
    if package_name:
        return classes_dir.joinpath(*package_name.split("."), f"{class_name}.class")
    return classes_dir / f"{class_name}.class"


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def find_junit_classpath() -> list[str]:
    """Locate JUnit 5 console standalone jar or Maven JUnit jars on the host."""
    env_jar = os.environ.get("JUNIT_CONSOLE_JAR", "").strip()
    if env_jar and Path(env_jar).is_file():
        return [env_jar]

    runner_dir = _project_root() / "runner"
    if runner_dir.exists():
        standalone = sorted(runner_dir.glob("junit-platform-console-standalone*.jar"))
        if standalone:
            return [str(standalone[-1])]

    # Fallback: check local Maven repository for JUnit 5 jars
    m2_repo = Path.home() / ".m2" / "repository"
    patterns = [
        "org/junit/platform/junit-platform-console-standalone/*/*.jar",
        "org/junit/platform/junit-platform-launcher/*/*.jar",
        "org/junit/platform/junit-platform-engine/*/*.jar",
        "org/junit/platform/junit-platform-commons/*/*.jar",
        "org/junit/jupiter/junit-jupiter-api/*/*.jar",
        "org/junit/jupiter/junit-jupiter-engine/*/*.jar",
        "org/opentest4j/opentest4j/*/*.jar",
        "org/apiguardian/apiguardian-api/*/*.jar",
    ]
    jars: list[str] = []
    for pattern in patterns:
        matches = sorted(m2_repo.glob(pattern))
        # Exclude sources/javadoc jars
        real = [m for m in matches if not m.name.endswith(("-sources.jar", "-javadoc.jar"))]
        if real:
            jars.append(str(real[-1]))
    return jars


def parse_junit_xml_reports(reports_dir: Path) -> list[dict[str, Any]]:
    """Parse JUnit Platform XML test reports into per-test pass/fail entries."""
    results: list[dict[str, Any]] = []
    if not reports_dir.exists():
        return results

    for xml_file in sorted(reports_dir.glob("TEST-*.xml")):
        try:
            tree = ET.parse(xml_file)
        except ET.ParseError:
            continue
        root = tree.getroot()
        for testcase in root.findall("testcase"):
            name = testcase.attrib.get("name", "unknown").rstrip("()")
            classname = testcase.attrib.get("classname", "")
            duration = float(testcase.attrib.get("time", "0") or 0)
            failure = testcase.find("failure")
            error = testcase.find("error")
            skipped = testcase.find("skipped")

            if failure is not None:
                status = "failed"
                passed = False
                message = failure.attrib.get("message") or (failure.text or "").strip()
            elif error is not None:
                status = "error"
                passed = False
                message = error.attrib.get("message") or (error.text or "").strip()
            elif skipped is not None:
                status = "skipped"
                passed = False
                message = skipped.attrib.get("message") or "Test skipped"
            else:
                status = "passed"
                passed = True
                message = ""

            results.append(
                {
                    "name": name,
                    "classname": classname,
                    "passed": passed,
                    "status": status,
                    "time_sec": duration,
                    "message": message,
                }
            )
    return results


class JavaRunner:
    """Compiles and executes Java + JUnit 5 tests in Docker (preferred) or local javac fallback."""

    def __init__(
        self,
        timeout_seconds: int | None = None,
        use_docker: bool | None = None,
        docker_image: str | None = None,
    ):
        self.timeout_seconds = timeout_seconds or int(
            os.environ.get("JAVA_TIMEOUT_SECONDS", "10")
        )
        if use_docker is None:
            env_docker = os.environ.get("USE_DOCKER_RUNNER", "false").strip().lower()
            self.use_docker = env_docker in ("1", "true", "yes", "on")
        else:
            self.use_docker = use_docker
        self.docker_image = docker_image or os.environ.get(
            "DOCKER_RUNNER_IMAGE", DEFAULT_DOCKER_IMAGE
        )

    def _docker_available(self) -> bool:
        if not self.use_docker or not shutil.which("docker"):
            return False
        try:
            probe = subprocess.run(
                ["docker", "image", "inspect", self.docker_image],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return probe.returncode == 0
        except Exception:
            return False

    def _enforce_execution_policy(
        self,
        source_code: str,
        docker_ready: bool,
        trusted_override: bool = False,
    ) -> str | None:
        """Ensure untrusted code never executes outside the Docker sandbox."""
        if docker_ready:
            return None

        warning = (
            "Docker runner is unavailable or disabled; running with local javac/java fallback. "
            "Production deployments must use Docker container isolation."
        )
        if not (trusted_override or is_trusted_sample_code(source_code)):
            raise UnsafeExecutionError(
                "Arbitrary uploaded Java code cannot be executed locally without Docker isolation. "
                "You can still analyze and modernize uploaded code, or select a trusted demo sample "
                "to run verification locally."
            )
        return warning

    def _build_docker_cmd(self, work_dir: Path, shell_cmd: str) -> list[str]:
        return [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "--cpus=1.0",
            "--memory=512m",
            "--memory-swap=512m",
            "--pids-limit=64",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "-v",
            f"{work_dir.resolve()}:/work",
            self.docker_image,
            shell_cmd,
        ]

    def compile_only(
        self,
        source_code: str,
        test_code: str,
        require_trusted: bool = False,
    ) -> dict[str, Any]:
        """Compile Java source and JUnit test code in a temporary directory, then clean up."""
        docker_ready = self._docker_available()
        warning = None
        if require_trusted and not docker_ready:
            warning = self._enforce_execution_policy(source_code, docker_ready=False)
        elif not docker_ready:
            warning = (
                "Docker runner is unavailable or disabled; compile check ran with local javac fallback."
            )

        src_name = extract_class_name(source_code, "Target")
        test_name = extract_class_name(test_code, f"{src_name}Test")

        with tempfile.TemporaryDirectory(prefix="legacylift_compile_") as tmp_dir:
            work_dir = Path(tmp_dir)
            out_dir = work_dir / "classes"
            out_dir.mkdir(parents=True, exist_ok=True)
            src_file = work_dir / f"{src_name}.java"
            test_file = work_dir / f"{test_name}.java"
            src_file.write_text(source_code, encoding="utf-8")
            test_file.write_text(test_code, encoding="utf-8")

            if docker_ready:
                cmd = self._build_docker_cmd(
                    work_dir,
                    f"javac -J-Xmx256m -cp /opt/junit/junit-platform-console-standalone.jar -d /work/classes /work/{src_name}.java /work/{test_name}.java",
                )
                runner_mode = "docker"
            else:
                jars = find_junit_classpath()
                if not jars:
                    return {
                        "compiled": False,
                        "compile_error": "JUnit 5 console launcher jar not found on host.",
                        "runner_mode": "local_fallback",
                        "warning": warning,
                    }
                cp = os.pathsep.join(jars)
                cmd = [
                    "javac",
                    "-J-Xmx256m",
                    "-cp",
                    cp,
                    "-d",
                    str(out_dir),
                    str(src_file),
                    str(test_file),
                ]
                runner_mode = "local_fallback"

            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds,
                )
            except subprocess.TimeoutExpired:
                return {
                    "compiled": False,
                    "compile_error": f"Compilation timed out after {self.timeout_seconds}s.",
                    "runner_mode": runner_mode,
                    "warning": warning,
                }
            except FileNotFoundError as exc:
                return {
                    "compiled": False,
                    "compile_error": f"Java compiler not found: {exc}",
                    "runner_mode": runner_mode,
                    "warning": warning,
                }

            return {
                "compiled": proc.returncode == 0,
                "compile_error": proc.stderr.strip() if proc.returncode != 0 else "",
                "runner_mode": runner_mode,
                "warning": warning,
            }

    def run_tests(
        self,
        source_code: str,
        test_code: str,
        trusted_override: bool = False,
    ) -> dict[str, Any]:
        """Compile and execute JUnit 5 tests in a temporary directory and return structured results."""
        docker_ready = self._docker_available()
        warning = self._enforce_execution_policy(
            source_code=source_code,
            docker_ready=docker_ready,
            trusted_override=trusted_override,
        )

        src_name = extract_class_name(source_code, "Target")
        test_name = extract_class_name(test_code, f"{src_name}Test")
        src_pkg = extract_package_name(source_code)
        test_pkg = extract_package_name(test_code) or src_pkg
        qualified_test_name = qualify_class_name(test_pkg, test_name)
        started = time.perf_counter()

        with tempfile.TemporaryDirectory(prefix="legacylift_run_") as tmp_dir:
            work_dir = Path(tmp_dir)
            classes_dir = work_dir / "classes"
            reports_dir = work_dir / "junit_reports"
            classes_dir.mkdir(parents=True, exist_ok=True)
            reports_dir.mkdir(parents=True, exist_ok=True)

            src_file = work_dir / f"{src_name}.java"
            test_file = work_dir / f"{test_name}.java"
            src_file.write_text(source_code, encoding="utf-8")
            test_file.write_text(test_code, encoding="utf-8")

            if docker_ready:
                runner_mode = "docker"
                shell_cmd = (
                    f"javac -J-Xmx256m -cp /opt/junit/junit-platform-console-standalone.jar "
                    f"-d /work/classes /work/{src_name}.java /work/{test_name}.java && "
                    f"java -Xmx256m -jar /opt/junit/junit-platform-console-standalone.jar execute "
                    f"--class-path /work/classes --select-class {qualified_test_name} "
                    f"--reports-dir /work/junit_reports --details=tree --disable-ansi-colors"
                )
                cmd = self._build_docker_cmd(work_dir, shell_cmd)
                try:
                    proc = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        timeout=self.timeout_seconds,
                    )
                except subprocess.TimeoutExpired:
                    return self._timeout_result(runner_mode, warning, started)

                tests = parse_junit_xml_reports(reports_dir)
                compiled = class_file_path(classes_dir, src_pkg, src_name).exists() and class_file_path(
                    classes_dir, test_pkg, test_name
                ).exists()
                return self._build_run_result(
                    compiled=compiled,
                    compile_error="" if compiled else proc.stderr.strip(),
                    proc=proc,
                    tests=tests,
                    runner_mode=runner_mode,
                    warning=warning,
                    started=started,
                )

            # Local javac + JUnit Console fallback
            runner_mode = "local_fallback"
            jars = find_junit_classpath()
            if not jars:
                return {
                    "ok": False,
                    "compiled": False,
                    "compile_error": "JUnit 5 console launcher jar not found on host.",
                    "stdout": "",
                    "stderr": "",
                    "exit_code": -1,
                    "timed_out": False,
                    "tests": [],
                    "passed_count": 0,
                    "failed_count": 0,
                    "runner_mode": runner_mode,
                    "warning": warning,
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
                }

            cp = os.pathsep.join(jars)
            compile_cmd = [
                "javac",
                "-J-Xmx256m",
                "-cp",
                cp,
                "-d",
                str(classes_dir),
                str(src_file),
                str(test_file),
            ]
            try:
                compile_proc = subprocess.run(
                    compile_cmd,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds,
                )
            except subprocess.TimeoutExpired:
                return self._timeout_result(runner_mode, warning, started, stage="Compilation")

            if compile_proc.returncode != 0:
                return {
                    "ok": False,
                    "compiled": False,
                    "compile_error": compile_proc.stderr.strip() or compile_proc.stdout.strip(),
                    "stdout": compile_proc.stdout,
                    "stderr": compile_proc.stderr,
                    "exit_code": compile_proc.returncode,
                    "timed_out": False,
                    "tests": [],
                    "passed_count": 0,
                    "failed_count": 0,
                    "runner_mode": runner_mode,
                    "warning": warning,
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
                }

            if len(jars) == 1 and "console-standalone" in Path(jars[0]).name:
                run_cmd = [
                    "java",
                    "-Xmx256m",
                    "-jar",
                    jars[0],
                    "execute",
                    "--class-path",
                    str(classes_dir),
                    "--select-class",
                    qualified_test_name,
                    "--reports-dir",
                    str(reports_dir),
                    "--details=tree",
                    "--disable-ansi-colors",
                ]
            else:
                full_cp = os.pathsep.join([str(classes_dir), *jars])
                run_cmd = [
                    "java",
                    "-Xmx256m",
                    "-cp",
                    full_cp,
                    "org.junit.platform.console.ConsoleLauncher",
                    "execute",
                    "--select-class",
                    qualified_test_name,
                    "--reports-dir",
                    str(reports_dir),
                    "--details=tree",
                    "--disable-ansi-colors",
                ]

            try:
                run_proc = subprocess.run(
                    run_cmd,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds,
                )
            except subprocess.TimeoutExpired:
                return self._timeout_result(runner_mode, warning, started, stage="Test execution")

            tests = parse_junit_xml_reports(reports_dir)
            return self._build_run_result(
                compiled=True,
                compile_error="",
                proc=run_proc,
                tests=tests,
                runner_mode=runner_mode,
                warning=warning,
                started=started,
            )

    def _timeout_result(
        self,
        runner_mode: str,
        warning: str | None,
        started: float,
        stage: str = "Execution",
    ) -> dict[str, Any]:
        return {
            "ok": False,
            "compiled": False,
            "compile_error": "",
            "stdout": "",
            "stderr": f"{stage} timed out after {self.timeout_seconds} seconds.",
            "exit_code": -1,
            "timed_out": True,
            "tests": [],
            "passed_count": 0,
            "failed_count": 0,
            "runner_mode": runner_mode,
            "warning": warning,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
        }

    def _build_run_result(
        self,
        compiled: bool,
        compile_error: str,
        proc: subprocess.CompletedProcess[str],
        tests: list[dict[str, Any]],
        runner_mode: str,
        warning: str | None,
        started: float,
    ) -> dict[str, Any]:
        passed_count = sum(1 for t in tests if t["passed"])
        failed_count = sum(1 for t in tests if not t["passed"])
        return {
            "ok": compiled and proc.returncode == 0,
            "compiled": compiled,
            "compile_error": compile_error,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "exit_code": proc.returncode,
            "timed_out": False,
            "tests": tests,
            "passed_count": passed_count,
            "failed_count": failed_count,
            "runner_mode": runner_mode,
            "warning": warning,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
        }
