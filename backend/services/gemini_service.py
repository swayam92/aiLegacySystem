"""Gemini API integration service for LegacyLift AI."""

from __future__ import annotations

import os
import threading
import time
from typing import Any

from google import genai
try:
    import httpx2 as _httpx
except ImportError:  # pragma: no cover
    _httpx = None

from backend.schemas.responses import LegacyLiftAIResponse, validate_ai_output


DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"
FALLBACK_GEMINI_MODEL = "gemini-3.5-flash-lite"

SYSTEM_INSTRUCTION = """You are an expert Java software modernization assistant for LegacyLift AI.

Analyze the provided legacy Java source code and return ONLY valid JSON matching the requested schema, with keys:
1. explanation: Plain-language explanation of the code's purpose, inputs, outputs, and key logic.
2. issues: List of potential readability, maintainability, and correctness concerns. Every finding must be framed as a potential issue (status: "potential issue"), never as a confirmed defect without verification.
3. modernized_code: A cleaner, more readable, maintainable Java version of the code. Preserve the original public class name and public method signatures unless explicitly instructed otherwise. Do not add package declarations if the original code has none.
4. changes: List of objects with "summary" and "reason" explaining each major modification.
5. test_cases: List of JUnit 5 candidate test cases covering normal paths and important boundary/edge cases (for example: below, equal to, and above any numeric thresholds, plus zero or empty inputs where defined). Each item must include:
   - name: valid Java method identifier starting with "test"
   - description: plain-language description of what the test verifies
   - java_test_method: a complete JUnit 5 @Test method (for example: "@Test\\nvoid testExample() {\\n    Bill bill = new Bill();\\n    assertEquals(900.0, bill.calculate(100.0, 9), 0.001);\\n}") calling only standard JUnit 5 Assertions (assertEquals, assertTrue, assertFalse, assertArrayEquals, assertThrows) and public methods of the class under test.
6. assumptions_and_risks: List of assumptions, ambiguities, or verification risks.

Strict rules:
- Preserve original behavior unless explicitly asked to change behavior.
- Do not invent missing requirements.
- If behavior is ambiguous (for example, negative numbers or null handling when unspecified), flag the ambiguity in issues and assumptions_and_risks rather than silently changing behavior.
- Do not claim that the modernized code is guaranteed correct or behavior-equivalent from static inspection alone.
- Return ONLY raw JSON with no markdown fences and no extra commentary.
"""


class GeminiServiceError(Exception):
    """Explicit error raised when calling or validating the Gemini API fails."""

    def __init__(self, message: str, details: list[str] | None = None, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.details = details or []
        self.status_code = status_code

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "error": self.message,
            "details": self.details,
        }


def _inline_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Resolve Pydantic $defs/$ref references so the JSON schema is self-contained."""
    defs = schema.get("$defs", {})

    def _resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                ref_name = node["$ref"].split("/")[-1]
                target = defs.get(ref_name, {})
                merged = {k: v for k, v in node.items() if k != "$ref"}
                resolved_target = _resolve(target)
                if isinstance(resolved_target, dict):
                    return {**resolved_target, **merged}
                return resolved_target
            return {k: _resolve(v) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [_resolve(item) for item in node]
        return node

    return _resolve(schema)


class GeminiService:
    """Wrapper around the official google-genai Interactions API."""

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self._explicit_api_key = api_key
        self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        self._client_lock = threading.Lock()
        self._cached_client: genai.Client | None = None
        self._cached_api_key: str | None = None

    def _get_client(self, api_key: str) -> genai.Client:
        with self._client_lock:
            if self._cached_client is not None and self._cached_api_key == api_key:
                return self._cached_client
            http_options: dict[str, Any] = {"timeout": 20000}
            if _httpx is not None:
                http_options["httpx_client"] = _httpx.Client(
                    transport=_httpx.HTTPTransport(local_address="0.0.0.0"),
                    timeout=20.0,
                )
            self._cached_client = genai.Client(api_key=api_key, http_options=http_options)
            self._cached_api_key = api_key
            return self._cached_client

    def _get_api_key(self) -> str:
        key = self._explicit_api_key or os.environ.get("GEMINI_API_KEY", "").strip()
        if not key:
            raise GeminiServiceError(
                "GEMINI_API_KEY is not configured.",
                details=[
                    "Set GEMINI_API_KEY in your environment or .env file before running AI analysis."
                ],
                status_code=503,
            )
        return key

    def analyze_and_modernize(
        self,
        source_code: str,
        filename: str | None = None,
        preserve_signatures: bool = True,
    ) -> dict[str, Any]:
        """Send Java source code to Gemini and return validated structured output plus timing."""
        api_key = self._get_api_key()
        client = self._get_client(api_key)

        signature_note = (
            "Preserve all public class names and public method signatures exactly."
            if preserve_signatures
            else "Keep public interfaces compatible where possible."
        )
        file_label = f"Filename: {filename}\n" if filename else ""
        user_prompt = (
            f"{file_label}"
            f"{signature_note}\n\n"
            f"Legacy Java source code:\n```java\n{source_code}\n```"
        )

        schema = _inline_json_schema(LegacyLiftAIResponse.model_json_schema())

        started = time.perf_counter()
        models_to_try: list[str] = []
        for candidate in (self.model, FALLBACK_GEMINI_MODEL, DEFAULT_GEMINI_MODEL):
            if candidate and candidate not in models_to_try:
                models_to_try.append(candidate)

        interaction = None
        used_model = self.model
        last_exc: Exception | None = None

        for candidate_model in models_to_try:
            try:
                interaction = client.interactions.create(
                    model=candidate_model,
                    system_instruction=SYSTEM_INSTRUCTION,
                    input=user_prompt,
                    generation_config={"thinking_level": "low"},
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": schema,
                    },
                    store=False,
                )
                used_model = candidate_model
                break
            except Exception as exc:
                last_exc = exc

        if interaction is None:
            raise GeminiServiceError(
                f"Gemini API request failed: {last_exc}",
                details=[type(last_exc).__name__] if last_exc else [],
                status_code=502,
            ) from last_exc

        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        raw_output = getattr(interaction, "output_text", None) or ""
        validated, err = validate_ai_output(raw_output)
        if err is not None:
            raise GeminiServiceError(
                err.error,
                details=err.details,
                status_code=502,
            )

        data = validated.model_dump()
        data["elapsed_ms"] = elapsed_ms
        data["model"] = used_model
        return data
