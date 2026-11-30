# Dependencies & Licenses

This file lists the direct dependencies and runtime tools used by the LegacyLift AI prototype. Any license not directly verified from local package metadata is marked **to be confirmed**.

## Python Dependencies

| Package | Version Verified | License | Notes |
| --- | --- | --- | --- |
| `flask` | 3.1.3 | BSD-3-Clause | Web framework (verified via package metadata) |
| `python-dotenv` | 1.2.4 | BSD-3-Clause | `.env` configuration loader (verified via package metadata) |
| `google-genai` | 3.6.1 | Apache-2.0 | Official Google GenAI Python SDK (verified via package metadata) |
| `pydantic` | 2.13.4 | MIT | Response schema validation (verified via package metadata) |
| `pytest` | 9.1.1 | MIT | Automated test suite (verified via package metadata) |

## Java & Container Runtime Dependencies

| Component | License | Notes |
| --- | --- | --- |
| JUnit Platform / JUnit Jupiter (`junit-platform-console-standalone` 1.11.4) | EPL-2.0 (to be confirmed against downloaded jar manifest) | Test compilation & execution |
| Eclipse Temurin / OpenJDK (`eclipse-temurin:21-jdk-jammy` in `runner/Dockerfile`, local Temurin 25.0.1) | GPL-2.0 with Classpath Exception (to be confirmed for all bundled base image packages) | Java compiler (`javac`) and JVM (`java`) |
| Transitive Python / OS packages | Various (to be confirmed) | Review full dependency tree before any enterprise or production use |
