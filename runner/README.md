# LegacyLift AI Sandboxed Java Test Runner

## Why Isolation Matters

Compiling and executing untrusted or AI-generated Java source code directly on the host machine is a security risk. **Docker container isolation is the required production path** for running tests on arbitrary user-submitted code.

## Container Security Controls

The image defined in `runner/Dockerfile` runs under the following restrictions when invoked by `backend/services/java_runner.py`:

- **Non-root user:** Runs as UID `10001` (`runner`) with no shell privileges.
- **No network access:** `--network=none` prevents outbound or inbound connections during compilation and test execution.
- **CPU and memory limits:** `--cpus=1.0 --memory=512m --memory-swap=512m --pids-limit=64` restrict resource usage, alongside JVM `-Xmx256m` caps.
- **Timeout enforcement:** Subprocesses are terminated if execution exceeds `JAVA_TIMEOUT_SECONDS` (default `10` seconds).
- **Ephemeral workspace:** Temporary files are created per run and deleted immediately after execution.

## Building the Runner Image

From the `legacylift-ai/` directory:

```bash
docker build -t legacylift-java-runner:latest -f runner/Dockerfile runner/
```

Then enable Docker mode in `.env`:

```env
USE_DOCKER_RUNNER=true
```

## Local Fallback Mode (Prototype / Demo Only)

If `USE_DOCKER_RUNNER=false` or Docker is unavailable on the host:

- `java_runner.py` falls back to local `javac` and `java` with a **visible warning** returned to the UI and saved in run reports.
- **Safety gate:** In local fallback mode, only **trusted built-in demo samples** (verified by SHA-256 against `demo_samples/`) and their modernized/test variants are permitted to execute. Arbitrary uploaded code can still be explained and modernized via Gemini, but execution is blocked until Docker isolation is active.

## JUnit 5 Console Launcher (Local Fallback)

`java_runner.py` locates the JUnit 5 console launcher in this order:
1. `JUNIT_CONSOLE_JAR` environment variable (if set).
2. `runner/junit-platform-console-standalone-*.jar` (or `runner/junit-platform-console-standalone.jar`).
3. Local Maven repository (`~/.m2/repository`) JUnit 5 Jupiter + Platform Launcher jars.
