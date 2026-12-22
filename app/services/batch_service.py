"""US-6 (K2-5) Data-Leakage-Free 3 Aşamalı Toplu Test & Raporlama Servisi."""

from __future__ import annotations

import csv
import html
import io
import json
import threading
import time
import uuid
from typing import Dict, List, Literal, Optional, Tuple

from app.models.schemas import (
    BatchJobStatus,
    BatchProblemResult,
    BatchRunRequest,
    BatchRunResponse,
    DatasetBatchSummary,
    DatasetProblem,
    MutationRequest,
    RLCoverageRequest,
)
from app.repositories.dataset_repository import DatasetRepository
from app.services.mutation_service import MutationService
from app.services.rl_agent_service import RLAgentService

PhaseType = Literal["calibration", "main_experiment", "external_test"]


class BatchService:
    """4 veri seti üzerinde data-leakage olmadan toplu test ve raporlama yapan servis."""

    PHASE_ORDER: Dict[str, Tuple[int, PhaseType]] = {
        "TestGenEvalLite": (1, "calibration"),
        "TestGenEval": (2, "main_experiment"),
        "HumanEval": (3, "external_test"),
        "67_Phython_Code_Small": (4, "external_test"),
    }

    def __init__(
        self,
        dataset_repo: Optional[DatasetRepository] = None,
        rl_service: Optional[RLAgentService] = None,
        mutation_service: Optional[MutationService] = None,
    ) -> None:
        self._repo = dataset_repo or DatasetRepository()
        self._rl = rl_service or RLAgentService()
        self._mutation = mutation_service or MutationService()
        self._batches: Dict[str, BatchRunResponse] = {}
        self._jobs: Dict[str, BatchJobStatus] = {}
        self._lock = threading.Lock()

    def _ordered_datasets(self, requested: List[str]) -> List[str]:
        unique = list(dict.fromkeys(requested))
        return sorted(unique, key=lambda d: self.PHASE_ORDER.get(d, (99, "external_test"))[0])

    def _phase_for(self, dataset_name: str) -> PhaseType:
        return self.PHASE_ORDER.get(dataset_name, (99, "external_test"))[1]

    def _collect_plan(self, request: BatchRunRequest) -> List[Tuple[str, PhaseType, List[DatasetProblem]]]:
        plan: List[Tuple[str, PhaseType, List[DatasetProblem]]] = []
        for ds_name in self._ordered_datasets(request.datasets):
            items = self._repo.list_problems(ds_name)[: request.limit_per_dataset]
            if items:
                plan.append((ds_name, self._phase_for(ds_name), items))
        return plan

    def _evaluate_problem(
        self,
        problem: DatasetProblem,
        phase: PhaseType,
        request: BatchRunRequest,
        cal_params: Dict[str, float],
    ) -> BatchProblemResult:
        rl_req = RLCoverageRequest(
            code=problem.full_code,
            entry_point=problem.entry_point,
            episodes=request.episodes,
            profile=request.profile,
            calibration_source="TestGenEvalLite",
            reward_coverage_weight=cal_params["reward_coverage_weight"],
            reward_approach_weight=cal_params["reward_approach_weight"],
        )
        rl_resp = self._rl.generate_tests_and_coverage(rl_req)

        if not rl_resp.compilation_ok:
            return BatchProblemResult(
                dataset=problem.dataset,
                phase=phase,
                task_id=problem.task_id,
                entry_point=problem.entry_point,
                compilation_ok=False,
                execution_time_ms=rl_resp.generation_time_ms,
                error=rl_resp.syntax_error or "Derleme hatası",
            )

        mutation_score = 0.0
        total_ms = rl_resp.generation_time_ms
        if request.include_mutation:
            mut_req = MutationRequest(
                code=problem.full_code,
                test_code=rl_resp.pytest_suite_code or None,
                max_mutants=request.max_mutants,
                profile=request.profile,
            )
            mut_resp = self._mutation.analyze(mut_req)
            mutation_score = mut_resp.mutation_score
            total_ms = round(total_ms + mut_resp.total_analysis_time_ms, 2)

        return BatchProblemResult(
            dataset=problem.dataset,
            phase=phase,
            task_id=problem.task_id,
            entry_point=problem.entry_point,
            compilation_ok=True,
            line_cover_rate=rl_resp.cover_rate,
            branch_cover_rate=rl_resp.branch_cover_rate,
            test_count=rl_resp.test_count,
            mutation_score=mutation_score,
            execution_time_ms=round(total_ms, 2),
        )

    def _build_summary(
        self,
        dataset_name: str,
        phase: PhaseType,
        items: List[BatchProblemResult],
    ) -> DatasetBatchSummary:
        total = len(items)
        compiled = [r for r in items if r.compilation_ok]
        comp_count = len(compiled)
        comp_rate = round((comp_count / total) * 100.0, 2) if total else 0.0

        denom = max(1, comp_count)
        avg_line = round(sum(r.line_cover_rate for r in compiled) / denom, 2) if comp_count else 0.0
        avg_branch = round(sum(r.branch_cover_rate for r in compiled) / denom, 2) if comp_count else 0.0
        avg_tests = round(sum(r.test_count for r in compiled) / denom, 2) if comp_count else 0.0
        avg_mut = round(sum(r.mutation_score for r in compiled) / denom, 2) if comp_count else 0.0
        total_ms = round(sum(r.execution_time_ms for r in items), 2)

        return DatasetBatchSummary(
            dataset=dataset_name,
            role=self._repo.DATASET_ROLES.get(dataset_name, "Özel Veri Seti"),
            phase=phase,
            total_problems=total,
            compiled_count=comp_count,
            compilation_rate=comp_rate,
            avg_line_cover_rate=avg_line,
            avg_branch_cover_rate=avg_branch,
            avg_test_count=avg_tests,
            avg_mutation_score=avg_mut,
            total_execution_time_ms=total_ms,
        )

    def run_batch(
        self,
        request: BatchRunRequest,
        job_id: Optional[str] = None,
    ) -> BatchRunResponse:
        """3 aşamalı data-leakage-free toplu değerlendirmeyi çalıştırır."""
        start_ns = time.perf_counter_ns()
        plan = self._collect_plan(request)
        total_items = sum(len(probs) for _, _, probs in plan)

        cal_params: Dict[str, float] = {
            "reward_coverage_weight": 1.0,
            "reward_approach_weight": 0.25,
            "locked_episodes": float(min(request.episodes, 20) if request.profile == "fast_batch" else request.episodes),
            "locked_max_mutants": float(min(request.max_mutants, 12) if request.profile == "fast_batch" else request.max_mutants),
        }

        all_results: List[BatchProblemResult] = []
        summaries: List[DatasetBatchSummary] = []
        completed = 0

        for ds_name, phase, problems in plan:
            ds_results: List[BatchProblemResult] = []
            for prob in problems:
                if job_id:
                    with self._lock:
                        job = self._jobs[job_id]
                        job.current_dataset = ds_name
                        job.current_task_id = prob.task_id

                res = self._evaluate_problem(prob, phase, request, cal_params)
                ds_results.append(res)
                all_results.append(res)
                completed += 1

                if job_id:
                    with self._lock:
                        job = self._jobs[job_id]
                        job.completed_items = completed
                        job.progress_pct = round((completed / max(1, total_items)) * 100.0, 1)

            # Aşama 1 (TestGenEvalLite) tamamlandığında kalibrasyon katsayıları kilitlenir
            if ds_name == "TestGenEvalLite" and ds_results:
                compiled_cal = [r for r in ds_results if r.compilation_ok]
                if compiled_cal:
                    avg_cov = sum(r.line_cover_rate for r in compiled_cal) / len(compiled_cal)
                    cal_params["calibration_avg_coverage"] = round(avg_cov, 2)

            summaries.append(self._build_summary(ds_name, phase, ds_results))

        batch_id = uuid.uuid4().hex[:10]
        response = BatchRunResponse(
            batch_id=batch_id,
            protocol="3-Aşamalı Data-Leakage-Free (1: TestGenEvalLite Kalibrasyon → 2: TestGenEval Ana Deney → 3: HumanEval & Small67 Dış Test)",
            calibration_params=cal_params,
            summaries=summaries,
            results=all_results,
            total_duration_ms=round((time.perf_counter_ns() - start_ns) / 1_000_000, 2),
        )
        with self._lock:
            self._batches[batch_id] = response
        return response

    def start_async_batch(self, request: BatchRunRequest) -> BatchJobStatus:
        """Arka planda toplu test başlatır ve ilerleme takibi için job döndürür."""
        plan = self._collect_plan(request)
        total_items = sum(len(probs) for _, _, probs in plan)
        job_id = uuid.uuid4().hex[:10]
        status = BatchJobStatus(
            job_id=job_id,
            status="running",
            completed_items=0,
            total_items=total_items,
            progress_pct=0.0,
        )
        with self._lock:
            self._jobs[job_id] = status

        def worker() -> None:
            try:
                result = self.run_batch(request, job_id=job_id)
                with self._lock:
                    job = self._jobs[job_id]
                    job.status = "completed"
                    job.progress_pct = 100.0
                    job.result = result
            except Exception as exc:  # pragma: no cover - savunma amaçlı
                with self._lock:
                    job = self._jobs[job_id]
                    job.status = "failed"
                    job.error = str(exc)

        threading.Thread(target=worker, daemon=True).start()
        return status

    def get_job(self, job_id: str) -> Optional[BatchJobStatus]:
        with self._lock:
            return self._jobs.get(job_id)

    def get_batch(self, batch_id: str) -> Optional[BatchRunResponse]:
        with self._lock:
            return self._batches.get(batch_id)

    def export_csv(self, batch_id: str) -> Optional[str]:
        batch = self.get_batch(batch_id)
        if not batch:
            return None
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "dataset",
            "phase",
            "task_id",
            "entry_point",
            "compilation_ok",
            "line_cover_rate",
            "branch_cover_rate",
            "test_count",
            "mutation_score",
            "execution_time_ms",
            "error",
        ])
        for r in batch.results:
            writer.writerow([
                r.dataset,
                r.phase,
                r.task_id,
                r.entry_point,
                r.compilation_ok,
                r.line_cover_rate,
                r.branch_cover_rate,
                r.test_count,
                r.mutation_score,
                r.execution_time_ms,
                r.error or "",
            ])
        return buf.getvalue()

    def export_json(self, batch_id: str) -> Optional[str]:
        batch = self.get_batch(batch_id)
        if not batch:
            return None
        return json.dumps(batch.model_dump(), ensure_ascii=False, indent=2)

    def export_html(self, batch_id: str) -> Optional[str]:
        batch = self.get_batch(batch_id)
        if not batch:
            return None

        summary_rows = "".join(
            f"<tr><td>{html.escape(s.dataset)}</td><td>{html.escape(s.phase)}</td>"
            f"<td>{s.compiled_count}/{s.total_problems} (%{s.compilation_rate})</td>"
            f"<td>%{s.avg_line_cover_rate}</td><td>%{s.avg_branch_cover_rate}</td>"
            f"<td>{s.avg_test_count}</td><td>%{s.avg_mutation_score}</td>"
            f"<td>{s.total_execution_time_ms} ms</td></tr>"
            for s in batch.summaries
        )
        detail_rows = "".join(
            f"<tr><td>{html.escape(r.dataset)}</td><td>{html.escape(r.task_id)}</td>"
            f"<td><code>{html.escape(r.entry_point)}()</code></td>"
            f"<td>{'OK' if r.compilation_ok else 'HATA'}</td>"
            f"<td>%{r.line_cover_rate}</td><td>%{r.branch_cover_rate}</td>"
            f"<td>{r.test_count}</td><td>%{r.mutation_score}</td>"
            f"<td>{r.execution_time_ms} ms</td></tr>"
            for r in batch.results
        )

        return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<title>US-6 Toplu Test Raporu ({html.escape(batch.batch_id)})</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; margin: 28px; color: #0f172a; }}
  h1, h2 {{ margin-bottom: 8px; }}
  .meta {{ color: #475569; font-size: 13px; margin-bottom: 18px; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 24px; font-size: 12.5px; table-layout: fixed; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 7px 8px; text-align: left; word-break: break-word; overflow-wrap: anywhere; }}
  th {{ background: #f1f5f9; }}
  @page {{ size: A4 landscape; margin: 10mm; }}
  @media print {{
    body {{ margin: 0; }}
    .no-print {{ display: none; }}
    table {{ font-size: 10.5px; }}
    th, td {{ padding: 5px 6px; }}
  }}
</style>
</head>
<body>
  <button class="no-print" onclick="window.print()" style="padding:8px 14px;margin-bottom:14px;cursor:pointer;">Yazdır / PDF Kaydet</button>
  <h1>RL Otomatik TestCase — US-6 Toplu Test Raporu</h1>
  <div class="meta"><strong>Rapor ID:</strong> {html.escape(batch.batch_id)} | <strong>Protokol:</strong> {html.escape(batch.protocol)} | <strong>Toplam Süre:</strong> {batch.total_duration_ms} ms</div>
  <h2>Veri Seti Bazlı Özet Karşılaştırma</h2>
  <table>
    <thead><tr><th>Veri Seti</th><th>Aşama</th><th>Derlenme</th><th>Ort. Line %</th><th>Ort. Branch %</th><th>Ort. Test</th><th>Ort. Mutation %</th><th>Toplam Süre</th></tr></thead>
    <tbody>{summary_rows}</tbody>
  </table>
  <h2>Problem Bazlı Detay Sonuçları</h2>
  <table>
    <thead><tr><th>Veri Seti</th><th>Task ID</th><th>Fonksiyon</th><th>Derlenme</th><th>Line %</th><th>Branch %</th><th>Test</th><th>Mutation %</th><th>Süre</th></tr></thead>
    <tbody>{detail_rows}</tbody>
  </table>
</body>
</html>"""
