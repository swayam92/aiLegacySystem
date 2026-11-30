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

### 1. Required for All Setups
- **Python 3.11+** (`python` and `pip` on `PATH`)
- **Java JDK 17+** (`javac` and `java` on `PATH` — used for compile checks and local fallback mode)
- **Gemini API Key** (set in `.env` as `GEMINI_API_KEY`)

### 2. Required for Arbitrary / Custom Code Execution (Docker Sandbox)
Without Docker, LegacyLift AI can still analyze, modernize, and compile-check tests for any Java code, but **test execution is restricted to the 5 built-in `demo_samples/`**. To compile and execute arbitrary pasted or uploaded Java code safely inside an isolated container:

- **Windows:**
  1. Enable **Hardware Virtualization** (Intel VT-x / AMD-V) in your BIOS/UEFI settings.
  2. Open **PowerShell as Administrator** and install **WSL 2** (`Virtual Machine Platform`):
     ```powershell
     wsl --install --no-distribution
     ```
     Restart Windows if prompted.
  3. Install **Docker Desktop for Windows** (with WSL 2 backend), open Docker Desktop, and wait until the Docker daemon is running.
  4. Verify in a terminal:
     ```powershell
     docker --version
     docker info
     ```
- **macOS:** Install and launch **Docker Desktop for Mac**.
- **Linux:** Install **Docker Engine** (`docker.io` / official Docker repo) and ensure the `docker` daemon is running.

### 3. Only Needed If Running Without Docker (Local Fallback Mode)
- **JUnit 5 Console Launcher:** Place `junit-platform-console-standalone-1.11.4.jar` in `runner/` (or set `JUNIT_CONSOLE_JAR`, or ensure Maven's `~/.m2/repository` has JUnit 5 jars). You can download it with:
  ```bash
  curl -fsSL "https://repo1.maven.org/maven2/org/junit/platform/junit-platform-console-standalone/1.11.4/junit-platform-console-standalone-1.11.4.jar" -o runner/junit-platform-console-standalone-1.11.4.jar
  ```

## Setup

1. Clone and enter the repository:
   ```bash
   git clone https://github.com/swayam92/aiLegacySystem.git
   cd aiLegacySystem
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and configure it:
   - **macOS / Linux:** `cp .env.example .env`
   - **Windows PowerShell:** `copy .env.example .env`

   Edit `.env`:
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   GEMINI_MODEL=gemini-3.5-flash-lite
   MAX_CODE_CHARS=20000
   JAVA_TIMEOUT_SECONDS=10
   USE_DOCKER_RUNNER=true
   ```
   *(Set `USE_DOCKER_RUNNER=false` if you are running without Docker for demo samples only.)*
4. Build the isolated Docker Java runner image (skip only if `USE_DOCKER_RUNNER=false`):
   ```bash
   docker build -t legacylift-java-runner:latest -f runner/Dockerfile runner/
   ```
5. Start the Flask server:
   ```bash
   python backend/app.py
   ```
6. Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

## Demo Flow

1. **Load the Billing sample:** Select `Billing (Bill.java)` from the Demo Sample dropdown.
2. **Analyze:** Click **Analyze Only** (or **Analyze & Modernize**) to view the plain-language explanation and **Potential Issues** (highlighting the unclear names `p, q, t, d` and the strict `t > 1000` discount boundary).
3. **Modernize:** Review the side-by-side **Original vs. Modernized Code** and the **Summary of Proposed Changes & Reasons**.
4. **Generate & Run Tests:** Click **Modernize & Verify** (or **Generate JUnit 5 Tests** then **Run & Compare Tests**) to execute the same JUnit 5 tests against both versions and confirm matching results.
5. **Inject Boundary Bug (`>` to `>=`):** Click **Demo: Inject Boundary Bug (> to >=)** and then **Run & Compare Tests**. Confirm the comparator flags the `1000` boundary test as a **Behavior Difference Flagged** (`1000.0` expected on original vs. `900.0` on the buggy version).

## Running Automated Tests

From the repository root:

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
