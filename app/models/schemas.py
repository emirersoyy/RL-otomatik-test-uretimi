"""Pydantic şemaları (N-Katmanlı Mimari - Model Katmanı)."""

from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field


class HumanEvalProblem(BaseModel):
    """Tek bir HumanEval problemi."""

    task_id: str
    entry_point: str
    prompt: str
    canonical_solution: str
    test: str
    full_code: str = ""


class GraphRequest(BaseModel):
    """Graph oluşturma isteği."""

    code: str = Field(..., min_length=1, description="Analiz edilecek Python kaynak kodu")
    graph_type: Literal["cfg", "ast", "call"] = Field(
        default="cfg",
        description="Graph tipi: cfg (Kontrol Akış), ast (Sözdizimi Ağacı) veya call (Çağrı Grafiği)",
    )


class DatasetProblem(BaseModel):
    """4 veri setinden (HumanEval, Small67, TestGenEvalLite, TestGenEval) tekil problem."""

    dataset: str
    task_id: str
    entry_point: str
    full_code: str
    test: str = ""
    source_row: Optional[int] = None


class DatasetSummary(BaseModel):
    """Veri seti özet bilgisi."""

    name: str
    role: str
    count: int


class GraphNode(BaseModel):
    """Graph düğümü."""

    id: str
    label: str
    node_type: str
    lineno: Optional[int] = None
    code_snippet: str = ""
    category: str = "statement"


class GraphEdge(BaseModel):
    """Graph kenarı."""

    id: str
    source: str
    target: str
    label: str = ""
    edge_type: str = "normal"


class GraphStats(BaseModel):
    """NetworkX ile hesaplanan temel graph istatistikleri."""

    node_count: int
    edge_count: int
    cyclomatic_complexity_est: int
    max_depth: int
    branch_count: int


class GraphResponse(BaseModel):
    """Graph oluşturma yanıtı."""

    graph_type: str
    nodes: List[GraphNode]
    edges: List[GraphEdge]
    stats: GraphStats


class MetricsRequest(BaseModel):
    """Kod metrikleri hesaplama isteği."""

    code: str = Field(..., min_length=1, description="Metrikleri hesaplanacak Python kodu")


class MetricItem(BaseModel):
    """Tek bir kod metriği."""

    key: str
    name: str
    value: Union[int, float, str]
    category: str
    description: str


class FunctionComplexityItem(BaseModel):
    """Fonksiyon bazlı cyclomatic complexity bilgisi."""

    name: str
    lineno: int
    complexity: int
    rank: str


class MetricsResponse(BaseModel):
    """Kod metrikleri analiz yanıtı."""

    total_metrics_count: int
    metrics: List[MetricItem]
    functions: List[FunctionComplexityItem]


# ============================================================================
# US-3, US-4, Opsiyonel Tahminleme (K1-3) ve US-5 (Mutasyon) DTO Şemaları
# ============================================================================


class ExecutionResult(BaseModel):
    """Sandbox alt sürecinde tek bir kod/test koşumunun izole sonucu."""

    ok: bool
    timed_out: bool = False
    syntax_error: Optional[str] = None
    exception_type: Optional[str] = None
    exception_msg: Optional[str] = None
    return_value_repr: Optional[str] = None
    stdout_text: str = ""
    executed_lines: List[int] = Field(default_factory=list)
    executed_branches: List[str] = Field(default_factory=list)
    branch_distances: List[float] = Field(default_factory=list)
    duration_ms: float = 0.0


class LineCoverageItem(BaseModel):
    """Satır bazlı kapsama durumu (Yeşil/Sarı/Kırmızı kod görünümü için)."""

    lineno: int
    code: str
    status: Literal["covered", "partial", "missed", "non_executable"]
    hit_count: int = 0


class FunctionCoverageItem(BaseModel):
    """Emma / ReSharper stili fonksiyon bazlı kapsama özeti."""

    name: str
    start_line: int
    end_line: int
    executable_lines: int
    covered_lines: int
    line_coverage_pct: float
    total_branches: int = 0
    covered_branches: int = 0
    branch_coverage_pct: float = 100.0


class UnitTestResult(BaseModel):
    """Tek bir testin koşum sonucu (pytest fonksiyonu, sınıf metodu veya parametrize satırı)."""

    name: str
    status: Literal["passed", "failed", "error", "compile_error", "skipped"]
    message: str = ""


class CoverageReport(BaseModel):
    """Kaynak kod ve test koşumu sonucunda üretilen detaylı kapsama raporu."""

    compilation_ok: bool
    syntax_error: Optional[str] = None
    timed_out: bool = False
    runtime_error: Optional[str] = None
    line_cover_rate: float = 0.0
    branch_cover_rate: float = 0.0
    covered_lines_count: int = 0
    executable_lines_count: int = 0
    covered_branches_count: int = 0
    total_branches_count: int = 0
    execution_time_ms: float = 0.0
    tests_run: int = 0
    tests_passed: int = 0
    tests_failed: int = 0
    tests_errors: int = 0
    tests_compile_errors: int = 0
    tests_skipped: int = 0
    test_results: List[UnitTestResult] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    lines: List[LineCoverageItem] = Field(default_factory=list)
    functions: List[FunctionCoverageItem] = Field(default_factory=list)


class ManualCoverageRequest(BaseModel):
    """Kullanıcının kendi kodu ve kendi test kodunu birlikte değerlendirme isteği."""

    code: str = Field(..., min_length=1, description="Test edilecek Python kaynak kodu")
    test_code: str = Field(default="", description="Pytest veya assert tabanlı test kodu")
    timeout_sec: float = Field(default=1.0, gt=0.05, le=5.0)


class GeneratedTestCase(BaseModel):
    """RL ajanı tarafından keşfedilen ve budamadan geçen tek bir pytest testi."""

    name: str
    args_repr: List[str] = Field(default_factory=list)
    oracle_type: Literal["return", "stdout", "both", "smoke", "raises"] = "return"
    target: str = ""
    expected_return_repr: Optional[str] = None
    expected_stdout: Optional[str] = None
    pytest_code: str
    covered_lines: List[int] = Field(default_factory=list)
    covered_branches: List[str] = Field(default_factory=list)
    action_used: str = ""


class EpisodePoint(BaseModel):
    """RL ajanının bölüm (episode) bazlı öğrenme eğrisi veri noktası."""

    episode: int
    total_reward: float
    line_coverage_pct: float
    branch_coverage_pct: float
    epsilon: float
    best_action: str = ""


class OptimalEstimationResult(BaseModel):
    """[K1-3 Opsiyonel] Kod metrikleri ve RL doygunluğuna dayalı hata ve optimum test tahmini."""

    estimated_bugs: float
    halstead_bugs_raw: float
    risk_level: Literal["Düşük", "Orta", "Yüksek", "Kritik"]
    risk_score: float
    optimal_test_count: int
    mccabe_independent_paths: int
    boundary_value_count: int
    rl_saturation_episode: int
    actual_generated_tests: int
    adequacy_ratio_pct: float
    explanation: str


class RLCoverageRequest(BaseModel):
    """Tabular Q-Learning RL test üretim ve Cover Rate analiz isteği."""

    code: str = Field(..., min_length=1, description="Test üretilecek Python kaynak kodu")
    entry_point: Optional[str] = Field(
        default=None,
        description="Hedef fonksiyon ya da Sinif.metot adı (boşsa koddaki tüm fonksiyon ve metotlar test edilir)",
    )
    episodes: int = Field(default=60, ge=5, le=500)
    steps_per_episode: int = Field(default=8, ge=1, le=50)
    alpha: float = Field(default=0.25, gt=0.0, le=1.0)
    gamma: float = Field(default=0.85, ge=0.0, le=1.0)
    epsilon_start: float = Field(default=0.9, ge=0.0, le=1.0)
    epsilon_decay: float = Field(default=0.94, gt=0.0, le=1.0)
    seed: int = Field(default=42)
    timeout_sec: float = Field(default=0.8, gt=0.05, le=5.0)
    profile: Literal["standard", "fast_batch"] = Field(
        default="standard",
        description="standard veya US-6 toplu koşum için fast_batch (episodes<=20)",
    )
    calibration_source: str = Field(
        default="TestGenEvalLite",
        description="RL ödül fonksiyonu kalibrasyon veri seti (data leakage önleme)",
    )
    reward_coverage_weight: float = Field(default=1.0, gt=0.0, le=10.0)
    reward_approach_weight: float = Field(default=0.25, ge=0.0, le=5.0)

    def effective_episodes(self) -> int:
        """fast_batch profilinde HTTP zaman aşımını önlemek için episode sayısını 20 ile sınırlar."""
        return min(self.episodes, 20) if self.profile == "fast_batch" else self.episodes


class RLCoverageResponse(BaseModel):
    """US-3 & US-4 RL tabanlı test üretimi, Cover Rate ve tahminleme yanıtı."""

    entry_point: str
    compilation_ok: bool
    syntax_error: Optional[str] = None
    cover_rate: float = 0.0
    branch_cover_rate: float = 0.0
    random_baseline_cover_rate: float = 0.0
    random_baseline_branch_rate: float = 0.0
    rl_coverage_lift: float = 0.0
    test_count: int = 0
    pytest_suite_code: str = ""
    test_cases: List[GeneratedTestCase] = Field(default_factory=list)
    episode_history: List[EpisodePoint] = Field(default_factory=list)
    coverage_report: CoverageReport
    estimation: Optional[OptimalEstimationResult] = None
    standalone_pytest_file: str = ""
    generation_time_ms: float = 0.0
    tested_targets: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class MutantResultItem(BaseModel):
    """Tek bir AST mutantının değerlendirme sonucu."""

    mutant_id: str
    operator: str
    lineno: int
    original_code: str
    mutated_code: str
    status: Literal["killed", "survived", "timeout", "invalid"]
    is_equivalent_hint: bool = False
    kill_reason: str = ""
    duration_ms: float = 0.0


class MutationRequest(BaseModel):
    """US-5 AST Mutasyon testi, süre ve derlenme oranı analiz isteği."""

    code: str = Field(..., min_length=1, description="Mutasyona uğratılacak Python kaynak kodu")
    test_code: Optional[str] = Field(
        default=None,
        description="Çalıştırılacak pytest kodu (boş bırakılırsa RL ajanı otomatik üretir)",
    )
    max_mutants: int = Field(default=30, ge=1, le=150)
    timeout_sec: float = Field(default=0.8, gt=0.05, le=5.0)
    profile: Literal["standard", "fast_batch"] = Field(
        default="standard",
        description="standard veya US-6 toplu koşum için fast_batch (max_mutants<=12)",
    )

    def effective_max_mutants(self) -> int:
        """fast_batch profilinde mutant sayısını 12 ile sınırlar."""
        return min(self.max_mutants, 12) if self.profile == "fast_batch" else self.max_mutants


class MutationResponse(BaseModel):
    """US-5 Mutation Score, Test Execution Time ve Compilation Rate yanıtı."""

    compilation_ok: bool
    syntax_error: Optional[str] = None
    compilation_rate: float = 0.0
    compiled_tests_count: int = 0
    total_tests_count: int = 0
    passed_tests_count: int = 0
    test_pass_rate: float = 0.0
    note: Optional[str] = None
    test_results: List[UnitTestResult] = Field(default_factory=list)
    mutation_score: float = 0.0
    total_mutants: int = 0
    killed_mutants: int = 0
    survived_mutants: int = 0
    timeout_mutants: int = 0
    equivalent_mutant_hints: int = 0
    test_execution_time_ms: float = 0.0
    total_analysis_time_ms: float = 0.0
    used_test_code: str = ""
    mutants: List[MutantResultItem] = Field(default_factory=list)


# ============================================================================
# US-6 (K2-5) Data-Leakage-Free Toplu Test & Raporlama DTO Şemaları
# ============================================================================


class BatchRunRequest(BaseModel):
    """US-6 3 aşamalı data-leakage-free toplu test isteği."""

    datasets: List[str] = Field(
        default_factory=lambda: [
            "TestGenEvalLite",
            "TestGenEval",
            "HumanEval",
            "67_Phython_Code_Small",
        ]
    )
    limit_per_dataset: int = Field(default=4, ge=1, le=200)
    profile: Literal["fast_batch", "standard"] = "fast_batch"
    episodes: int = Field(default=20, ge=5, le=200)
    max_mutants: int = Field(default=12, ge=1, le=100)
    include_mutation: bool = True


class BatchProblemResult(BaseModel):
    """Toplu testte tek bir problemin ölçüm sonucu."""

    dataset: str
    phase: Literal["calibration", "main_experiment", "external_test"]
    task_id: str
    entry_point: str
    compilation_ok: bool
    line_cover_rate: float = 0.0
    branch_cover_rate: float = 0.0
    test_count: int = 0
    test_compilation_rate: float = 0.0
    mutation_score: float = 0.0
    execution_time_ms: float = 0.0
    error: Optional[str] = None


class DatasetBatchSummary(BaseModel):
    """Veri seti bazlı özet karşılaştırma satırı."""

    dataset: str
    role: str
    phase: Literal["calibration", "main_experiment", "external_test"]
    total_problems: int
    compiled_count: int
    compilation_rate: float
    avg_line_cover_rate: float
    avg_branch_cover_rate: float
    avg_test_count: float
    avg_test_compilation_rate: float = 0.0
    avg_mutation_score: float
    total_execution_time_ms: float


class BatchRunResponse(BaseModel):
    """US-6 toplu test ve raporlama yanıtı."""

    batch_id: str
    protocol: str
    calibration_params: Dict[str, Any] = Field(default_factory=dict)
    calibration_trials: List[Dict[str, Any]] = Field(default_factory=list)
    summaries: List[DatasetBatchSummary] = Field(default_factory=list)
    results: List[BatchProblemResult] = Field(default_factory=list)
    total_duration_ms: float = 0.0


class BatchJobStatus(BaseModel):
    """Asenkron toplu test ilerleme durumu."""

    job_id: str
    status: Literal["running", "completed", "failed"]
    completed_items: int
    total_items: int
    progress_pct: float
    current_dataset: str = ""
    current_task_id: str = ""
    error: Optional[str] = None
    result: Optional[BatchRunResponse] = None

