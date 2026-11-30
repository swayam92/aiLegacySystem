/* LegacyLift AI single-page dashboard logic (vanilla JS, no build step) */

(() => {
  const state = {
    samples: [],
    activeSample: null,
    originalCode: "",
    modernizedCode: "",
    aiModernizedCode: "",
    aiTestCases: [],
    generatedTestCode: "",
    activeTestCode: "",
    filename: null,
    lastAiCode: null,
    lastAiData: null,
    showDiff: false,
  };

  const el = {
    status: document.getElementById("status-indicator"),
    errorBanner: document.getElementById("error-banner"),
    errorMessage: document.getElementById("error-message"),
    errorDetails: document.getElementById("error-details"),
    dismissErrorBtn: document.getElementById("dismiss-error-btn"),
    loadingBanner: document.getElementById("loading-banner"),
    loadingText: document.getElementById("loading-text"),
    sampleSelect: document.getElementById("sample-select"),
    sampleTrustBadge: document.getElementById("sample-trust-badge"),
    fileInput: document.getElementById("java-file-input"),
    sourceInput: document.getElementById("source-code-input"),
    charCounter: document.getElementById("char-counter"),
    btnAnalyze: document.getElementById("btn-analyze"),
    btnModernize: document.getElementById("btn-modernize"),
    btnModernizeVerify: document.getElementById("btn-modernize-verify"),
    btnClear: document.getElementById("btn-clear"),
    aiTimingBadge: document.getElementById("ai-timing-badge"),
    explanationContent: document.getElementById("explanation-content"),
    issuesContent: document.getElementById("issues-content"),
    originalCodeView: document.getElementById("original-code-view"),
    modernizedEditor: document.getElementById("modernized-code-editor"),
    btnToggleDiff: document.getElementById("btn-toggle-diff"),
    lineDiffContainer: document.getElementById("line-diff-container"),
    lineDiffView: document.getElementById("line-diff-view"),
    btnInjectBug: document.getElementById("btn-inject-bug"),
    btnResetModernized: document.getElementById("btn-reset-modernized"),
    btnCopyModernized: document.getElementById("btn-copy-modernized"),
    changesContent: document.getElementById("changes-content"),
    btnGenerateTests: document.getElementById("btn-generate-tests"),
    btnCompareTests: document.getElementById("btn-compare-tests"),
    runnerWarningBox: document.getElementById("runner-warning-box"),
    metricTotal: document.getElementById("metric-total"),
    metricOrigPassed: document.getElementById("metric-orig-passed"),
    metricModPassed: document.getElementById("metric-mod-passed"),
    metricDiffs: document.getElementById("metric-diffs"),
    metricRunner: document.getElementById("metric-runner"),
    useSampleTestCheckbox: document.getElementById("use-sample-test-checkbox"),
    testCompileStatus: document.getElementById("test-compile-status"),
    activeTestCodeView: document.getElementById("active-test-code-view"),
    comparisonResultsContent: document.getElementById("comparison-results-content"),
    reportLinksBox: document.getElementById("report-links-box"),
    reportPathsText: document.getElementById("report-paths-text"),
    downloadMdLink: document.getElementById("download-md-link"),
    downloadJsonLink: document.getElementById("download-json-link"),
    reportHistoryBox: document.getElementById("report-history-box"),
    reportHistorySelect: document.getElementById("report-history-select"),
    historyMdLink: document.getElementById("history-md-link"),
    historyJsonLink: document.getElementById("history-json-link"),
    assumptionsList: document.getElementById("assumptions-list"),
  };

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  function setStatus(label, kind = "ready") {
    el.status.textContent = label;
    el.status.className = `status-pill status-${kind}`;
  }

  function setLoading(isLoading, message = "Processing request...") {
    if (isLoading) {
      el.loadingText.textContent = message;
      el.loadingBanner.classList.remove("hidden");
      setStatus("Working...", "loading");
    } else {
      el.loadingBanner.classList.add("hidden");
    }
    [
      el.btnAnalyze,
      el.btnModernize,
      el.btnModernizeVerify,
      el.btnGenerateTests,
      el.btnCompareTests,
    ].forEach((btn) => {
      if (btn) btn.disabled = isLoading;
    });
    if (!isLoading) {
      refreshActionButtons();
    }
  }

  function showError(message, details = []) {
    el.errorMessage.textContent = message || "An unexpected error occurred.";
    el.errorDetails.innerHTML = "";
    (details || []).forEach((detail) => {
      const li = document.createElement("li");
      li.textContent = detail;
      el.errorDetails.appendChild(li);
    });
    el.errorBanner.classList.remove("hidden");
    setStatus("Error", "error");
  }

  function clearError() {
    el.errorBanner.classList.add("hidden");
    el.errorMessage.textContent = "";
    el.errorDetails.innerHTML = "";
  }

  function updateCharCounter() {
    const maxChars = Number(el.charCounter.dataset.max || 20000);
    const len = el.sourceInput.value.length;
    el.charCounter.textContent = `${len} / ${maxChars} chars`;
    el.charCounter.style.color = len > maxChars ? "#dc2626" : "";
  }

  function updateTrustedBadge() {
    const code = el.sourceInput.value.trim();
    const matched = state.samples.find(
      (s) => s.source_code.replace(/\r\n/g, "\n").trim() === code.replace(/\r\n/g, "\n").trim()
    );
    state.activeSample = matched || null;
    if (matched) {
      el.sampleTrustBadge.textContent = `Trusted Demo Sample: ${matched.filename}`;
      el.sampleTrustBadge.className = "badge badge-success";
      el.useSampleTestCheckbox.disabled = !matched.test_code;
    } else {
      el.sampleTrustBadge.textContent = "Custom / Uploaded Input";
      el.sampleTrustBadge.className = "badge badge-neutral";
      el.useSampleTestCheckbox.checked = false;
      el.useSampleTestCheckbox.disabled = true;
    }
  }

  function refreshActionButtons() {
    const hasMod = Boolean(el.modernizedEditor.value.trim());
    const hasOrig = Boolean(el.sourceInput.value.trim());
    const canGenerate = state.aiTestCases.length > 0 || Boolean(state.activeSample?.test_code);
    const hasTests = Boolean(el.activeTestCodeView.value.trim()) || canGenerate;

    el.btnToggleDiff.disabled = !(hasOrig && hasMod);
    el.btnInjectBug.disabled = !hasMod;
    el.btnResetModernized.disabled = !state.aiModernizedCode;
    el.btnCopyModernized.disabled = !hasMod;
    el.btnGenerateTests.disabled = !canGenerate;
    el.btnCompareTests.disabled = !(hasOrig && hasMod && hasTests);
  }

  function computeLineDiff(origText, modText) {
    const a = (origText || "").replace(/\r\n/g, "\n").split("\n");
    const b = (modText || "").replace(/\r\n/g, "\n").split("\n");
    const m = a.length;
    const n = b.length;
    const dp = Array.from({ length: m + 1 }, () => new Array(n + 1).fill(0));
    for (let i = m - 1; i >= 0; i--) {
      for (let j = n - 1; j >= 0; j--) {
        dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
      }
    }
    const ops = [];
    let i = 0;
    let j = 0;
    while (i < m && j < n) {
      if (a[i] === b[j]) {
        ops.push({ type: "ctx", line: a[i] });
        i++;
        j++;
      } else if (dp[i + 1][j] >= dp[i][j + 1]) {
        ops.push({ type: "del", line: a[i] });
        i++;
      } else {
        ops.push({ type: "add", line: b[j] });
        j++;
      }
    }
    while (i < m) ops.push({ type: "del", line: a[i++] });
    while (j < n) ops.push({ type: "add", line: b[j++] });
    return ops;
  }

  function renderLineDiff() {
    if (!state.showDiff) return;
    const ops = computeLineDiff(el.sourceInput.value, el.modernizedEditor.value);
    el.lineDiffView.innerHTML = ops
      .map((op) => {
        const prefix = op.type === "add" ? "+ " : op.type === "del" ? "- " : "  ";
        return `<div class="diff-line diff-${op.type}">${escapeHtml(prefix + op.line)}</div>`;
      })
      .join("");
  }

  async function apiPost(url, body) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({ ok: false, error: `Invalid server response (${res.status}).` }));
    if (!res.ok || data.ok === false) {
      const err = new Error(data.error || `Request failed with HTTP ${res.status}`);
      err.details = data.details || [];
      throw err;
    }
    return data;
  }

  function renderExplanationAndIssues(data) {
    if (data.explanation) {
      el.explanationContent.classList.remove("empty-state");
      el.explanationContent.textContent = data.explanation;
    }

    if (data.elapsed_ms != null) {
      el.aiTimingBadge.textContent = `${data.elapsed_ms} ms (${data.model || "Gemini"})`;
      el.aiTimingBadge.classList.remove("hidden");
    }

    const issues = data.issues || [];
    if (issues.length === 0) {
      el.issuesContent.innerHTML = `<p class="empty-state">No potential issues reported.</p>`;
    } else {
      el.issuesContent.innerHTML = issues
        .map(
          (issue) => `
          <div class="issue-item">
            <div class="issue-meta">
              <span class="badge badge-warning">${escapeHtml(issue.status || "potential issue")}</span>
              <span class="badge badge-neutral">${escapeHtml(issue.category || "general")}</span>
              <span class="badge badge-neutral">severity: ${escapeHtml(issue.severity || "medium")}</span>
            </div>
            <div>${escapeHtml(issue.description)}</div>
          </div>`
        )
        .join("");
    }

    renderAssumptions(data.assumptions_and_risks || []);
  }

  function renderAssumptions(items) {
    if (!items || items.length === 0) {
      el.assumptionsList.innerHTML = `<li class="empty-state">No additional AI assumptions or ambiguities listed.</li>`;
      return;
    }
    el.assumptionsList.innerHTML = items.map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  }

  function renderModernization(data) {
    state.originalCode = el.sourceInput.value;
    state.aiModernizedCode = data.modernized_code || "";
    state.modernizedCode = state.aiModernizedCode;
    state.aiTestCases = data.test_cases || [];

    el.originalCodeView.textContent = state.originalCode;
    el.modernizedEditor.value = state.modernizedCode;

    const changes = data.changes || [];
    if (changes.length === 0) {
      el.changesContent.innerHTML = `<p class="empty-state">No changes listed.</p>`;
    } else {
      el.changesContent.innerHTML = `
        <table class="data-table">
          <thead><tr><th>Change</th><th>Reason</th></tr></thead>
          <tbody>
            ${changes
              .map(
                (c) => `<tr><td>${escapeHtml(c.summary)}</td><td>${escapeHtml(c.reason)}</td></tr>`
              )
              .join("")}
          </tbody>
        </table>`;
    }

    if (data.explanation || data.issues) {
      renderExplanationAndIssues(data);
    }
    renderLineDiff();
    refreshActionButtons();
  }

  function renderGeneratedTests(data) {
    state.generatedTestCode = data.test_code || "";
    state.activeTestCode = state.generatedTestCode;
    el.activeTestCodeView.value = state.activeTestCode || "";
    if (data.compiles) {
      el.testCompileStatus.textContent = "Generated JUnit 5 tests compiled";
      el.testCompileStatus.className = "badge badge-success";
    } else {
      el.testCompileStatus.textContent = "Test compile check failed";
      el.testCompileStatus.className = "badge badge-error";
    }
    refreshActionButtons();
  }

  function renderComparison(data) {
    if (data.warning) {
      el.runnerWarningBox.textContent = data.warning;
      el.runnerWarningBox.classList.remove("hidden");
    } else {
      el.runnerWarningBox.classList.add("hidden");
    }

    const summary = data.summary || {};
    el.metricTotal.textContent = summary.total_tests ?? "-";
    el.metricOrigPassed.textContent = summary.original_passed ?? "-";
    el.metricModPassed.textContent = summary.modernized_passed ?? "-";
    el.metricDiffs.textContent = summary.behavior_differences_count ?? "-";
    el.metricRunner.textContent = data.runner_mode || "-";

    if (data.test_code) {
      state.activeTestCode = data.test_code;
      el.activeTestCodeView.value = data.test_code;
    }

    const comparisons = data.comparisons || [];
    if (comparisons.length === 0) {
      const origErr = data.original_run?.compile_error || data.original_run?.stderr || "";
      const modErr = data.modernized_run?.compile_error || data.modernized_run?.stderr || "";
      el.comparisonResultsContent.innerHTML = `
        <div class="alert alert-error">
          <strong>Execution did not produce per-test results.</strong>
          ${origErr ? `<pre>${escapeHtml(origErr)}</pre>` : ""}
          ${modErr ? `<pre>${escapeHtml(modErr)}</pre>` : ""}
        </div>`;
    } else {
      el.comparisonResultsContent.innerHTML = `
        <table class="data-table">
          <thead>
            <tr>
              <th>Test Case</th>
              <th>Original Code</th>
              <th>Modernized Code</th>
              <th>Comparison</th>
            </tr>
          </thead>
          <tbody>
            ${comparisons
              .map((row) => {
                const diffBadge = row.behavior_difference
                  ? `<span class="badge badge-error">Behavior Difference Flagged</span>`
                  : `<span class="badge badge-success">Matched</span>`;
                const origBadge = row.original_passed
                  ? `<span class="badge badge-success">PASS</span>`
                  : `<span class="badge badge-error">FAIL</span>`;
                const modBadge = row.modernized_passed
                  ? `<span class="badge badge-success">PASS</span>`
                  : `<span class="badge badge-error">FAIL</span>`;
                const details = row.difference_reason
                  ? `<div class="helper-note">${escapeHtml(row.difference_reason)}</div>`
                  : "";
                return `
                  <tr class="${row.behavior_difference ? "row-mismatch" : ""}">
                    <td><code>${escapeHtml(row.test_name)}</code>${details}</td>
                    <td>${origBadge}</td>
                    <td>${modBadge}</td>
                    <td>${diffBadge}</td>
                  </tr>`;
              })
              .join("")}
          </tbody>
        </table>`;
    }

    if (data.report_files) {
      el.reportLinksBox.classList.remove("hidden");
      el.reportPathsText.textContent = data.report_files.report_id || "";
      el.downloadMdLink.href = `/reports/${encodeURIComponent(data.report_files.markdown_filename)}`;
      el.downloadJsonLink.href = `/reports/${encodeURIComponent(data.report_files.json_filename)}`;
      loadReportHistory();
    }

    if ((summary.behavior_differences_count || 0) > 0) {
      setStatus("Behavior Difference Flagged", "warning");
    } else if (data.ok) {
      setStatus("Verified (Tests Matched)", "success");
    }
  }

  function updateHistoryLinks() {
    const selected = el.reportHistorySelect.value;
    if (!selected) return;
    el.historyMdLink.href = `/reports/${encodeURIComponent(selected + ".md")}`;
    el.historyJsonLink.href = `/reports/${encodeURIComponent(selected + ".json")}`;
  }

  async function loadReportHistory() {
    try {
      const res = await fetch("/reports");
      const data = await res.json();
      if (!res.ok || !data.ok || !data.reports?.length) return;
      el.reportHistorySelect.innerHTML = "";
      data.reports.forEach((item) => {
        const opt = document.createElement("option");
        opt.value = item.report_id;
        opt.textContent = item.report_id;
        el.reportHistorySelect.appendChild(opt);
      });
      el.reportHistoryBox.classList.remove("hidden");
      updateHistoryLinks();
    } catch {
      // Non-critical history listing
    }
  }

  async function loadSamples() {
    try {
      const res = await fetch("/samples");
      const data = await res.json();
      if (!res.ok || !data.ok) return;
      state.samples = data.samples || [];
      state.samples.forEach((sample) => {
        const opt = document.createElement("option");
        opt.value = sample.id;
        opt.textContent = sample.name;
        el.sampleSelect.appendChild(opt);
      });
    } catch (err) {
      showError(`Failed to load demo samples: ${err.message}`);
    }
  }

  el.sampleSelect.addEventListener("change", () => {
    clearError();
    const chosen = state.samples.find((s) => s.id === el.sampleSelect.value);
    if (!chosen) return;
    el.sourceInput.value = chosen.source_code;
    state.filename = chosen.filename;
    el.originalCodeView.textContent = chosen.source_code;
    if (chosen.test_code) {
      el.useSampleTestCheckbox.checked = true;
      state.activeTestCode = chosen.test_code;
      el.activeTestCodeView.value = chosen.test_code;
      el.testCompileStatus.textContent = `Loaded sample test: ${chosen.test_filename}`;
      el.testCompileStatus.className = "badge badge-info";
    }
    updateCharCounter();
    updateTrustedBadge();
    refreshActionButtons();
  });

  el.fileInput.addEventListener("change", async (event) => {
    clearError();
    const file = event.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".java")) {
      showError(`Unsupported file '${file.name}'. Please upload a .java file.`);
      el.fileInput.value = "";
      return;
    }
    const text = await file.text();
    el.sourceInput.value = text;
    state.filename = file.name;
    el.originalCodeView.textContent = text;
    updateCharCounter();
    updateTrustedBadge();
    refreshActionButtons();
  });

  el.sourceInput.addEventListener("input", () => {
    el.originalCodeView.textContent = el.sourceInput.value || "// Original Java code will appear here";
    updateCharCounter();
    updateTrustedBadge();
    refreshActionButtons();
  });

  el.modernizedEditor.addEventListener("input", () => {
    state.modernizedCode = el.modernizedEditor.value;
    renderLineDiff();
    refreshActionButtons();
  });

  el.activeTestCodeView.addEventListener("input", () => {
    state.activeTestCode = el.activeTestCodeView.value;
    el.useSampleTestCheckbox.checked = false;
    refreshActionButtons();
  });

  el.btnToggleDiff.addEventListener("click", () => {
    state.showDiff = !state.showDiff;
    el.btnToggleDiff.textContent = state.showDiff ? "Hide Line Diff" : "Show Line Diff";
    if (state.showDiff) {
      el.lineDiffContainer.classList.remove("hidden");
      renderLineDiff();
    } else {
      el.lineDiffContainer.classList.add("hidden");
    }
  });

  el.reportHistorySelect.addEventListener("change", updateHistoryLinks);

  el.useSampleTestCheckbox.addEventListener("change", () => {
    if (el.useSampleTestCheckbox.checked && state.activeSample?.test_code) {
      state.activeTestCode = state.activeSample.test_code;
      el.activeTestCodeView.value = state.activeTestCode;
      el.testCompileStatus.textContent = `Using sample test: ${state.activeSample.test_filename}`;
      el.testCompileStatus.className = "badge badge-info";
    } else if (state.generatedTestCode) {
      state.activeTestCode = state.generatedTestCode;
      el.activeTestCodeView.value = state.activeTestCode;
    }
    refreshActionButtons();
  });

  el.btnAnalyze.addEventListener("click", async () => {
    clearError();
    setLoading(true, "Analyzing legacy Java code with Gemini...");
    try {
      const code = el.sourceInput.value;
      const data = await apiPost("/analyze", {
        code,
        filename: state.filename,
      });
      state.lastAiCode = code;
      state.lastAiData = data;
      renderExplanationAndIssues(data);
      if (data.test_cases) state.aiTestCases = data.test_cases;
      setStatus("Analysis Complete", "success");
    } catch (err) {
      showError(err.message, err.details);
    } finally {
      setLoading(false);
    }
  });

  el.btnModernize.addEventListener("click", async () => {
    clearError();
    const code = el.sourceInput.value;
    if (state.lastAiCode === code && state.lastAiData?.modernized_code) {
      renderModernization(state.lastAiData);
      setStatus("Modernization Ready (Cached from Analysis)", "success");
      return;
    }
    setLoading(true, "Analyzing and generating modernized Java code...");
    try {
      const data = await apiPost("/modernize", {
        code,
        filename: state.filename,
      });
      state.lastAiCode = code;
      state.lastAiData = data;
      renderModernization(data);
      setStatus("Modernization Ready for Review", "success");
    } catch (err) {
      showError(err.message, err.details);
    } finally {
      setLoading(false);
    }
  });

  el.btnModernizeVerify.addEventListener("click", async () => {
    clearError();
    setLoading(true, "Running full analyze, modernize, test generation, and verification pipeline...");
    try {
      const data = await apiPost("/modernize-and-verify", {
        code: el.sourceInput.value,
        filename: state.filename,
        use_sample_tests: el.useSampleTestCheckbox.checked,
      });
      renderModernization(data.modernization || data);
      if (data.generated_tests) {
        renderGeneratedTests(data.generated_tests);
      }
      if (data.comparison) {
        renderComparison(data.comparison);
      }
    } catch (err) {
      showError(err.message, err.details);
    } finally {
      setLoading(false);
    }
  });

  el.btnGenerateTests.addEventListener("click", async () => {
    clearError();
    setLoading(true, "Generating and compile-checking JUnit 5 tests...");
    try {
      const data = await apiPost("/generate-tests", {
        original_code: el.sourceInput.value,
        test_cases: state.aiTestCases,
      });
      el.useSampleTestCheckbox.checked = false;
      renderGeneratedTests(data);
      setStatus("JUnit 5 Tests Generated", "success");
    } catch (err) {
      showError(err.message, err.details);
    } finally {
      setLoading(false);
    }
  });

  el.btnCompareTests.addEventListener("click", async () => {
    clearError();
    setLoading(true, "Compiling and running tests against original and modernized code...");
    try {
      const testCodeToRun =
        el.useSampleTestCheckbox.checked && state.activeSample?.test_code && el.activeTestCodeView.value === state.activeSample.test_code
          ? state.activeSample.test_code
          : el.activeTestCodeView.value || state.activeTestCode;
      const data = await apiPost("/compare", {
        original_code: el.sourceInput.value,
        modernized_code: el.modernizedEditor.value,
        test_code: testCodeToRun,
        test_cases: state.aiTestCases,
      });
      renderComparison(data);
    } catch (err) {
      showError(err.message, err.details);
    } finally {
      setLoading(false);
    }
  });

  el.btnInjectBug.addEventListener("click", () => {
    clearError();
    const current = el.modernizedEditor.value;
    if (current.includes(" > ")) {
      el.modernizedEditor.value = current.replace(" > ", " >= ");
    } else if (current.includes(">")) {
      el.modernizedEditor.value = current.replace(">", ">=");
    } else {
      showError("No '>' operator found in modernized code to inject boundary bug.");
      return;
    }
    state.modernizedCode = el.modernizedEditor.value;
    renderLineDiff();
    setStatus("Boundary Bug Injected — Re-run Comparison", "warning");
    refreshActionButtons();
  });

  el.btnResetModernized.addEventListener("click", () => {
    el.modernizedEditor.value = state.aiModernizedCode;
    state.modernizedCode = state.aiModernizedCode;
    renderLineDiff();
    setStatus("Reset to AI Proposal", "ready");
    refreshActionButtons();
  });

  el.btnCopyModernized.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(el.modernizedEditor.value);
      setStatus("Copied Modernized Code", "success");
    } catch {
      showError("Could not copy to clipboard in this browser context.");
    }
  });

  el.btnClear.addEventListener("click", () => {
    clearError();
    el.sampleSelect.value = "";
    el.fileInput.value = "";
    el.sourceInput.value = "";
    el.originalCodeView.textContent = "// Original Java code will appear here";
    el.modernizedEditor.value = "";
    state.filename = null;
    state.originalCode = "";
    state.modernizedCode = "";
    state.aiModernizedCode = "";
    state.aiTestCases = [];
    state.generatedTestCode = "";
    state.activeTestCode = "";
    state.lastAiCode = null;
    state.lastAiData = null;
    el.lineDiffContainer.classList.add("hidden");
    state.showDiff = false;
    el.btnToggleDiff.textContent = "Show Line Diff";
    el.explanationContent.textContent =
      "Run analysis or modernization to view a plain-language explanation of the submitted Java code.";
    el.explanationContent.classList.add("empty-state");
    el.issuesContent.innerHTML =
      '<span class="empty-state">AI-identified findings will appear here labeled as potential issues requiring developer review.</span>';
    el.changesContent.innerHTML =
      '<span class="empty-state">Modernization change summaries will appear here.</span>';
    el.activeTestCodeView.value = "";
    el.comparisonResultsContent.innerHTML =
      '<span class="empty-state">Run verification to compare per-test outcomes on both the original and modernized code.</span>';
    el.reportLinksBox.classList.add("hidden");
    el.runnerWarningBox.classList.add("hidden");
    el.aiTimingBadge.classList.add("hidden");
    setStatus("Ready", "ready");
    updateCharCounter();
    updateTrustedBadge();
    refreshActionButtons();
  });

  el.dismissErrorBtn.addEventListener("click", clearError);

  loadSamples().then(() => {
    updateCharCounter();
    updateTrustedBadge();
    refreshActionButtons();
  });
  loadReportHistory();
})();
