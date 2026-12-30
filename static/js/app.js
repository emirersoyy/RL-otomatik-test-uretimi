const problemSelect = document.getElementById("problemSelect");
const codeEditor = document.getElementById("codeEditor");
const entryPointBadge = document.getElementById("entryPointBadge");
const graphTypeSelect = document.getElementById("graphTypeSelect");
const layoutSelect = document.getElementById("layoutSelect");
const buildGraphBtn = document.getElementById("buildGraphBtn");
const fitGraphBtn = document.getElementById("fitGraphBtn");
const centerGraphBtn = document.getElementById("centerGraphBtn");
const jsonlUpload = document.getElementById("jsonlUpload");
const errorBanner = document.getElementById("errorBanner");
const inspectorText = document.getElementById("inspectorText");

const topbarTitle = document.getElementById("topbarTitle");
const topbarSubtitle = document.getElementById("topbarSubtitle");
const story1Panel = document.getElementById("story1-panel");
const story2Panel = document.getElementById("story2-panel");
const story3Panel = document.getElementById("story3-panel");
const story5Panel = document.getElementById("story5-panel");
const story6Panel = document.getElementById("story6-panel");
const navItems = document.querySelectorAll(".nav-item");

const metricsProblemSelect = document.getElementById("metricsProblemSelect");
const metricsCodeEditor = document.getElementById("metricsCodeEditor");
const analyzeMetricsBtn = document.getElementById("analyzeMetricsBtn");
const metricsErrorBanner = document.getElementById("metricsErrorBanner");
const metricsCountBadge = document.getElementById("metricsCountBadge");
const metricsGrid = document.getElementById("metricsGrid");
const functionsTableBody = document.getElementById("functionsTableBody");

// US-3/4 Elemanları
const rlProblemSelect = document.getElementById("rlProblemSelect");
const rlModeSelect = document.getElementById("rlModeSelect");
const rlCodeEditor = document.getElementById("rlCodeEditor");
const rlParamsGroup = document.getElementById("rlParamsGroup");
const rlEpisodes = document.getElementById("rlEpisodes");
const rlSteps = document.getElementById("rlSteps");
const rlEntryPoint = document.getElementById("rlEntryPoint");
const manualTestGroup = document.getElementById("manualTestGroup");
const rlTestCodeEditor = document.getElementById("rlTestCodeEditor");
const runRlBtn = document.getElementById("runRlBtn");
const exportPytestBtn = document.getElementById("exportPytestBtn");
const rlErrorBanner = document.getElementById("rlErrorBanner");
const rlStatusBadge = document.getElementById("rlStatusBadge");
const rlLineCov = document.getElementById("rlLineCov");
const rlBranchCov = document.getElementById("rlBranchCov");
const rlTestCount = document.getElementById("rlTestCount");
const rlLift = document.getElementById("rlLift");
const rlTimeMs = document.getElementById("rlTimeMs");
const coverageLinesView = document.getElementById("coverageLinesView");
const rlCurveBlock = document.getElementById("rlCurveBlock");
const rlCurveContainer = document.getElementById("rlCurveContainer");
const rlEstimationBox = document.getElementById("rlEstimationBox");
const coverageFunctionsBody = document.getElementById("coverageFunctionsBody");
const rlPytestBlock = document.getElementById("rlPytestBlock");
const rlPytestCode = document.getElementById("rlPytestCode");
const copyPytestBtn = document.getElementById("copyPytestBtn");

// US-5 Elemanları
const mutProblemSelect = document.getElementById("mutProblemSelect");
const mutCodeEditor = document.getElementById("mutCodeEditor");
const mutTestCodeEditor = document.getElementById("mutTestCodeEditor");
const useRlTestsBtn = document.getElementById("useRlTestsBtn");
const mutMaxMutants = document.getElementById("mutMaxMutants");
const runMutationBtn = document.getElementById("runMutationBtn");
const mutErrorBanner = document.getElementById("mutErrorBanner");
const mutStatusBadge = document.getElementById("mutStatusBadge");
const mutScore = document.getElementById("mutScore");
const mutCompRate = document.getElementById("mutCompRate");
const mutExecTime = document.getElementById("mutExecTime");
const mutKilledRatio = document.getElementById("mutKilledRatio");
const mutEquivHints = document.getElementById("mutEquivHints");
const mutantsTableBody = document.getElementById("mutantsTableBody");

let lastGeneratedPytestSuite = "";
let lastMutProblemId = "";
let lastBatchId = "";

// US-6 Elemanları
const batchDatasetList = document.getElementById("batchDatasetList");
const batchLimit = document.getElementById("batchLimit");
const batchProfile = document.getElementById("batchProfile");
const batchIncludeMut = document.getElementById("batchIncludeMut");
const runBatchBtn = document.getElementById("runBatchBtn");
const batchProgressWrap = document.getElementById("batchProgressWrap");
const batchProgressFill = document.getElementById("batchProgressFill");
const batchProgressText = document.getElementById("batchProgressText");
const batchErrorBanner = document.getElementById("batchErrorBanner");
const batchProtocolBox = document.getElementById("batchProtocolBox");
const batchSummaryBody = document.getElementById("batchSummaryBody");
const batchDetailsBody = document.getElementById("batchDetailsBody");
const exportCsvBtn = document.getElementById("exportCsvBtn");
const exportJsonBtn = document.getElementById("exportJsonBtn");
const exportHtmlBtn = document.getElementById("exportHtmlBtn");

const statNodes = document.getElementById("statNodes");
const statEdges = document.getElementById("statEdges");
const statBranches = document.getElementById("statBranches");
const statComplexity = document.getElementById("statComplexity");
const statDepth = document.getElementById("statDepth");

let problems = [];
let cy = null;

/** FastAPI hata gövdesini (metin ya da 422 doğrulama listesi) okunur Türkçe iletiye çevirir. */
const FIELD_LABELS = {
    code: "Kaynak kod",
    test_code: "Test kodu",
    entry_point: "Entry Point",
    episodes: "Episode",
    steps_per_episode: "Adım / Ep.",
    max_mutants: "Maksimum mutant sayısı",
    limit_per_dataset: "Veri seti başına problem sayısı",
    datasets: "Veri seti listesi",
};

function apiErrorText(detail, fallback) {
    if (!detail) return fallback;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
        const parts = detail.map((item) => {
            const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : "";
            const label = FIELD_LABELS[field] || field || "Girdi";
            const ctx = item.ctx || {};
            switch (item.type) {
                case "string_too_short":
                case "missing":
                    return `${label} boş olamaz.`;
                case "string_too_long":
                    return `${label} çok uzun (en fazla ${ctx.max_length} karakter).`;
                case "greater_than_equal":
                    return `${label} en az ${ctx.ge} olmalı.`;
                case "less_than_equal":
                    return `${label} en fazla ${ctx.le} olabilir.`;
                case "int_parsing":
                case "int_type":
                case "float_parsing":
                    return `${label} sayı olmalı.`;
                default:
                    return `${label}: ${item.msg || "geçersiz değer"}`;
            }
        });
        return [...new Set(parts)].join(" ") || fallback;
    }
    return detail.msg || detail.message || fallback;
}

function showError(msg) {
    errorBanner.textContent = msg;
    errorBanner.classList.remove("hidden");
}

function clearError() {
    errorBanner.textContent = "";
    errorBanner.classList.add("hidden");
}

async function loadHumanEvalProblems() {
    const res = await fetch("/api/story1/humaneval");
    problems = await res.json();
    problemSelect.innerHTML = "";
    metricsProblemSelect.innerHTML = "";
    rlProblemSelect.innerHTML = "";
    mutProblemSelect.innerHTML = "";
    problems.forEach((p, idx) => {
        const opt = document.createElement("option");
        opt.value = p.task_id;
        opt.textContent = `${p.task_id} — ${p.entry_point}()`;
        if (idx === 0) opt.selected = true;
        problemSelect.appendChild(opt);
        metricsProblemSelect.appendChild(opt.cloneNode(true));
        rlProblemSelect.appendChild(opt.cloneNode(true));
        mutProblemSelect.appendChild(opt.cloneNode(true));
    });
    if (problems.length > 0) {
        selectProblem(problems[0]);
    }
}

function selectProblem(problem) {
    codeEditor.value = problem.full_code;
    metricsCodeEditor.value = problem.full_code;
    rlCodeEditor.value = problem.full_code;
    mutCodeEditor.value = problem.full_code;
    if (lastMutProblemId !== problem.task_id) {
        mutTestCodeEditor.value = "";
        lastMutProblemId = problem.task_id;
    }
    rlEntryPoint.value = problem.entry_point || "";
    rlTestCodeEditor.value = buildHumanEvalManualTest(problem);
    problemSelect.value = problem.task_id;
    metricsProblemSelect.value = problem.task_id;
    rlProblemSelect.value = problem.task_id;
    mutProblemSelect.value = problem.task_id;
    entryPointBadge.textContent = `def ${problem.entry_point}()`;
    buildGraph();
}

function buildHumanEvalManualTest(problem) {
    if (!problem || !problem.test) return "";
    return `${problem.test.trim()}\n\ndef test_${problem.entry_point}():\n    check(${problem.entry_point})\n`;
}

problemSelect.addEventListener("change", () => {
    const found = problems.find((p) => p.task_id === problemSelect.value);
    if (found) selectProblem(found);
});

metricsProblemSelect.addEventListener("change", () => {
    const found = problems.find((p) => p.task_id === metricsProblemSelect.value);
    if (found) {
        metricsCodeEditor.value = found.full_code;
        analyzeMetrics();
    }
});

rlProblemSelect.addEventListener("change", () => {
    const found = problems.find((p) => p.task_id === rlProblemSelect.value);
    if (found) {
        rlCodeEditor.value = found.full_code;
        rlEntryPoint.value = found.entry_point || "";
        rlTestCodeEditor.value = buildHumanEvalManualTest(found);
    }
});

mutProblemSelect.addEventListener("change", () => {
    const found = problems.find((p) => p.task_id === mutProblemSelect.value);
    if (found) {
        mutCodeEditor.value = found.full_code;
        if (lastMutProblemId !== found.task_id) {
            mutTestCodeEditor.value = "";
            lastMutProblemId = found.task_id;
        }
    }
});

jsonlUpload.addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const formData = new FormData();
    formData.append("file", file);
    clearError();
    const res = await fetch("/api/story1/humaneval/upload", {
        method: "POST",
        body: formData,
    });
    const data = await res.json();
    if (!res.ok) {
        showError(apiErrorText(data.detail, "Dosya yüklenemedi."));
        return;
    }
    await loadHumanEvalProblems();
});

function getCategoryColor(category) {
    switch (category) {
        case "entry":
            return { bg: "#0d2f28", border: "#34d399", text: "#a7f3d0" };
        case "branch":
            return { bg: "#33240d", border: "#fbbf24", text: "#fde68a" };
        case "exit":
            return { bg: "#38121f", border: "#fb7185", text: "#fecdd3" };
        case "op":
            return { bg: "#1d2248", border: "#818cf8", text: "#c7d2fe" };
        default:
            return { bg: "#17223a", border: "#64748b", text: "#e2e8f0" };
    }
}

function getEdgeColor(edgeType) {
    switch (edgeType) {
        case "true":
            return "#34d399";
        case "false":
            return "#fb7185";
        case "loop":
            return "#fbbf24";
        case "exit":
            return "#64748b";
        default:
            return "#94a3b8";
    }
}

function renderCytoscape(graphData) {
    const elements = [
        ...graphData.nodes.map((n) => {
            const palette = getCategoryColor(n.category);
            return {
                data: {
                    id: n.id,
                    label: n.label,
                    node_type: n.node_type,
                    lineno: n.lineno,
                    code_snippet: n.code_snippet,
                    bg: palette.bg,
                    border: palette.border,
                    textColor: palette.text,
                },
            };
        }),
        ...graphData.edges.map((e) => ({
            data: {
                id: e.id,
                source: e.source,
                target: e.target,
                label: e.label,
                color: getEdgeColor(e.edge_type),
            },
        })),
    ];

    if (cy) {
        cy.destroy();
    }

    const layoutName = layoutSelect.value;
    cy = cytoscape({
        container: document.getElementById("cy"),
        elements,
        minZoom: 0.3,
        maxZoom: 2.2,
        wheelSensitivity: 0.15,
        style: [
            {
                selector: "node",
                style: {
                    "background-color": "data(bg)",
                    label: "data(label)",
                    color: "data(textColor)",
                    "font-family": "Segoe UI, sans-serif",
                    "font-size": "11px",
                    "font-weight": 600,
                    "text-valign": "center",
                    "text-halign": "center",
                    "text-wrap": "wrap",
                    "text-max-width": "130px",
                    width: "label",
                    height: "label",
                    padding: "10px",
                    shape: "round-rectangle",
                    "border-width": 1.25,
                    "border-color": "data(border)",
                },
            },
            {
                selector: "node:selected",
                style: {
                    "border-width": 2.5,
                    "border-color": "#38bdf8",
                },
            },
            {
                selector: "edge",
                style: {
                    width: 1.5,
                    "line-color": "data(color)",
                    "target-arrow-color": "data(color)",
                    "target-arrow-shape": "triangle",
                    "curve-style": "bezier",
                    label: "data(label)",
                    "font-size": "10px",
                    "font-weight": 600,
                    color: "#cbd5e1",
                    "text-background-color": "#0b1222",
                    "text-background-opacity": 0.92,
                    "text-background-padding": "2px",
                },
            },
        ],
        layout: {
            name: layoutName,
            directed: true,
            padding: 24,
            spacingFactor: 1.25,
            animate: true,
            animationDuration: 300,
        },
    });

    triggerAnimation(document.getElementById("cy"), "canvas-reveal");

    cy.on("tap", "node", (evt) => {
        const d = evt.target.data();
        const lineInfo = d.lineno ? `Satır ${d.lineno}` : "Satır yok";
        const snippet = d.code_snippet ? ` | Kod: ${d.code_snippet}` : "";
        inspectorText.textContent = `[${d.node_type}] ${d.label} (${lineInfo})${snippet}`;
        triggerAnimation(document.getElementById("nodeInspector"), "flash-highlight");
    });
}

async function buildGraph() {
    clearError();
    const code = codeEditor.value;
    const graphType = graphTypeSelect.value;
    setButtonLoading(buildGraphBtn, true);

    try {
        const res = await fetch("/api/story1/graph", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ code, graph_type: graphType }),
        });
        const data = await res.json();
        if (!res.ok) {
            showError(apiErrorText(data.detail, "Graph oluşturulurken hata oluştu."));
            return;
        }

        statNodes.textContent = data.stats.node_count;
        statEdges.textContent = data.stats.edge_count;
        statBranches.textContent = data.stats.branch_count;
        statComplexity.textContent = data.stats.cyclomatic_complexity_est;
        statDepth.textContent = data.stats.max_depth;
        [statNodes, statEdges, statBranches, statComplexity, statDepth].forEach((el) =>
            triggerAnimation(el, "value-pop")
        );

        renderCytoscape(data);
    } finally {
        setButtonLoading(buildGraphBtn, false);
    }
}

buildGraphBtn.addEventListener("click", buildGraph);
graphTypeSelect.addEventListener("change", buildGraph);
layoutSelect.addEventListener("change", () => {
    if (cy) {
        cy.layout({
            name: layoutSelect.value,
            directed: true,
            padding: 24,
            spacingFactor: 1.25,
            animate: true,
            animationDuration: 320,
        }).run();
    }
});
fitGraphBtn.addEventListener("click", () => {
    if (cy) cy.animate({ fit: { padding: 28 }, duration: 280, easing: "ease-out-cubic" });
});
centerGraphBtn.addEventListener("click", () => {
    // Gerçek boyut: yakınlaştırma %100 + ortala (Ekrana Sığdır'dan farklı olarak ölçeği sabitler)
    if (cy) {
        cy.animate({ zoom: 1, center: { eles: cy.elements() }, duration: 280, easing: "ease-out-cubic" });
    }
});

// Sekme geçişleri
const TAB_META = {
    story1: {
        title: "User Story 1: HumanEval Kodunun Graph Olarak Gösterimi",
        subtitle: "HumanEval veri setinden bir problem seçin veya kendi Python kodunuzu girerek CFG / AST grafiğini inceleyin.",
    },
    story2: {
        title: "User Story 2: Koddan En Az 10 Adet Metrik Üretimi",
        subtitle: "Radon ve AST analizörleri ile boyut, karmaşıklık, Halstead ve yapısal kod metriklerini hesaplayın.",
    },
    story3: {
        title: "User Story 3 & 4: RL ile Otomatik Test Üretimi, Cover Rate & Test Sayısı",
        subtitle: "Tabular Q-Learning ajanı ile test üretin veya kendi test kodunuzla Emma/ReSharper tarzı satır bazlı coverage haritasını inceleyin.",
    },
    story5: {
        title: "User Story 5: Mutation Score, Test Execution Time & Compilation Rate",
        subtitle: "AST tabanlı mutantlar oluşturarak test paketinizin hata yakalama gücünü, çalışma süresini ve derlenme oranını ölçün.",
    },
    story6: {
        title: "User Story 6: 4 Veri Setiyle Data-Leakage'siz Toplu Test & Raporlama",
        subtitle: "TestGenEvalLite kalibrasyonu, TestGenEval ana deneyi ve HumanEval / Small67 dış testlerini veri sızıntısı olmadan çalıştırın.",
    },
};

navItems.forEach((btn) => {
    btn.addEventListener("click", () => {
        if (btn.classList.contains("disabled")) return;
        const tab = btn.dataset.tab;
        navItems.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");

        story1Panel.classList.toggle("hidden", tab !== "story1");
        story2Panel.classList.toggle("hidden", tab !== "story2");
        story3Panel.classList.toggle("hidden", tab !== "story3");
        story5Panel.classList.toggle("hidden", tab !== "story5");
        story6Panel.classList.toggle("hidden", tab !== "story6");

        const activePanelMap = {
            story1: story1Panel,
            story2: story2Panel,
            story3: story3Panel,
            story5: story5Panel,
            story6: story6Panel,
        };
        triggerAnimation(activePanelMap[tab], "panel-animate");

        if (TAB_META[tab]) {
            topbarTitle.textContent = TAB_META[tab].title;
            topbarSubtitle.textContent = TAB_META[tab].subtitle;
            triggerAnimation(document.querySelector(".topbar-copy"), "title-animate");
        }
        if (tab === "story2") {
            if (!metricsCodeEditor.value.trim() && codeEditor.value.trim()) {
                metricsCodeEditor.value = codeEditor.value;
            }
            analyzeMetrics();
        } else if (tab === "story3" && !rlCodeEditor.value.trim() && codeEditor.value.trim()) {
            rlCodeEditor.value = codeEditor.value;
        } else if (tab === "story5" && !mutCodeEditor.value.trim() && codeEditor.value.trim()) {
            mutCodeEditor.value = codeEditor.value;
        } else if (tab === "story6") {
            loadStory6Datasets();
        }
    });
});

async function analyzeMetrics() {
    metricsErrorBanner.classList.add("hidden");
    const code = metricsCodeEditor.value;
    setButtonLoading(analyzeMetricsBtn, true);

    try {
        const res = await fetch("/api/story2/metrics", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ code }),
        });
        const data = await res.json();
        if (!res.ok) {
            metricsErrorBanner.textContent = apiErrorText(data.detail, "Metrik hesaplanamadı.");
            metricsErrorBanner.classList.remove("hidden");
            return;
        }

        metricsCountBadge.textContent = `${data.total_metrics_count} Metrik`;
        triggerAnimation(metricsCountBadge, "value-pop");
        metricsGrid.innerHTML = "";
        data.metrics.forEach((m, idx) => {
            const card = document.createElement("div");
            card.className = "metric-card";
            card.style.animationDelay = `${Math.min(idx * 18, 360)}ms`;
            card.innerHTML = `
                <div class="metric-top">
                    <span class="metric-name">${m.name}</span>
                    <span class="cat-badge">${m.category}</span>
                </div>
                <div class="metric-value">${m.value}</div>
                <div class="metric-desc">${m.description}</div>
            `;
            metricsGrid.appendChild(card);
        });

        functionsTableBody.innerHTML = "";
        if (data.functions.length === 0) {
            functionsTableBody.innerHTML = '<tr><td colspan="4" class="muted-cell">Fonksiyon bulunamadı.</td></tr>';
        } else {
            data.functions.forEach((fn) => {
                const rankClass = fn.rank === "A" || fn.rank === "B" ? "" : fn.rank === "C" ? "warn" : "high";
                const tr = document.createElement("tr");
                tr.innerHTML = `
                    <td><code>${fn.name}()</code></td>
                    <td>${fn.lineno}</td>
                    <td>${fn.complexity}</td>
                    <td><span class="rank-badge ${rankClass}">${fn.rank}</span></td>
                `;
                functionsTableBody.appendChild(tr);
            });
            animateRows(functionsTableBody, "tr");
        }
    } finally {
        setButtonLoading(analyzeMetricsBtn, false);
    }
}

analyzeMetricsBtn.addEventListener("click", analyzeMetrics);

// ============================================================================
// User Story 3 & 4: RL Cover Rate, Coverage Haritası, Öğrenme Eğrisi
// ============================================================================

function escapeHtml(text) {
    return String(text)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
}

rlModeSelect.addEventListener("change", () => {
    const isManual = rlModeSelect.value === "manual";
    rlParamsGroup.classList.toggle("hidden", isManual);
    manualTestGroup.classList.toggle("hidden", !isManual);
    exportPytestBtn.classList.toggle("hidden", isManual);
    loadManualSampleBtn.classList.toggle("hidden", !isManual);
    rlProblemSelect.closest(".form-row").classList.toggle("hidden", isManual);
    renderRlGuide(isManual);
    if (isManual) {
        rlCodeEditor.value = "";
        rlTestCodeEditor.value = "";
    } else if (!rlCodeEditor.value.trim()) {
        const found = problems.find((p) => p.task_id === rlProblemSelect.value);
        if (found) {
            rlCodeEditor.value = found.full_code;
            rlEntryPoint.value = found.entry_point || "";
        }
    }
    runRlBtn.textContent = isManual
        ? "Manuel Testi Çalıştır & Cover Rate Hesapla"
        : "RL ile Test Üret & Cover Rate Hesapla";
    triggerAnimation(rlGuideBox, "result-reveal");
    triggerAnimation(isManual ? manualTestGroup : rlParamsGroup, "result-reveal");
    triggerAnimation(runRlBtn, "flash-highlight");
});

// Kod editörlerinde Tab (4 boşluk) ve ':' sonrası otomatik girinti desteği
[codeEditor, metricsCodeEditor, rlCodeEditor, rlTestCodeEditor, mutCodeEditor, mutTestCodeEditor].forEach((ta) => {
    if (!ta) return;
    ta.addEventListener("keydown", (e) => {
        if (e.key === "Tab") {
            e.preventDefault();
            const start = ta.selectionStart;
            const end = ta.selectionEnd;
            ta.value = `${ta.value.substring(0, start)}    ${ta.value.substring(end)}`;
            ta.selectionStart = ta.selectionEnd = start + 4;
        } else if (e.key === "Enter") {
            const start = ta.selectionStart;
            const before = ta.value.substring(0, start);
            const currentLine = before.split("\n").pop() || "";
            const baseIndent = (currentLine.match(/^\s*/) || [""])[0];
            const extra = currentLine.trimEnd().endsWith(":") ? "    " : "";
            if (baseIndent || extra) {
                e.preventDefault();
                const insert = `\n${baseIndent}${extra}`;
                ta.value = `${before}${insert}${ta.value.substring(ta.selectionEnd)}`;
                ta.selectionStart = ta.selectionEnd = start + insert.length;
            }
        }
    });
});

function renderCoverageLines(lines) {
    if (!lines || lines.length === 0) {
        coverageLinesView.innerHTML = '<div class="muted-cell" style="padding: 16px;">Satır bilgisi yok.</div>';
        return;
    }
    coverageLinesView.innerHTML = lines
        .map(
            (ln) => `
            <div class="cov-line ${ln.status}">
                <span class="cov-lno">${ln.lineno}</span>
                <span class="cov-hits">${ln.hit_count > 0 ? `${ln.hit_count}x` : ""}</span>
                <span>${escapeHtml(ln.code)}</span>
            </div>`
        )
        .join("");
    triggerAnimation(coverageLinesView, "result-reveal");
    animateRows(coverageLinesView, ".cov-line", 24);
}

function renderCoverageFunctions(functions) {
    if (!functions || functions.length === 0) {
        coverageFunctionsBody.innerHTML = '<tr><td colspan="5" class="muted-cell">Fonksiyon bilgisi yok.</td></tr>';
        return;
    }
    coverageFunctionsBody.innerHTML = functions
        .map(
            (fn) => `
            <tr>
                <td><code>${escapeHtml(fn.name)}()</code></td>
                <td>${fn.start_line}–${fn.end_line}</td>
                <td>${fn.covered_lines} / ${fn.executable_lines}</td>
                <td><strong>%${fn.line_coverage_pct}</strong></td>
                <td>%${fn.branch_coverage_pct}</td>
            </tr>`
        )
        .join("");
    animateRows(coverageFunctionsBody, "tr");
}

function renderLearningCurve(history) {
    if (!history || history.length === 0) {
        rlCurveContainer.innerHTML = '<div class="muted-cell" style="padding: 16px;">Öğrenme eğrisi verisi yok.</div>';
        return;
    }
    const w = 640;
    const h = 170;
    const padL = 36;
    const padR = 14;
    const padT = 14;
    const padB = 26;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;
    const maxEp = Math.max(1, history[history.length - 1].episode);

    const toPoints = (getter) =>
        history
            .map((pt) => {
                const x = padL + ((pt.episode - 1) / Math.max(1, maxEp - 1)) * plotW;
                const y = padT + (1 - Math.min(100, Math.max(0, getter(pt))) / 100) * plotH;
                return `${x.toFixed(1)},${y.toFixed(1)}`;
            })
            .join(" ");

    const linePts = toPoints((p) => p.line_coverage_pct);
    const branchPts = toPoints((p) => p.branch_coverage_pct);

    rlCurveContainer.innerHTML = `
        <svg viewBox="0 0 ${w} ${h}" width="100%" height="170" preserveAspectRatio="none">
            <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${h - padB}" stroke="#334155" stroke-width="1"/>
            <line x1="${padL}" y1="${h - padB}" x2="${w - padR}" y2="${h - padB}" stroke="#334155" stroke-width="1"/>
            <line x1="${padL}" y1="${padT + plotH * 0.5}" x2="${w - padR}" y2="${padT + plotH * 0.5}" stroke="#1e293b" stroke-dasharray="4 4"/>
            <text x="4" y="${padT + 8}" fill="#94a3b8" font-size="10">100%</text>
            <text x="9" y="${padT + plotH * 0.5 + 4}" fill="#94a3b8" font-size="10">50%</text>
            <text x="14" y="${h - padB}" fill="#94a3b8" font-size="10">0%</text>
            <text x="${padL}" y="${h - 6}" fill="#94a3b8" font-size="10">Ep 1</text>
            <text x="${w - padR - 36}" y="${h - 6}" fill="#94a3b8" font-size="10">Ep ${maxEp}</text>
            <polyline class="curve-line-draw" fill="none" stroke="#818cf8" stroke-width="2.2" points="${linePts}"/>
            <polyline class="curve-line-draw-dashed" fill="none" stroke="#34d399" stroke-width="1.9" stroke-dasharray="5 3" points="${branchPts}"/>
        </svg>
    `;
    const mainPoly = rlCurveContainer.querySelector(".curve-line-draw");
    if (mainPoly && typeof mainPoly.getTotalLength === "function") {
        const len = Math.ceil(mainPoly.getTotalLength() || 1000);
        mainPoly.style.setProperty("--curve-len", String(len));
    }
    triggerAnimation(rlCurveContainer, "result-reveal");
}

const TEST_STATUS_LABELS = {
    passed: "geçti",
    failed: "kaldı",
    error: "hata",
    compile_error: "derlenemedi",
    skipped: "atlandı",
};
const TEST_STATUS_PILL = {
    passed: "killed",
    failed: "survived",
    error: "survived",
    compile_error: "survived",
    skipped: "timeout",
};

/** Uyarı listesini ve (varsa) test bazlı sonuçları bilgi kutusunda gösterir. */
function renderNotices(box, warnings, testResults) {
    const notes = (warnings || []).filter(Boolean);
    const tests = testResults || [];
    if (notes.length === 0 && tests.length === 0) {
        box.classList.add("hidden");
        box.innerHTML = "";
        return;
    }
    const noteHtml = notes.map((w) => `<div>${escapeHtml(w)}</div>`).join("");
    const testHtml = tests.length
        ? `<div class="notice-tests">${tests
              .map(
                  (t) =>
                      `<span class="status-pill ${TEST_STATUS_PILL[t.status] || "timeout"}" title="${escapeHtml(
                          t.message || ""
                      )}">${escapeHtml(t.name)}: ${TEST_STATUS_LABELS[t.status] || t.status}</span>`
              )
              .join("")}</div>`
        : "";
    // Geçmeyen testlerin hata iletileri (fareyle üzerine gelmeye gerek kalmadan)
    const failing = tests.filter((t) => t.message && t.status !== "passed" && t.status !== "skipped");
    const detailHtml = failing
        .slice(0, 5)
        .map((t) => `<div class="notice-detail"><code>${escapeHtml(t.name)}</code> → ${escapeHtml(t.message)}</div>`)
        .join("");
    const undefinedNames = [
        ...new Set(
            failing
                .map((t) => /name '([^']+)' is not defined/.exec(t.message))
                .filter(Boolean)
                .map((m) => m[1])
        ),
    ];
    const hintHtml = undefinedNames.length
        ? `<div class="notice-hint">Testler kaynak kodda bulunmayan <code>${escapeHtml(
              undefinedNames.join(", ")
          )}</code> adını kullanıyor. Kaynak kod ile test kodunun aynı programa ait olduğundan emin olun.</div>`
        : "";
    box.innerHTML = noteHtml + hintHtml + testHtml + detailHtml;
    box.classList.remove("hidden");
}

/** Bir <input type="file"> seçimini ilgili metin kutusuna yükler. */
function bindFileLoader(inputId, editor) {
    const input = document.getElementById(inputId);
    if (!input) return;
    input.addEventListener("change", async () => {
        const file = input.files && input.files[0];
        if (!file) return;
        if (file.size > 512 * 1024) {
            alert("Dosya 512 KB sınırını aşıyor.");
        } else {
            editor.value = await file.text();
        }
        input.value = "";
    });
}

bindFileLoader("rlCodeFile", rlCodeEditor);
bindFileLoader("rlTestFile", rlTestCodeEditor);
bindFileLoader("mutCodeFile", mutCodeEditor);
bindFileLoader("mutTestFile", mutTestCodeEditor);

const loadManualSampleBtn = document.getElementById("loadManualSampleBtn");
const rlGuideBox = document.getElementById("rlGuideBox");

const RL_GUIDE = {
    rl: [
        "Aşağıya test edilecek Python kodunu girin: hazır problem seçin, yapıştırın veya .py dosyası yükleyin.",
        "Entry Point'i boş bırakırsanız koddaki tüm fonksiyonlar ve sınıf metotları test edilir.",
        "<em>RL ile Test Üret &amp; Cover Rate Hesapla</em>'ya basın. Sağda Cover Rate, test sayısı, kapsama haritası ve üretilen pytest dosyası görünür.",
    ],
    manual: [
        "<strong>Kaynak Kodu</strong> kutusuna projenizin kodunu yapıştırın veya .py dosyasını yükleyin.",
        "<strong>Test Kodu</strong> kutusuna o kodun testlerini yapıştırın veya test dosyasını yükleyin (pytest, unittest veya düz assert).",
        "<em>Manuel Testi Çalıştır</em>'a basın. Sağda testlerinizin Cover Rate'i ve hangi testin geçip kaldığı görünür.",
    ],
};

function renderRlGuide(isManual) {
    const steps = RL_GUIDE[isManual ? "manual" : "rl"];
    const tail = isManual ? "<span>Nasıl göründüğünü denemek için <em>Örnek Kod + Test Doldur</em> düğmesini kullanabilirsiniz.</span>" : "";
    rlGuideBox.innerHTML = `<ol>${steps.map((s) => `<li>${s}</li>`).join("")}</ol>${tail}`;
}
renderRlGuide(false);

const MANUAL_SAMPLE_CODE = `class Hesap:
    def __init__(self, bakiye):
        self.bakiye = bakiye

    def cek(self, tutar):
        if tutar <= 0:
            raise ValueError("tutar pozitif olmali")
        if tutar > self.bakiye:
            return False
        self.bakiye -= tutar
        return True


def indirim(fiyat, uye):
    if uye:
        return fiyat * 0.9
    return fiyat
`;

const MANUAL_SAMPLE_TESTS = `import pytest
from banka import Hesap, indirim


def test_para_cekme():
    hesap = Hesap(100)
    assert hesap.cek(30) is True
    assert hesap.bakiye == 70


def test_yetersiz_bakiye():
    assert Hesap(10).cek(50) is False


def test_gecersiz_tutar():
    with pytest.raises(ValueError):
        Hesap(10).cek(0)


def test_uye_indirimi():
    assert indirim(200, True) == 180
`;

loadManualSampleBtn.addEventListener("click", () => {
    rlCodeEditor.value = MANUAL_SAMPLE_CODE;
    rlTestCodeEditor.value = MANUAL_SAMPLE_TESTS;
    triggerAnimation(rlCodeEditor, "flash-highlight");
    triggerAnimation(rlTestCodeEditor, "flash-highlight");
});

const rlNoticeBox = document.getElementById("rlNoticeBox");
const mutNoticeBox = document.getElementById("mutNoticeBox");

async function runStory3() {
    rlErrorBanner.classList.add("hidden");
    renderNotices(rlNoticeBox, [], []);
    const isManual = rlModeSelect.value === "manual";
    setButtonLoading(runRlBtn, true);
    rlStatusBadge.textContent = "Çalışıyor...";
    rlStatusBadge.classList.add("is-pulsing");

    try {
        if (isManual) {
            const res = await fetch("/api/story3/evaluate-manual", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    code: rlCodeEditor.value,
                    test_code: rlTestCodeEditor.value,
                }),
            });
            const data = await res.json();
            if (!res.ok) {
                throw new Error(apiErrorText(data.detail, "Manuel değerlendirme başarısız."));
            }
            if (!data.compilation_ok) {
                throw new Error(data.syntax_error || "Kod derlenemedi.");
            }
            rlLineCov.textContent = `%${data.line_cover_rate}`;
            rlBranchCov.textContent = `%${data.branch_cover_rate}`;
            rlTestCount.textContent = `${data.tests_passed} / ${data.tests_run}`;
            rlLift.textContent = "Manuel";
            rlTimeMs.textContent = `${data.execution_time_ms}`;
            const notGreen = data.tests_run - data.tests_passed;
            rlStatusBadge.textContent =
                data.tests_run === 0
                    ? "Test bulunamadı"
                    : notGreen > 0
                      ? `${notGreen} test geçmedi`
                      : `${data.tests_passed} test geçti`;
            renderNotices(rlNoticeBox, data.warnings, data.test_results);
            renderCoverageLines(data.lines);
            renderCoverageFunctions(data.functions);
            rlCurveBlock.classList.add("hidden");
            rlEstimationBox.classList.add("hidden");
            rlPytestBlock.classList.add("hidden");
        } else {
            const res = await fetch("/api/story3/generate-rl", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    code: rlCodeEditor.value,
                    entry_point: rlEntryPoint.value.trim() || null,
                    episodes: Number(rlEpisodes.value) || 60,
                    steps_per_episode: Number(rlSteps.value) || 8,
                }),
            });
            const data = await res.json();
            if (!res.ok) {
                throw new Error(apiErrorText(data.detail, "RL test üretimi başarısız."));
            }
            if (!data.compilation_ok) {
                throw new Error(data.syntax_error || "Kaynak kod derlenemedi.");
            }
            rlLineCov.textContent = `%${data.cover_rate}`;
            rlBranchCov.textContent = `%${data.branch_cover_rate}`;
            rlTestCount.textContent = `${data.test_count}`;
            const sign = data.rl_coverage_lift >= 0 ? "+" : "";
            rlLift.textContent = `${sign}%${data.rl_coverage_lift}`;
            rlTimeMs.textContent = `${data.generation_time_ms}`;
            rlStatusBadge.textContent = `${data.entry_point} • ${data.test_count} test`;
            renderNotices(rlNoticeBox, data.warnings, []);

            renderCoverageLines(data.coverage_report?.lines || []);
            renderCoverageFunctions(data.coverage_report?.functions || []);
            rlCurveBlock.classList.remove("hidden");
            renderLearningCurve(data.episode_history || []);

            if (data.estimation) {
                const est = data.estimation;
                rlEstimationBox.classList.remove("hidden");
                rlEstimationBox.innerHTML = `
                    <div><strong>Opsiyonel Kod Metrikleri &amp; RL Tahminlemesi:</strong>
                    Tahmini Hata: <strong>${est.estimated_bugs}</strong> • Risk: <strong>${est.risk_level}</strong> •
                    Optimum Test Sayısı: <strong>${est.optimal_test_count}</strong> (Yeterlilik: %${est.adequacy_ratio_pct})</div>
                    <div class="muted-text">${escapeHtml(est.explanation)}</div>
                `;
            } else {
                rlEstimationBox.classList.add("hidden");
            }

            rlPytestBlock.classList.remove("hidden");
            lastGeneratedPytestSuite = data.pytest_suite_code || "";
            rlPytestCode.textContent = lastGeneratedPytestSuite || "Test kodu üretilemedi.";
            triggerAnimation(rlPytestCode, "result-reveal");
            triggerAnimation(rlStatusBadge, "value-pop");
        }
    } catch (err) {
        rlErrorBanner.textContent = err.message;
        rlErrorBanner.classList.remove("hidden");
        rlStatusBadge.textContent = "Hata";
    } finally {
        setButtonLoading(runRlBtn, false);
        rlStatusBadge.classList.remove("is-pulsing");
    }
}

runRlBtn.addEventListener("click", runStory3);

exportPytestBtn.addEventListener("click", async () => {
    rlErrorBanner.classList.add("hidden");
    try {
        const res = await fetch("/api/story3/export-pytest", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                code: rlCodeEditor.value,
                entry_point: rlEntryPoint.value.trim() || null,
                episodes: Number(rlEpisodes.value) || 60,
                steps_per_episode: Number(rlSteps.value) || 8,
            }),
        });
        if (!res.ok) {
            const err = await res.json();
            throw new Error(apiErrorText(err.detail, "Dışa aktarma başarısız."));
        }
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `test_${(rlEntryPoint.value.trim() || "rl").replace(/\W+/g, "_")}_generated.py`;
        a.click();
        URL.revokeObjectURL(url);
    } catch (err) {
        rlErrorBanner.textContent = err.message;
        rlErrorBanner.classList.remove("hidden");
    }
});

copyPytestBtn.addEventListener("click", async () => {
    if (!lastGeneratedPytestSuite) return;
    await navigator.clipboard.writeText(lastGeneratedPytestSuite);
    const labelNode = Array.from(copyPytestBtn.childNodes).find((n) => n.nodeType === Node.TEXT_NODE);
    if (labelNode) {
        labelNode.nodeValue = "Kopyalandı!";
    } else {
        copyPytestBtn.textContent = "Kopyalandı!";
    }
    triggerAnimation(copyPytestBtn, "btn-copied");
    setTimeout(() => {
        const node = Array.from(copyPytestBtn.childNodes).find((n) => n.nodeType === Node.TEXT_NODE);
        if (node) {
            node.nodeValue = "Kodu Kopyala";
        } else {
            copyPytestBtn.textContent = "Kodu Kopyala";
        }
        copyPytestBtn.classList.remove("btn-copied");
    }, 1500);
});

// ============================================================================
// User Story 5: Mutation Score, Test Execution Time & Compilation Rate
// ============================================================================

useRlTestsBtn.addEventListener("click", () => {
    // Testler ait oldukları kaynak kodla birlikte aktarılır; aksi halde tanımsız isim hatası oluşur.
    const tests = rlModeSelect.value === "manual" ? rlTestCodeEditor.value : lastGeneratedPytestSuite || rlTestCodeEditor.value;
    if (!tests.trim() || !rlCodeEditor.value.trim()) {
        mutErrorBanner.textContent = "Aktarılacak test yok: önce 03 (RL Test & Kapsama) sekmesinde test üretin veya test kodu girin.";
        mutErrorBanner.classList.remove("hidden");
        return;
    }
    mutErrorBanner.classList.add("hidden");
    mutCodeEditor.value = rlCodeEditor.value;
    mutTestCodeEditor.value = tests;
    triggerAnimation(mutCodeEditor, "flash-highlight");
    triggerAnimation(mutTestCodeEditor, "flash-highlight");
});

async function runStory5() {
    mutErrorBanner.classList.add("hidden");
    renderNotices(mutNoticeBox, [], []);
    setButtonLoading(runMutationBtn, true);
    mutStatusBadge.textContent = "Mutantlar test ediliyor...";
    mutStatusBadge.classList.add("is-pulsing");

    try {
        const res = await fetch("/api/story5/analyze", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                code: mutCodeEditor.value,
                test_code: mutTestCodeEditor.value.trim() || null,
                max_mutants: Number(mutMaxMutants.value) || 30,
            }),
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(apiErrorText(data.detail, "Mutasyon analizi başarısız."));
        }
        if (!data.compilation_ok) {
            throw new Error(data.syntax_error || "Kod derlenemedi.");
        }

        mutScore.textContent = `%${data.mutation_score}`;
        mutCompRate.textContent = `%${data.compilation_rate} (${data.compiled_tests_count}/${data.total_tests_count})`;
        const mutNotes = [];
        if (data.total_tests_count > 0) {
            mutNotes.push(
                `Test geçme oranı: %${data.test_pass_rate} (${data.passed_tests_count}/${data.total_tests_count} test orijinal kodda geçti).`
            );
        }
        if (data.note) mutNotes.push(data.note);
        renderNotices(mutNoticeBox, mutNotes, data.test_results);
        mutExecTime.textContent = `${data.test_execution_time_ms} ms`;
        mutKilledRatio.textContent = `${data.killed_mutants} / ${data.total_mutants}`;
        mutEquivHints.textContent = `${data.equivalent_mutant_hints}`;
        mutStatusBadge.textContent = `Toplam ${data.total_analysis_time_ms} ms`;

        if (!mutTestCodeEditor.value.trim() && data.used_test_code) {
            mutTestCodeEditor.value = data.used_test_code;
        }

        if (!data.mutants || data.mutants.length === 0) {
            mutantsTableBody.innerHTML = `<tr><td colspan="6" class="muted-cell">${escapeHtml(
                data.note || "Mutant üretilemedi."
            )}</td></tr>`;
        } else {
            mutantsTableBody.innerHTML = data.mutants
                .map((m) => {
                    const eqBadge = m.is_equivalent_hint ? '<span class="equiv-tag">Eşdeğer?</span>' : "";
                    return `
                        <tr>
                            <td><code>${escapeHtml(m.mutant_id)}</code></td>
                            <td>${escapeHtml(m.operator)}</td>
                            <td>${m.lineno}</td>
                            <td><code>${escapeHtml(m.original_code)}</code> → <code>${escapeHtml(m.mutated_code)}</code></td>
                            <td><span class="status-pill ${m.status}">${m.status}</span>${eqBadge}</td>
                            <td>${m.duration_ms}</td>
                        </tr>
                    `;
                })
                .join("");
            animateRows(mutantsTableBody, "tr");
        }
        triggerAnimation(mutStatusBadge, "value-pop");
    } catch (err) {
        mutErrorBanner.textContent = err.message;
        mutErrorBanner.classList.remove("hidden");
        mutStatusBadge.textContent = "Hata";
    } finally {
        setButtonLoading(runMutationBtn, false);
        mutStatusBadge.classList.remove("is-pulsing");
    }
}

runMutationBtn.addEventListener("click", runStory5);

// ============================================================================
// User Story 6: 4 Veri Setiyle Data-Leakage-Free Toplu Test & Raporlama
// ============================================================================

async function loadStory6Datasets() {
    if (batchDatasetList.children.length > 0) return;
    const res = await fetch("/api/story6/datasets");
    const datasets = await res.json();
    batchDatasetList.innerHTML = datasets
        .map(
            (ds) => `
            <div class="dataset-item">
                <label>
                    <input type="checkbox" class="batch-ds-cb" value="${escapeHtml(ds.name)}" />
                    <span>${escapeHtml(ds.name)}</span>
                </label>
                <span class="cat-badge">${escapeHtml(ds.role)} (${ds.count})</span>
            </div>`
        )
        .join("");
}

function renderBatchResponse(data) {
    lastBatchId = data.batch_id;
    exportCsvBtn.disabled = false;
    exportJsonBtn.disabled = false;
    exportHtmlBtn.disabled = false;
    [exportCsvBtn, exportJsonBtn, exportHtmlBtn].forEach((btn) => triggerAnimation(btn, "flash-highlight"));

    batchProtocolBox.classList.remove("hidden");
    batchProtocolBox.innerHTML = `
        <div><strong>Protokol:</strong> ${escapeHtml(data.protocol)}</div>
        <div class="muted-text">Rapor ID: <code>${escapeHtml(data.batch_id)}</code> • Toplam Süre: <strong>${data.total_duration_ms} ms</strong></div>
    `;
    triggerAnimation(batchProtocolBox, "result-reveal");

    const cal = data.calibration_params || {};
    const trials = data.calibration_trials || [];
    const calBlock = document.getElementById("batchCalibrationBlock");
    if (trials.length > 0) {
        calBlock.classList.remove("hidden");
        triggerAnimation(calBlock, "result-reveal");
        const calBody = document.getElementById("batchCalibrationBody");
        calBody.innerHTML = trials
            .map(
                (t) => `
            <tr>
                <td>${t.reward_coverage_weight}</td>
                <td>${t.reward_approach_weight}</td>
                <td>${t.epsilon_start}</td>
                <td>%${t.avg_line_cover_rate}</td>
                <td>%${t.avg_branch_cover_rate}</td>
                <td>${t.avg_learning_curve_auc}</td>
                <td>${t.selected ? '<span class="status-pill killed" title="Bu yapılandırma seçildi ve sonraki aşamalar için kilitlendi">Seçildi</span>' : ""}</td>
            </tr>`
            )
            .join("");
        animateRows(calBody, "tr");
    } else {
        calBlock.classList.add("hidden");
    }
    batchProtocolBox.innerHTML += `<div class="muted-text">${
        cal.calibrated
            ? `Kalibrasyon: ${cal.calibration_problem_count} TestGenEvalLite problemi üzerinde seçilen ağırlıklar (kapsama=${cal.reward_coverage_weight}, yaklaşma=${cal.reward_approach_weight}, ε=${cal.epsilon_start}) sonraki aşamalar için kilitlendi.`
            : escapeHtml(cal.note || "Kalibrasyon yapılmadı.")
    }</div>`;

    batchSummaryBody.innerHTML = (data.summaries || [])
        .map(
            (s) => `
            <tr>
                <td class="wrap-cell"><strong>${escapeHtml(s.dataset)}</strong><span class="cell-sub">${PHASE_LABELS[s.phase] || escapeHtml(s.phase)}</span></td>
                <td title="%${s.compilation_rate}">${s.compiled_count} / ${s.total_problems}</td>
                <td><strong>%${s.avg_line_cover_rate}</strong></td>
                <td>%${s.avg_branch_cover_rate}</td>
                <td>${s.avg_test_count}</td>
                <td>%${s.avg_test_compilation_rate}</td>
                <td><strong>%${s.avg_mutation_score}</strong></td>
                <td>${(s.total_execution_time_ms / 1000).toFixed(1)}</td>
            </tr>`
        )
        .join("");

    batchDetailsBody.innerHTML = (data.results || [])
        .map(
            (r) => `
            <tr>
                <td class="wrap-cell" title="${escapeHtml(r.task_id)}"><code>${escapeHtml(r.entry_point)}()</code><span class="cell-sub">${escapeHtml(r.dataset)} · ${escapeHtml(shortTaskId(r.task_id, r.dataset))}</span></td>
                <td><span class="status-pill ${r.compilation_ok ? "killed" : "survived"}">${r.compilation_ok ? "OK" : "HATA"}</span></td>
                <td>%${r.line_cover_rate}</td>
                <td>%${r.branch_cover_rate}</td>
                <td>${r.test_count}</td>
                <td>%${r.test_compilation_rate}</td>
                <td>%${r.mutation_score}</td>
                <td>${Math.round(r.execution_time_ms)}</td>
            </tr>`
        )
        .join("");
    animateRows(batchSummaryBody, "tr");
    animateRows(batchDetailsBody, "tr");
}

const PHASE_LABELS = { calibration: "Kalibrasyon", main_experiment: "Ana deney", external_test: "Dış test" };

/** Veri seti ön ekini ve fonksiyon son ekini atar: "TestGenEval/sympy__sympy-18835::group" -> "sympy__sympy-18835". */
function shortTaskId(taskId, dataset) {
    let id = String(taskId || "");
    if (dataset && id.startsWith(dataset + "/")) id = id.slice(dataset.length + 1);
    const cut = id.indexOf("::");
    return cut > 0 ? id.slice(0, cut) : id;
}

async function runStory6Batch() {
    batchErrorBanner.classList.add("hidden");
    const selected = Array.from(document.querySelectorAll(".batch-ds-cb:checked")).map((c) => c.value);
    if (selected.length === 0) {
        batchErrorBanner.textContent = "En az bir veri seti seçmelisiniz.";
        batchErrorBanner.classList.remove("hidden");
        return;
    }

    setButtonLoading(runBatchBtn, true);
    batchProgressWrap.classList.remove("hidden");
    triggerAnimation(batchProgressWrap, "result-reveal");
    batchProgressFill.style.width = "0%";
    batchProgressText.textContent = "Toplu test başlatılıyor...";

    try {
        const res = await fetch("/api/story6/run-batch-async", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                datasets: selected,
                limit_per_dataset: Number(batchLimit.value) || 4,
                profile: batchProfile.value,
                include_mutation: batchIncludeMut.value === "true",
            }),
        });
        const job = await res.json();
        if (!res.ok) {
            throw new Error(apiErrorText(job.detail, "Toplu test başlatılamadı."));
        }

        const poll = async () => {
            const jr = await fetch(`/api/story6/jobs/${job.job_id}`);
            const status = await jr.json();
            batchProgressFill.style.width = `${status.progress_pct}%`;
            batchProgressText.textContent =
                status.status === "running"
                    ? `${status.completed_items} / ${status.total_items} (${status.current_dataset} • ${status.current_task_id})`
                    : `Tamamlandı (${status.total_items} / ${status.total_items})`;

            if (status.status === "completed" && status.result) {
                renderBatchResponse(status.result);
                setButtonLoading(runBatchBtn, false);
                return;
            }
            if (status.status === "failed") {
                throw new Error(status.error || "Toplu test başarısız oldu.");
            }
            setTimeout(() => {
                poll().catch((err) => {
                    batchErrorBanner.textContent = err.message;
                    batchErrorBanner.classList.remove("hidden");
                    setButtonLoading(runBatchBtn, false);
                });
            }, 600);
        };
        await poll();
    } catch (err) {
        batchErrorBanner.textContent = err.message;
        batchErrorBanner.classList.remove("hidden");
        setButtonLoading(runBatchBtn, false);
    }
}

runBatchBtn.addEventListener("click", runStory6Batch);
exportCsvBtn.addEventListener("click", () => {
    if (lastBatchId) window.location.href = `/api/story6/export/${lastBatchId}?format=csv`;
});
exportJsonBtn.addEventListener("click", () => {
    if (lastBatchId) window.location.href = `/api/story6/export/${lastBatchId}?format=json`;
});
exportHtmlBtn.addEventListener("click", () => {
    if (lastBatchId) window.open(`/api/story6/export/${lastBatchId}?format=html`, "_blank");
});

// ============================================================================
// UI Mikro-Etkileşimleri ve Aksiyon Animasyonları (İçeriğe Dokunmadan)
// ============================================================================

function triggerAnimation(el, className) {
    if (!el) return;
    el.classList.remove(className);
    void el.offsetWidth;
    el.classList.add(className);
}

function setButtonLoading(btn, isLoading) {
    if (!btn) return;
    btn.disabled = isLoading;
    btn.classList.toggle("is-loading", isLoading);
}

function animateRows(container, selector = "tr", maxStagger = 18) {
    if (!container) return;
    const rows = container.querySelectorAll(selector);
    rows.forEach((row, idx) => {
        row.classList.remove("row-enter");
        row.style.animationDelay = `${Math.min(idx, maxStagger) * 22}ms`;
        void row.offsetWidth;
        row.classList.add("row-enter");
    });
}

// Buton ve sekme tıklamalarında dalga (ripple) geri bildirimi
document.addEventListener("pointerdown", (evt) => {
    const target = evt.target.closest(".btn:not(:disabled), .nav-item:not(.disabled)");
    if (!target) return;
    const rect = target.getBoundingClientRect();
    const size = Math.max(rect.width, rect.height) * 0.75;
    const ripple = document.createElement("span");
    ripple.className = "btn-ripple";
    ripple.style.width = `${size}px`;
    ripple.style.height = `${size}px`;
    ripple.style.left = `${evt.clientX - rect.left - size / 2}px`;
    ripple.style.top = `${evt.clientY - rect.top - size / 2}px`;
    target.appendChild(ripple);
    const cleanup = () => ripple.remove();
    ripple.addEventListener("animationend", cleanup, { once: true });
    setTimeout(cleanup, 650);
});

// KPI değerleri (US-3/4, US-5) güncellendiğinde görsel pop animasyonu uygula
const kpiTargets = [
    rlLineCov, rlBranchCov, rlTestCount, rlLift, rlTimeMs,
    mutScore, mutCompRate, mutExecTime, mutKilledRatio, mutEquivHints,
].filter(Boolean);

const kpiObserver = new MutationObserver((mutations) => {
    for (const m of mutations) {
        const el = m.target.nodeType === Node.TEXT_NODE ? m.target.parentElement : m.target;
        if (el && el.textContent && el.textContent !== "-") {
            triggerAnimation(el, "value-pop");
        }
    }
});

kpiTargets.forEach((el) =>
    kpiObserver.observe(el, { childList: true, characterData: true, subtree: true })
);

loadHumanEvalProblems();
