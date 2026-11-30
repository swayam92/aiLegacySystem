# LegacyLift AI

**LegacyLift AI** is a proposed prototype for an AI-assisted Java legacy code modernization and verification assistant (framed for the TCS Technology Day 2026 Sprint-to-Solution mini-hackathon).

> **Note:** LegacyLift AI is a proposed hackathon prototype concept. It is not an existing TCS product, nor a confirmed TCS internal requirement.

## Core Principle

**Modernization is not only rewriting.** LegacyLift AI explains legacy Java code, lists potential issues (never claiming confirmed defects from static AI output alone), proposes a modernized version with change rationales, generates JUnit 5 tests, runs the exact same tests against both the original and modernized versions, and flags behavior differences for human review.

## Features

- **Single-page dashboard** (HTML, CSS, vanilla JS — no build step) with a persistent human-review and confidentiality banner.
- **Input validation**: supports `.java` file upload, pasted Java code, or built-in trusted demo samples (`billing`, `order_total`, `csv_parser`, `shipping`, `date_eligibility`), enforcing `MAX_CODE_CHARS`.
- **AI explanation & modernization** via the Gemini API (`google-genai` SDK) with strict Pydantic JSON schema validation and markdown fence stripping.
- **Sandboxed Java + JUnit 5 execution**: prefers Docker container isolation (`runner/Dockerfile`: non-root user, `--network=none`, CPU/memory/PID limits, timeout) and falls back to local `javac`/`java` with a visible warning for trusted demo samples only.
- **Behavior comparison & reports**: compares per-test outcomes on original vs. modernized code and saves JSON + Markdown reports under `reports/`.

## Prerequisites

- Python 3.11+
- JDK (`javac` and `java` on `PATH`)
- JUnit 5 Console Launcher (`runner/junit-platform-console-standalone-*.jar` or `~/.m2/repository` jars, or Docker)
- Optional (recommended for production isolation): Docker

## Setup

1. Navigate to the project folder:
   ```bash
   cd legacylift-ai
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and set your Gemini API key:
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and set `GEMINI_API_KEY=...`.
4. (Optional) Download the JUnit 5 console standalone jar into `runner/` if not already present (for local fallback mode):
   - Place `junit-platform-console-standalone-1.11.4.jar` in `runner/` (or set `JUNIT_CONSOLE_JAR`).
5. (Optional, recommended for untrusted code) Build the Docker runner image:
   ```bash
   docker build -t legacylift-java-runner:latest -f runner/Dockerfile runner/
   ```
   Set `USE_DOCKER_RUNNER=true` in `.env`.
6. Start the Flask server:
   ```bash
   python backend/app.py
   ```
7. Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

## Demo Flow

1. **Load the Billing sample:** Select `Billing (Bill.java)` from the Demo Sample dropdown.
2. **Analyze:** Click **Analyze Only** (or **Analyze & Modernize**) to view the plain-language explanation and **Potential Issues** (highlighting the unclear names `p, q, t, d` and the strict `t > 1000` discount boundary).
3. **Modernize:** Review the side-by-side **Original vs. Modernized Code** and the **Summary of Proposed Changes & Reasons**.
4. **Generate & Run Tests:** Click **Modernize & Verify** (or **Generate JUnit 5 Tests** then **Run & Compare Tests**) to execute the same JUnit 5 tests against both versions and confirm matching results.
5. **Inject Boundary Bug (`>` to `>=`):** Click **Demo: Inject Boundary Bug (> to >=)** and then **Run & Compare Tests**. Confirm the comparator flags the `1000` boundary test as a **Behavior Difference Flagged** (`1000.0` expected on original vs. `900.0` on the buggy version).

## Running Automated Tests

From `legacylift-ai/`:

```bash
pytest
```

## Limitations & Risks (from Project Specification)

- AI may misunderstand complex, stateful, or incomplete legacy code.
- Generated modernized code may introduce subtle behavior changes.
- Passing a finite test suite does **not** prove program equivalence or that either version is bug-free; tests may miss relevant edge cases.
- Large source files may exceed `MAX_CODE_CHARS` or model context limits.
- External AI APIs introduce latency, rate limits, and network dependencies.
- Arbitrary code execution is unsafe without container isolation; when Docker is unavailable, local execution is restricted to trusted demo samples and their review variants.
- Enterprise source code may be confidential and subject to client authorization policies; do not submit confidential code without permission.
