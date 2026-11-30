# Minimal isolated Java + JUnit 5 test runner for LegacyLift AI
FROM eclipse-temurin:21-jdk-jammy

ARG JUNIT_CONSOLE_VERSION=1.11.4

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && mkdir -p /opt/junit /work \
    && curl -fsSL "https://repo1.maven.org/maven2/org/junit/platform/junit-platform-console-standalone/${JUNIT_CONSOLE_VERSION}/junit-platform-console-standalone-${JUNIT_CONSOLE_VERSION}.jar" \
       -o /opt/junit/junit-platform-console-standalone.jar \
    && apt-get purge -y curl \
    && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /bin/false runner \
    && chown -R runner:runner /work /opt/junit

USER runner
WORKDIR /work

ENTRYPOINT ["/bin/sh", "-c"]
