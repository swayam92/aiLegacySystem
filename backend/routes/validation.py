"""Shared input validation and demo sample helpers for API routes."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from flask import Request, current_app, has_app_context


class InputValidationError(Exception):
    """Raised when user input fails validation."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def get_demo_samples_dir() -> Path:
    """Return the path to the demo_samples directory."""
    if has_app_context():
        configured = current_app.config.get("DEMO_SAMPLES_DIR")
        if configured:
            return Path(configured)
    return Path(__file__).resolve().parents[2] / "demo_samples"


def normalize_source(code: str) -> str:
    """Normalize line endings for consistent hashing."""
    return code.replace("\r\n", "\n").strip()


def compute_code_hash(code: str) -> str:
    """Compute SHA-256 hex digest of normalized Java source."""
    return hashlib.sha256(normalize_source(code).encode("utf-8")).hexdigest()


def list_trusted_samples() -> list[dict[str, Any]]:
    """Discover all trusted demo samples under demo_samples/."""
    samples_dir = get_demo_samples_dir()
    if not samples_dir.exists():
        return []

    samples: list[dict[str, Any]] = []
    for folder in sorted(samples_dir.iterdir()):
        if not folder.is_dir():
            continue
        java_files = sorted(folder.glob("*.java"))
        source_file = next((f for f in java_files if not f.name.endswith("Test.java")), None)
        test_file = next((f for f in java_files if f.name.endswith("Test.java")), None)
        if not source_file:
            continue

        source_text = source_file.read_text(encoding="utf-8")
        test_text = test_file.read_text(encoding="utf-8") if test_file else ""
        samples.append(
            {
                "id": folder.name,
                "name": f"{folder.name.replace('_', ' ').title()} ({source_file.name})",
                "filename": source_file.name,
                "source_code": source_text,
                "test_filename": test_file.name if test_file else None,
                "test_code": test_text,
                "sha256": compute_code_hash(source_text),
            }
        )
    return samples


def is_trusted_sample_code(source_code: str) -> bool:
    """Check whether source_code matches one of the trusted demo sample files."""
    if not source_code or not source_code.strip():
        return False
    target_hash = compute_code_hash(source_code)
    return any(sample["sha256"] == target_hash for sample in list_trusted_samples())


def extract_java_input(req: Request) -> tuple[str, str | None]:
    """Validate and extract Java source code from JSON body or multipart file upload."""
    max_chars = int(current_app.config.get("MAX_CODE_CHARS", 20000))
    filename: str | None = None
    code: str | None = None

    if req.files and "file" in req.files:
        uploaded = req.files["file"]
        filename = (uploaded.filename or "").strip()
        if not filename:
            raise InputValidationError("Uploaded file must have a filename.")
        if not filename.lower().endswith(".java"):
            raise InputValidationError(
                f"Unsupported file type '{filename}'. Only .java files are supported."
            )
        raw_bytes = uploaded.read()
        try:
            code = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise InputValidationError("Uploaded .java file must be valid UTF-8 text.") from exc
    else:
        payload = req.get_json(silent=True)
        if not isinstance(payload, dict):
            raise InputValidationError(
                "Request must be JSON with a 'code' field or multipart/form-data with a .java 'file'."
            )
        raw_code = payload.get("code")
        if raw_code is not None and not isinstance(raw_code, str):
            raise InputValidationError("'code' must be a string.")
        code = raw_code
        raw_filename = payload.get("filename")
        if raw_filename is not None:
            filename = str(raw_filename).strip() or None
            if filename and "." in filename and not filename.lower().endswith(".java"):
                raise InputValidationError(
                    f"Unsupported filename '{filename}'. Only .java files are supported."
                )

    if not code or not code.strip():
        raise InputValidationError("Java source code input cannot be empty.")

    if len(code) > max_chars:
        raise InputValidationError(
            f"Input size ({len(code)} chars) exceeds MAX_CODE_CHARS limit of {max_chars} characters."
        )

    return code, filename
