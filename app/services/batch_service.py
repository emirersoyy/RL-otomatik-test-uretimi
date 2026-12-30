"""US-6 (K2-5) Data-Leakage-Free 3 Aşamalı Toplu Test & Raporlama Servisi."""

from __future__ import annotations

import csv
import html
import io
import json
import threading
import time
import uuid
from typing import Any, Dict, List, Literal, Optional, Tuple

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
    CALIBRATION_DATASET = "TestGenEvalLite"
    # (kapsama ödülü ağırlığı, dal yaklaşma bonusu ağırlığı, başlangıç epsilon) aday ızgarası;
    # ilk satır varsayılan yapılandırmadır
    CALIBRATION_GRID: Tuple[Tuple[float, float, float], ...] = (
        (1.0, 0.25, 0.9),
        (1.0, 0.0, 0.9),
        (1.0, 1.0, 0.9),
        (2.0, 0.25, 0.9),
        (1.0, 0.25, 0.5),
        (1.0, 1.0, 0.5),
        (2.0, 0.25, 0.5),
    )
    MAX_CALIBRATION_PROBLEMS = 12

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
        cal_params: Dict[str, Any],
    ) -> BatchProblemResult:
        rl_req = RLCoverageRequest(
            code=problem.full_code,
            entry_point=problem.entry_point,
            episodes=request.episodes,
            profile=request.profile,
            calibration_source="TestGenEvalLite",
            reward_coverage_weight=cal_params["reward_coverage_weight"],
            reward_approach_weight=cal_params["reward_approach_weight"],
            epsilon_start=cal_params["epsilon_start"],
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
        # Üretilen testlerin derlenme oranı: nihai doğrulama koşumundaki test bazlı sonuçlardan
        rep_ = rl_resp.coverage_report
        test_comp_rate = (
            round(((rep_.tests_run - rep_.tests_compile_errors) / rep_.tests_run) * 100.0, 2)
            if rep_.tests_run
            else 0.0
        )
        if request.include_mutation:
            mut_req = MutationRequest(
                code=problem.full_code,
                test_code=rl_resp.pytest_suite_code or None,
                max_mutants=request.max_mutants,
                profile=request.profile,
            )
            mut_resp = self._mutation.analyze(mut_req)
            mutation_score = mut_resp.mutation_score
            if mut_resp.total_tests_count:
                test_comp_rate = mut_resp.compilation_rate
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
            test_compilation_rate=test_comp_rate,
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
        avg_tcomp = round(sum(r.test_compilation_rate for r in compiled) / denom, 2) if comp_count else 0.0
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
            avg_test_compilation_rate=avg_tcomp,
            avg_mutation_score=avg_mut,
            total_execution_time_ms=total_ms,
        )

    def _calibrate_reward_weights(
        self,
        plan: List[Tuple[str, PhaseType, List[DatasetProblem]]],
        request: BatchRunRequest,
        job_id: Optional[str],
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """Aşama 1: RL ödül ağırlıklarını YALNIZCA TestGenEvalLite üzerinde ızgara aramasıyla seçer.

        Her aday (kapsama ağırlığı, yaklaşma ağırlığı, başlangıç epsilon) üçlüsü Lite problemlerinde
        mutasyonsuz koşturulur; en yüksek ortalama (satır + dal) kapsamayı veren, eşitlikte öğrenme
        eğrisi alanı (AUC) daha büyük olan, yani kapsamaya daha hızlı ulaşan aday seçilir ve sonraki aşamalar (TestGenEval, HumanEval, Small67)
        için kilitlenir. Diğer veri setleri bu seçime hiçbir şekilde katılmaz (data leakage yok).
        """
        fast = request.profile == "fast_batch"
        params: Dict[str, Any] = {
            "reward_coverage_weight": self.CALIBRATION_GRID[0][0],
            "reward_approach_weight": self.CALIBRATION_GRID[0][1],
            "epsilon_start": self.CALIBRATION_GRID[0][2],
            "calibrated": False,
            "calibration_dataset": self.CALIBRATION_DATASET,
            "calibration_problem_count": 0,
            "locked_episodes": float(min(request.episodes, 20) if fast else request.episodes),
            "locked_max_mutants": float(min(request.max_mutants, 12) if fast else request.max_mutants),
        }
        lite = next((probs for name, _, probs in plan if name == self.CALIBRATION_DATASET), [])
        problems = lite[: self.MAX_CALIBRATION_PROBLEMS]
        if not problems:
            params["note"] = (
                "TestGenEvalLite seçilmediği için kalibrasyon atlandı; varsayılan ödül ağırlıkları kullanıldı."
            )
            return params, []

        trials: List[Dict[str, Any]] = []
        for cov_w, app_w, eps0 in self.CALIBRATION_GRID:
            if job_id:
                with self._lock:
                    job = self._jobs[job_id]
                    job.current_dataset = f"{self.CALIBRATION_DATASET} (kalibrasyon)"
                    job.current_task_id = f"deneme: kapsama={cov_w}, yaklaşma={app_w}, epsilon={eps0}"
            lines: List[float] = []
            branches: List[float] = []
            saturation: List[float] = []
            aucs: List[float] = []
            for prob in problems:
                resp = self._rl.generate_tests_and_coverage(
                    RLCoverageRequest(
                        code=prob.full_code,
                        entry_point=prob.entry_point,
                        episodes=request.episodes,
                        profile=request.profile,
                        calibration_source=self.CALIBRATION_DATASET,
                        reward_coverage_weight=cov_w,
                        reward_approach_weight=app_w,
                        epsilon_start=eps0,
                    )
                )
                if not resp.compilation_ok:
                    continue
                lines.append(resp.cover_rate)
                branches.append(resp.branch_cover_rate)
                saturation.append(float(resp.estimation.rl_saturation_episode) if resp.estimation else 0.0)
                hist = resp.episode_history
                aucs.append(
                    sum((pt.line_coverage_pct + pt.branch_coverage_pct) / 2.0 for pt in hist) / len(hist)
                    if hist
                    else 0.0
                )
            count = max(1, len(lines))
            trials.append(
                {
                    "reward_coverage_weight": cov_w,
                    "reward_approach_weight": app_w,
                    "epsilon_start": eps0,
                    "avg_line_cover_rate": round(sum(lines) / count, 2),
                    "avg_branch_cover_rate": round(sum(branches) / count, 2),
                    "avg_saturation_episode": round(sum(saturation) / count, 2),
                    "avg_learning_curve_auc": round(sum(aucs) / count, 2),
                    "selected": False,
                }
            )

        best = max(
            trials,
            key=lambda t: (t["avg_line_cover_rate"] + t["avg_branch_cover_rate"], t["avg_learning_curve_auc"]),
        )
        best["selected"] = True
        params.update(
            {
                "reward_coverage_weight": best["reward_coverage_weight"],
                "reward_approach_weight": best["reward_approach_weight"],
                "epsilon_start": best["epsilon_start"],
                "calibrated": True,
                "calibration_problem_count": len(problems),
            }
        )
        return params, trials

    def run_batch(
        self,
        request: BatchRunRequest,
        job_id: Optional[str] = None,
    ) -> BatchRunResponse:
        """3 aşamalı data-leakage-free toplu değerlendirmeyi çalıştırır."""
        start_ns = time.perf_counter_ns()
        plan = self._collect_plan(request)
        total_items = sum(len(probs) for _, _, probs in plan)

        cal_params, cal_trials = self._calibrate_reward_weights(plan, request, job_id)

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

            # Aşama 1 sonucu: kilitlenen ağırlıklarla TestGenEvalLite üzerindeki ortalama kapsama
            if ds_name == self.CALIBRATION_DATASET and ds_results:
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
            calibration_trials=cal_trials,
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
            "test_compilation_rate",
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
                r.test_compilation_rate,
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
            f"<td>{s.avg_test_count}</td><td>%{s.avg_test_compilation_rate}</td><td>%{s.avg_mutation_score}</td>"
            f"<td>{s.total_execution_time_ms} ms</td></tr>"
            for s in batch.summaries
        )
        cal = batch.calibration_params
        trial_rows = "".join(
            f"<tr{' class=\"sel\"' if t.get('selected') else ''}><td>{t['reward_coverage_weight']}</td>"
            f"<td>{t['reward_approach_weight']}</td><td>{t['epsilon_start']}</td><td>%{t['avg_line_cover_rate']}</td>"
            f"<td>%{t['avg_branch_cover_rate']}</td><td>{t['avg_learning_curve_auc']}</td>"
            f"<td>{'Seçildi' if t.get('selected') else ''}</td></tr>"
            for t in batch.calibration_trials
        )
        if trial_rows:
            calibration_html = (
                f"<h2>Aşama 1 — Ödül Ağırlığı Kalibrasyonu ({html.escape(str(cal.get('calibration_dataset', '')))}, "
                f"{cal.get('calibration_problem_count', 0)} problem)</h2>"
                "<table><thead><tr><th>Kapsama Ağırlığı</th><th>Yaklaşma Ağırlığı</th><th>Başlangıç ε</th><th>Ort. Line %</th>"
                "<th>Ort. Branch %</th><th>Öğrenme Eğrisi AUC</th><th>Karar</th></tr></thead>"
                f"<tbody>{trial_rows}</tbody></table>"
            )
        else:
            calibration_html = f"<p class=\"meta\">{html.escape(str(cal.get('note', 'Kalibrasyon yapılmadı.')))}</p>"
        detail_rows = "".join(
            f"<tr><td>{html.escape(r.dataset)}</td><td>{html.escape(r.task_id)}</td>"
            f"<td><code>{html.escape(r.entry_point)}()</code></td>"
            f"<td>{'OK' if r.compilation_ok else 'HATA'}</td>"
            f"<td>%{r.line_cover_rate}</td><td>%{r.branch_cover_rate}</td>"
            f"<td>{r.test_count}</td><td>%{r.test_compilation_rate}</td><td>%{r.mutation_score}</td>"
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
  tr.sel td {{ background: #dcfce7; font-weight: 600; }}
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
  {calibration_html}
  <h2>Veri Seti Bazlı Özet Karşılaştırma</h2>
  <table>
    <thead><tr><th>Veri Seti</th><th>Aşama</th><th>Kaynak Derlenme</th><th>Ort. Line %</th><th>Ort. Branch %</th><th>Ort. Test</th><th>Test Derlenme %</th><th>Ort. Mutation %</th><th>Toplam Süre</th></tr></thead>
    <tbody>{summary_rows}</tbody>
  </table>
  <h2>Problem Bazlı Detay Sonuçları</h2>
  <table>
    <thead><tr><th>Veri Seti</th><th>Task ID</th><th>Fonksiyon</th><th>Derlenme</th><th>Line %</th><th>Branch %</th><th>Test</th><th>Test Derlenme %</th><th>Mutation %</th><th>Süre</th></tr></thead>
    <tbody>{detail_rows}</tbody>
  </table>
</body>
</html>"""
