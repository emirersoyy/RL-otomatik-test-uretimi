const problemSelect = document.getElementById("problemSelect");
const codeEditor = document.getElementById("codeEditor");
const entryPointBadge = document.getElementById("entryPointBadge");
const graphTypeSelect = document.getElementById("graphTypeSelect");
const layoutSelect = document.getElementById("layoutSelect");
const buildGraphBtn = document.getElementById("buildGraphBtn");
const fitGraphBtn = document.getElementById("fitGraphBtn");
const jsonlUpload = document.getElementById("jsonlUpload");
const errorBanner = document.getElementById("errorBanner");
const inspectorText = document.getElementById("inspectorText");

const topbarTitle = document.getElementById("topbarTitle");
const topbarSubtitle = document.getElementById("topbarSubtitle");
const story1Panel = document.getElementById("story1-panel");
const story2Panel = document.getElementById("story2-panel");
const navItems = document.querySelectorAll(".nav-item");

const metricsProblemSelect = document.getElementById("metricsProblemSelect");
const metricsCodeEditor = document.getElementById("metricsCodeEditor");
const analyzeMetricsBtn = document.getElementById("analyzeMetricsBtn");
const metricsErrorBanner = document.getElementById("metricsErrorBanner");
const metricsCountBadge = document.getElementById("metricsCountBadge");
const metricsGrid = document.getElementById("metricsGrid");
const functionsTableBody = document.getElementById("functionsTableBody");

const statNodes = document.getElementById("statNodes");
const statEdges = document.getElementById("statEdges");
const statBranches = document.getElementById("statBranches");
const statComplexity = document.getElementById("statComplexity");
const statDepth = document.getElementById("statDepth");

let problems = [];
let cy = null;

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
    problems.forEach((p, idx) => {
        const opt = document.createElement("option");
        opt.value = p.task_id;
        opt.textContent = `${p.task_id} — ${p.entry_point}()`;
        if (idx === 0) opt.selected = true;
        problemSelect.appendChild(opt);
        metricsProblemSelect.appendChild(opt.cloneNode(true));
    });
    if (problems.length > 0) {
        selectProblem(problems[0]);
    }
}

function selectProblem(problem) {
    codeEditor.value = problem.full_code;
    metricsCodeEditor.value = problem.full_code;
    problemSelect.value = problem.task_id;
    metricsProblemSelect.value = problem.task_id;
    entryPointBadge.textContent = `def ${problem.entry_point}()`;
    buildGraph();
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
        showError(data.detail || "Dosya yüklenemedi.");
        return;
    }
    await loadHumanEvalProblems();
});

function getCategoryColor(category) {
    switch (category) {
        case "entry":
            return "#10b981";
        case "branch":
            return "#f59e0b";
        case "exit":
            return "#ef4444";
        case "op":
            return "#8b5cf6";
        default:
            return "#3b82f6";
    }
}

function getEdgeColor(edgeType) {
    switch (edgeType) {
        case "true":
            return "#10b981";
        case "false":
            return "#ef4444";
        case "loop":
            return "#f59e0b";
        case "exit":
            return "#94a3b8";
        default:
            return "#64748b";
    }
}

function renderCytoscape(graphData) {
    const elements = [
        ...graphData.nodes.map((n) => ({
            data: {
                id: n.id,
                label: n.label,
                node_type: n.node_type,
                lineno: n.lineno,
                code_snippet: n.code_snippet,
                color: getCategoryColor(n.category),
            },
        })),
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
        style: [
            {
                selector: "node",
                style: {
                    "background-color": "data(color)",
                    label: "data(label)",
                    color: "#f8fafc",
                    "font-size": "11px",
                    "text-valign": "center",
                    "text-halign": "center",
                    "text-wrap": "wrap",
                    "text-max-width": "130px",
                    width: "label",
                    height: "label",
                    padding: "10px",
                    shape: "round-rectangle",
                    "border-width": 1,
                    "border-color": "#0f172a",
                },
            },
            {
                selector: "node:selected",
                style: {
                    "border-width": 3,
                    "border-color": "#ffffff",
                },
            },
            {
                selector: "edge",
                style: {
                    width: 2,
                    "line-color": "data(color)",
                    "target-arrow-color": "data(color)",
                    "target-arrow-shape": "triangle",
                    "curve-style": "bezier",
                    label: "data(label)",
                    "font-size": "10px",
                    color: "#cbd5e1",
                    "text-background-color": "#0b1220",
                    "text-background-opacity": 0.85,
                    "text-background-padding": "2px",
                },
            },
        ],
        layout: {
            name: layoutName,
            directed: true,
            padding: 24,
            spacingFactor: 1.25,
        },
    });

    cy.on("tap", "node", (evt) => {
        const d = evt.target.data();
        const lineInfo = d.lineno ? `Satır ${d.lineno}` : "Satır yok";
        const snippet = d.code_snippet ? ` | Kod: ${d.code_snippet}` : "";
        inspectorText.textContent = `[${d.node_type}] ${d.label} (${lineInfo})${snippet}`;
    });
}

async function buildGraph() {
    clearError();
    const code = codeEditor.value;
    const graphType = graphTypeSelect.value;

    const res = await fetch("/api/story1/graph", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code, graph_type: graphType }),
    });
    const data = await res.json();
    if (!res.ok) {
        showError(data.detail || "Graph oluşturulurken hata oluştu.");
        return;
    }

    statNodes.textContent = data.stats.node_count;
    statEdges.textContent = data.stats.edge_count;
    statBranches.textContent = data.stats.branch_count;
    statComplexity.textContent = data.stats.cyclomatic_complexity_est;
    statDepth.textContent = data.stats.max_depth;

    renderCytoscape(data);
}

buildGraphBtn.addEventListener("click", buildGraph);
graphTypeSelect.addEventListener("change", buildGraph);
layoutSelect.addEventListener("change", () => {
    if (cy) {
        cy.layout({ name: layoutSelect.value, directed: true, padding: 24, spacingFactor: 1.25 }).run();
    }
});
fitGraphBtn.addEventListener("click", () => {
    if (cy) cy.fit(undefined, 24);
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
};

navItems.forEach((btn) => {
    btn.addEventListener("click", () => {
        if (btn.classList.contains("disabled")) return;
        const tab = btn.dataset.tab;
        navItems.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");

        story1Panel.classList.toggle("hidden", tab !== "story1");
        story2Panel.classList.toggle("hidden", tab !== "story2");

        if (TAB_META[tab]) {
            topbarTitle.textContent = TAB_META[tab].title;
            topbarSubtitle.textContent = TAB_META[tab].subtitle;
        }
        if (tab === "story2") {
            if (!metricsCodeEditor.value.trim() && codeEditor.value.trim()) {
                metricsCodeEditor.value = codeEditor.value;
            }
            analyzeMetrics();
        }
    });
});

async function analyzeMetrics() {
    metricsErrorBanner.classList.add("hidden");
    const code = metricsCodeEditor.value;

    const res = await fetch("/api/story2/metrics", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code }),
    });
    const data = await res.json();
    if (!res.ok) {
        metricsErrorBanner.textContent = data.detail || "Metrik hesaplanamadı.";
        metricsErrorBanner.classList.remove("hidden");
        return;
    }

    metricsCountBadge.textContent = `${data.total_metrics_count} Metrik`;
    metricsGrid.innerHTML = "";
    data.metrics.forEach((m) => {
        const card = document.createElement("div");
        card.className = "metric-card";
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
    }
}

analyzeMetricsBtn.addEventListener("click", analyzeMetrics);

loadHumanEvalProblems();
