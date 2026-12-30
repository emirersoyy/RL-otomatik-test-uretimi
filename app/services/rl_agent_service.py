"""LLM'siz Tabular Q-Learning Otomatik Test Üretim Motoru ve Tahminleme Modülü (K1-2 & K1-3).

Bu servis hiçbir Büyük Dil Modeli (LLM) kullanmadan;
1. ASTSignatureExtractor ile fonksiyon imzasını ve sınır değer sabitlerini çıkarır.
2. QLearningTestGenerator ile 8 aksiyonlu MDP üzerinde epsilon-greedy Tabular Q-Learning
   koşturarak satır/dal kapsamasını ve dal yaklaşma ödülünü (ApproachBonus) maksimize eder.
3. Hem dönüş değerini (return) hem konsol çıktısını (capsys stdout) doğrulayan budanmış
   (Test Suite Minimization) gerçek pytest birim testleri üretir.
4. [K1-3 Opsiyonel] Radon/AST kod metrikleri ve RL doygunluk (elbow) noktasından
   Tahmini Hata Sayısı ve Optimum Test Sayısı hesaplar.
"""

from __future__ import annotations

import ast
import builtins
import math
import random
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from radon.complexity import cc_visit
from radon.metrics import h_visit, mi_visit

from app.models.schemas import (
    CoverageReport,
    EpisodePoint,
    GeneratedTestCase,
    OptimalEstimationResult,
    RLCoverageRequest,
    RLCoverageResponse,
)
from app.services.coverage_service import CoverageService, FunctionStaticTarget, StaticCoverageTargets
from app.services.rl_input_synthesizer import (
    ACTION_NAMES,
    ASTSignatureExtractor,
    CandidateRecord,
    FunctionSignatureInfo,
    InputActionSynthesizer,
    ParamSpec,
)
from app.services.sandbox_runner import SandboxRunner

MAX_RL_TARGETS = 12
NON_ORACLE_EXCEPTIONS = frozenset(
    {
        "TimeoutError",
        "WorkerTerminatedError",
        "RecursionError",
        "MemoryError",
        "SystemExit",
        "KeyboardInterrupt",
        "SyntaxError",
        "EOFError",
    }
)

__all__ = [
    "ACTION_NAMES",
    "ASTSignatureExtractor",
    "CandidateRecord",
    "FunctionSignatureInfo",
    "ParamSpec",
    "QLearningTestGenerator",
    "RLAgentService",
]


class QLearningTestGenerator:
    """8 aksiyonlu MDP üzerinde Tabular Q-Learning ile otomatik test üreten çekirdek ajan."""

    def __init__(
        self,
        sandbox: Optional[SandboxRunner] = None,
        coverage_service: Optional[CoverageService] = None,
    ) -> None:
        self._sandbox = sandbox or SandboxRunner.get_shared()
        self._coverage = coverage_service or CoverageService(self._sandbox)
        self._extractor = ASTSignatureExtractor()

    def generate(self, request: RLCoverageRequest) -> RLCoverageResponse:
        start_ns = time.perf_counter_ns()
        code = request.code

        try:
            targets = self._coverage.extract_static_targets(code)
            sigs, warnings = self._resolve_targets(code, request.entry_point)
        except (SyntaxError, ValueError) as exc:
            err_msg = f"Satır {exc.lineno}: {exc.msg}" if isinstance(exc, SyntaxError) else str(exc)
            return RLCoverageResponse(
                entry_point=request.entry_point or "unknown",
                compilation_ok=False,
                syntax_error=err_msg,
                coverage_report=CoverageReport(compilation_ok=False, syntax_error=err_msg),
                generation_time_ms=round((time.perf_counter_ns() - start_ns) / 1_000_000, 2),
            )

        rl_result = self._run_targets(code, sigs, targets, request, use_q_learning=True)
        rnd_result = self._run_baseline_if_needed(code, sigs, targets, request, rl_result)

        selected_records = self._minimize_test_suite(rl_result["records"], targets)
        test_cases, pytest_code = self._build_pytest_suite(code, selected_records)
        final_report = self._verify_final_suite(code, pytest_code, targets, rl_result, request.timeout_sec)

        rl_line = final_report.line_cover_rate
        rl_branch = final_report.branch_cover_rate
        lift = round(max(rl_line - rnd_result["line_pct"], rl_branch - rnd_result["branch_pct"]), 2)

        estimation = self._compute_optimal_estimation(
            code=code,
            sigs=sigs,
            episode_history=rl_result["history"],
            branch_cover_rate=rl_branch,
            actual_test_count=len(test_cases),
        )
        target_names = [sg.entry_point for sg in sigs]
        label = ", ".join(target_names[:4]) + (f" (+{len(target_names) - 4})" if len(target_names) > 4 else "")
        standalone_file = (
            f"# RL TestCase Studio — Otomatik Üretilen Bağımsız Pytest Paketi ({label})\n\n"
            f"{code.strip()}\n\n\n{pytest_code.strip()}\n"
            if pytest_code.strip()
            else ""
        )
        warnings.extend(self._result_warnings(sigs, test_cases, final_report, rl_result))

        return RLCoverageResponse(
            entry_point=label,
            compilation_ok=True,
            cover_rate=rl_line,
            branch_cover_rate=rl_branch,
            random_baseline_cover_rate=rnd_result["line_pct"],
            random_baseline_branch_rate=rnd_result["branch_pct"],
            rl_coverage_lift=lift,
            test_count=len(test_cases),
            pytest_suite_code=pytest_code,
            test_cases=test_cases,
            episode_history=rl_result["history"],
            coverage_report=final_report,
            estimation=estimation,
            standalone_pytest_file=standalone_file,
            generation_time_ms=round((time.perf_counter_ns() - start_ns) / 1_000_000, 2),
            tested_targets=target_names,
            warnings=warnings,
        )

    def _resolve_targets(
        self, code: str, entry_point: Optional[str]
    ) -> Tuple[List[FunctionSignatureInfo], List[str]]:
        """Test edilecek hedefleri belirler: istenen tek hedef ya da koddaki tüm fonksiyon ve metotlar."""
        warnings: List[str] = []
        infos = self._extractor.list_targets(code)
        if not infos:
            raise ValueError("Kaynak kod içinde test edilecek bir fonksiyon (def) bulunamadı.")

        wanted = (entry_point or "").strip()
        if wanted:
            matched = [t for t in infos if t.qualname == wanted or t.qualname.split(".")[-1] == wanted]
            if matched:
                infos = matched[:1]
            else:
                warnings.append(
                    f"'{wanted}' adlı hedef kodda bulunamadı; koddaki tüm fonksiyon ve metotlar test edildi."
                )
        if len(infos) > MAX_RL_TARGETS:
            warnings.append(
                f"Kodda {len(infos)} hedef var; süre sınırı nedeniyle ilk {MAX_RL_TARGETS} tanesi test edildi."
            )
            infos = infos[:MAX_RL_TARGETS]
        return [self._extractor.extract(code, t.qualname) for t in infos], warnings

    def _run_targets(
        self,
        code: str,
        sigs: Sequence[FunctionSignatureInfo],
        targets: StaticCoverageTargets,
        req: RLCoverageRequest,
        use_q_learning: bool,
    ) -> Dict[str, Any]:
        """Her hedef için ayrı Q-tablosuyla politika koşturur; kapsama ve geçmiş hedefler arasında paylaşılır."""
        total_eps = req.effective_episodes()
        per_target = total_eps if len(sigs) == 1 else max(8, math.ceil(total_eps / len(sigs)))
        shared: Dict[str, Any] = {"records": [], "lines": set(), "branches": set(), "history": []}
        aborted = 0
        for idx, sig in enumerate(sigs):
            sub_req = req.model_copy(update={"seed": req.seed + idx * 131})
            res = self._run_policy(
                code, sig, targets, sub_req, use_q_learning,
                episodes=per_target, shared=shared, multi_target=len(sigs) > 1,
            )
            aborted += 1 if res["timed_out_abort"] else 0
        line_pct, branch_pct = self._calc_rates(shared["lines"], shared["branches"], targets)
        return {
            "records": shared["records"],
            "lines": shared["lines"],
            "branches": shared["branches"],
            "history": shared["history"],
            "line_pct": line_pct,
            "branch_pct": branch_pct,
            "timed_out_abort": aborted == len(sigs),
            "timed_out_targets": aborted,
        }

    def _result_warnings(
        self,
        sigs: Sequence[FunctionSignatureInfo],
        test_cases: Sequence[GeneratedTestCase],
        final_report: CoverageReport,
        rl_result: Dict[str, Any],
    ) -> List[str]:
        notes: List[str] = []
        covered_targets = {tc.target for tc in test_cases}
        missing = [sg.entry_point for sg in sigs if sg.entry_point not in covered_targets]
        if not test_cases:
            notes.append(
                "Hiçbir çağrı doğrulanabilir bir sonuç üretmedi (zaman aşımı, sonsuz özyineleme veya "
                "desteklenmeyen parametre tipi); bu yüzden test üretilemedi. Gösterilen kapsama, "
                "denenen çağrıların izlerinden hesaplanmıştır."
            )
        elif missing:
            notes.append("Şu hedefler için test üretilemedi: " + ", ".join(missing))
        if rl_result.get("timed_out_targets"):
            notes.append(
                f"{rl_result['timed_out_targets']} hedefte çağrılar tekrar tekrar zaman aşımına uğradı (olası sonsuz döngü)."
            )
        unstable = final_report.tests_failed + final_report.tests_errors + final_report.tests_compile_errors
        if unstable:
            notes.append(
                f"Üretilen testlerden {unstable} tanesi yeniden çalıştırıldığında geçmedi "
                "(fonksiyon rastgele ya da duruma bağlı çıktı üretiyor olabilir)."
            )
        return notes

    def _run_baseline_if_needed(
        self,
        code: str,
        sigs: Sequence[FunctionSignatureInfo],
        targets: StaticCoverageTargets,
        request: RLCoverageRequest,
        rl_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        if rl_result.get("timed_out_abort"):
            return {"line_pct": 0.0, "branch_pct": 0.0}
        base_req = request.model_copy(
            update={
                "episodes": max(5, min(request.episodes, 25)),
                "seed": request.seed + 997,
            }
        )
        return self._run_targets(code, sigs, targets, base_req, use_q_learning=False)

    def _verify_final_suite(
        self,
        code: str,
        pytest_code: str,
        targets: StaticCoverageTargets,
        rl_result: Dict[str, Any],
        timeout_sec: float,
    ) -> CoverageReport:
        if pytest_code.strip():
            return self._coverage.evaluate_code_with_tests(
                code=code,
                test_code=pytest_code,
                timeout_sec=max(1.0, timeout_sec * 2),
            )
        return self._coverage.build_report_from_traces(
            code=code,
            targets=targets,
            executed_lines=rl_result["lines"],
            executed_branches=rl_result["branches"],
        )

    def _run_policy(
        self,
        code: str,
        sig: FunctionSignatureInfo,
        targets: StaticCoverageTargets,
        req: RLCoverageRequest,
        use_q_learning: bool,
        episodes: Optional[int] = None,
        shared: Optional[Dict[str, Any]] = None,
        multi_target: bool = False,
    ) -> Dict[str, Any]:
        rng = random.Random(req.seed)
        synth = InputActionSynthesizer(sig, rng)
        q_table: Dict[Tuple[int, int, int], List[float]] = {}
        seen_inputs: Set[str] = set()
        shared = shared if shared is not None else {"records": [], "lines": set(), "branches": set(), "history": []}
        cum_lines: Set[int] = shared["lines"]
        cum_branches: Set[str] = shared["branches"]
        best_distances: Dict[str, float] = {}
        records: List[CandidateRecord] = shared["records"]
        own_records = 0
        top_records: List[CandidateRecord] = []
        history: List[EpisodePoint] = shared["history"]
        ep_offset = len(history)
        focus = self._focus_target(targets, sig)
        total_episodes = episodes if episodes is not None else req.effective_episodes()

        epsilon = req.epsilon_start
        stagnation = 0
        last_outcome = 0
        timeout_count = 0

        for ep in range(1, total_episodes + 1):
            ep_reward = 0.0
            state = self._encode_state(cum_lines, cum_branches, targets, last_outcome, stagnation)

            for _ in range(req.steps_per_episode):
                action_idx = self._select_action(q_table, state, epsilon, rng, use_q_learning)
                args = synth.generate_args(action_idx, top_records)
                args_key = repr(args)
                is_dup = args_key in seen_inputs
                seen_inputs.add(args_key)

                exec_res, raw = self._sandbox.run_function_call(
                    code=code,
                    entry_point=sig.entry_point,
                    args=args,
                    timeout_sec=min(req.timeout_sec, 0.45),
                    call_kind=sig.call_kind,
                    ctor_arity=sig.ctor_arity,
                )

                step_lines = targets.executable_lines.intersection(exec_res.executed_lines)
                step_branches = targets.total_branches.intersection(exec_res.executed_branches)
                new_lines = len(step_lines - cum_lines)
                new_branches = len(step_branches - cum_branches)
                cum_lines.update(step_lines)
                cum_branches.update(step_branches)

                bonus = self._compute_approach_bonus(raw.get("branch_distances", {}), cum_branches, best_distances)
                # Ödül: kapsama kazancı + dal yaklaşma bonusu (ağırlıklar TestGenEvalLite üzerinde kalibre edilir)
                reward = (
                    req.reward_coverage_weight * (20.0 * new_branches + 10.0 * new_lines)
                    + req.reward_approach_weight * 12.0 * bonus
                    - (2.0 if is_dup else 0.0)
                    - 0.5
                )
                if exec_res.timed_out:
                    reward -= 5.0
                    timeout_count += 1

                last_outcome, stagnation = self._next_outcome(new_branches + new_lines, exec_res.ok, stagnation)
                next_state = self._encode_state(cum_lines, cum_branches, targets, last_outcome, stagnation)

                if use_q_learning:
                    self._bellman_update(q_table, state, action_idx, reward, next_state, req.alpha, req.gamma)

                state = next_state
                ep_reward += reward
                own_records += self._store_candidate_if_valid(
                    exec_res, args, args_key, is_dup, new_branches + new_lines,
                    step_lines, step_branches, action_idx, reward, records, top_records, sig,
                )
                if timeout_count >= 4:
                    break

            line_pct, branch_pct = self._calc_rates(cum_lines, cum_branches, targets)
            history.append(
                EpisodePoint(
                    episode=ep_offset + ep,
                    total_reward=round(ep_reward, 2),
                    line_coverage_pct=line_pct,
                    branch_coverage_pct=branch_pct,
                    epsilon=round(epsilon, 3),
                    best_action=self._best_action_name(q_table, state, use_q_learning),
                )
            )
            if use_q_learning:
                epsilon = max(0.08, epsilon * req.epsilon_decay)
            fully_covered = line_pct >= 100.0 and branch_pct >= 100.0
            if timeout_count >= 4 or (use_q_learning and ep >= 12 and fully_covered and own_records >= 6):
                break
            if multi_target and use_q_learning and ep >= 6 and own_records >= 2 and self._focus_done(focus, cum_lines, cum_branches):
                break

        final_line, final_branch = self._calc_rates(cum_lines, cum_branches, targets)
        return {
            "records": records,
            "lines": cum_lines,
            "branches": cum_branches,
            "history": history,
            "line_pct": final_line,
            "branch_pct": final_branch,
            "timed_out_abort": timeout_count >= 4,
        }

    @staticmethod
    def _focus_target(
        targets: StaticCoverageTargets, sig: FunctionSignatureInfo
    ) -> Optional[FunctionStaticTarget]:
        for fn in targets.functions:
            if fn.start_line == sig.lineno:
                return fn
        return None

    @staticmethod
    def _focus_done(
        focus: Optional[FunctionStaticTarget], cum_lines: Set[int], cum_branches: Set[str]
    ) -> bool:
        if focus is None:
            return False
        return focus.executable_lines <= cum_lines and focus.total_branches <= cum_branches

    def _encode_state(
        self,
        cum_lines: Set[int],
        cum_branches: Set[str],
        targets: StaticCoverageTargets,
        last_outcome: int,
        stagnation: int,
    ) -> Tuple[int, int, int]:
        total_br = len(targets.total_branches)
        total_ln = max(1, len(targets.executable_lines))
        ratio = (len(cum_branches) / total_br) if total_br > 0 else (len(cum_lines) / total_ln)
        stag_bucket = 0 if stagnation <= 2 else (1 if stagnation <= 6 else 2)
        return (min(4, int(ratio * 4.0)), last_outcome, stag_bucket)

    def _select_action(
        self,
        q_table: Dict[Tuple[int, int, int], List[float]],
        state: Tuple[int, int, int],
        epsilon: float,
        rng: random.Random,
        use_q_learning: bool,
    ) -> int:
        if not use_q_learning:
            return 7
        if rng.random() < epsilon:
            return rng.randrange(len(ACTION_NAMES))
        q_vals = q_table.setdefault(state, [2.5] * len(ACTION_NAMES))
        max_q = max(q_vals)
        return rng.choice([i for i, v in enumerate(q_vals) if v == max_q])

    def _bellman_update(
        self,
        q_table: Dict[Tuple[int, int, int], List[float]],
        state: Tuple[int, int, int],
        action_idx: int,
        reward: float,
        next_state: Tuple[int, int, int],
        alpha: float,
        gamma: float,
    ) -> None:
        q_cur = q_table.setdefault(state, [2.5] * len(ACTION_NAMES))
        q_next_max = max(q_table.setdefault(next_state, [2.5] * len(ACTION_NAMES)))
        q_cur[action_idx] += alpha * (reward + gamma * q_next_max - q_cur[action_idx])

    def _next_outcome(self, gain: int, exec_ok: bool, stagnation: int) -> Tuple[int, int]:
        if gain > 0:
            return 1, 0
        return (2 if exec_ok else 3), stagnation + 1

    def _best_action_name(
        self,
        q_table: Dict[Tuple[int, int, int], List[float]],
        state: Tuple[int, int, int],
        use_q_learning: bool,
    ) -> str:
        if not use_q_learning:
            return "RANDOM_TYPED"
        q_now = q_table.setdefault(state, [2.5] * len(ACTION_NAMES))
        return ACTION_NAMES[q_now.index(max(q_now))]

    def _calc_rates(
        self,
        cum_lines: Set[int],
        cum_branches: Set[str],
        targets: StaticCoverageTargets,
    ) -> Tuple[float, float]:
        total_ln = max(1, len(targets.executable_lines))
        total_br = len(targets.total_branches)
        l_pct = round((len(cum_lines) / total_ln) * 100.0, 2)
        b_pct = round((len(cum_branches) / total_br) * 100.0, 2) if total_br > 0 else l_pct
        return l_pct, b_pct

    def _store_candidate_if_valid(
        self,
        exec_res: Any,
        args: Tuple[Any, ...],
        args_key: str,
        is_dup: bool,
        gain: int,
        step_lines: Set[int],
        step_branches: Set[str],
        action_idx: int,
        reward: float,
        records: List[CandidateRecord],
        top_records: List[CandidateRecord],
        sig: FunctionSignatureInfo,
    ) -> int:
        """Çağrıyı test adayı havuzuna ekler; eklenen kayıt sayısını (0/1) döner.

        Başarılı çağrılar return/stdout oracle'ı ile, yeni kapsama kazandıran ve deterministik
        istisna fırlatan çağrılar ise pytest.raises oracle'ı ile aday olur.
        """
        if not self._is_roundtrip_safe_args(args):
            return 0
        exc_type: Optional[str] = None
        if not exec_res.ok:
            exc_type = exec_res.exception_type
            unusable = (
                exec_res.timed_out
                or not exc_type
                or exc_type in NON_ORACLE_EXCEPTIONS
                or gain <= 0
                or (exec_res.exception_msg or "").startswith("Fonksiyon bulunamadı")
            )
            if unusable:
                return 0
        rec = CandidateRecord(
            args=args,
            args_key=f"{sig.entry_point}|{args_key}",
            args_repr=[repr(a) for a in args],
            return_repr=None if exc_type else exec_res.return_value_repr,
            stdout_text="" if exc_type else exec_res.stdout_text,
            covered_lines=step_lines,
            covered_branches=step_branches,
            action_name=ACTION_NAMES[action_idx],
            reward=reward,
            target=sig.entry_point,
            call_kind=sig.call_kind,
            ctor_arity=sig.ctor_arity,
            exception_type=exc_type,
        )
        added = 0
        if not is_dup or gain > 0:
            records.append(rec)
            added = 1
        if exc_type is None and (reward > 0 or len(top_records) < 8):
            top_records.append(rec)
            top_records.sort(key=lambda r: r.reward, reverse=True)
            del top_records[12:]
        return added

    def _compute_approach_bonus(
        self,
        step_distances: Dict[str, float],
        covered_branches: Set[str],
        best_distances: Dict[str, float],
    ) -> float:
        bonus = 0.0
        for b_key, dist in step_distances.items():
            if b_key in covered_branches:
                continue
            norm_new = 1.0 / (1.0 + max(0.0, dist))
            prev_dist = best_distances.get(b_key)
            if prev_dist is None:
                best_distances[b_key] = dist
                bonus = max(bonus, 0.35 * norm_new)
            elif dist < prev_dist:
                norm_old = 1.0 / (1.0 + max(0.0, prev_dist))
                best_distances[b_key] = dist
                bonus = max(bonus, norm_new - norm_old)
        return min(1.0, bonus)

    def _is_roundtrip_safe_args(self, args: Tuple[Any, ...]) -> bool:
        try:
            for item in args:
                rep = repr(item)
                if "<" in rep and ">" in rep:
                    return False
                ast.literal_eval(rep)
            return True
        except Exception:
            return False

    def _minimize_test_suite(
        self,
        records: List[CandidateRecord],
        targets: StaticCoverageTargets,
    ) -> List[CandidateRecord]:
        """Greedy Set-Cover ile kapsama kaybı olmadan tekrarlı testleri budar."""
        if not records:
            return []
        pool = list({r.args_key: r for r in records}.values())
        # Eşit kazançta return/stdout oracle'lı testler istisna testlerinden önce seçilsin
        pool.sort(key=lambda r: r.exception_type is not None)
        uncovered = self._collect_all_units(pool)

        selected: List[CandidateRecord] = []
        selected_keys: Set[str] = set()

        while uncovered:
            best_rec = self._pick_highest_gain(pool, selected_keys, uncovered)
            if best_rec is None:
                break
            selected.append(best_rec)
            selected_keys.add(best_rec.args_key)
            uncovered -= self._record_units(best_rec)

        self._append_diversity_witnesses(pool, selected, selected_keys, targets)
        self._ensure_every_target_has_test(pool, selected, selected_keys)
        return selected

    def _ensure_every_target_has_test(
        self,
        pool: Sequence[CandidateRecord],
        selected: List[CandidateRecord],
        selected_keys: Set[str],
    ) -> None:
        have = {r.target for r in selected}
        for rec in pool:
            if rec.target not in have and rec.args_key not in selected_keys:
                selected.append(rec)
                selected_keys.add(rec.args_key)
                have.add(rec.target)

    def _record_units(self, rec: CandidateRecord) -> Set[str]:
        return {f"B:{b}" for b in rec.covered_branches} | {f"L:{ln}" for ln in rec.covered_lines}

    def _collect_all_units(self, pool: Sequence[CandidateRecord]) -> Set[str]:
        units: Set[str] = set()
        for rec in pool:
            units |= self._record_units(rec)
        return units

    def _pick_highest_gain(
        self,
        pool: Sequence[CandidateRecord],
        selected_keys: Set[str],
        uncovered: Set[str],
    ) -> Optional[CandidateRecord]:
        best_rec: Optional[CandidateRecord] = None
        best_gain = 0
        for rec in pool:
            if rec.args_key in selected_keys:
                continue
            gain = len(self._record_units(rec) & uncovered)
            if gain > best_gain:
                best_gain = gain
                best_rec = rec
        return best_rec

    def _append_diversity_witnesses(
        self,
        pool: Sequence[CandidateRecord],
        selected: List[CandidateRecord],
        selected_keys: Set[str],
        targets: StaticCoverageTargets,
    ) -> None:
        min_witnesses = min(len(pool), max(3, len(targets.branch_lines) + 1))
        seen_outputs = {(r.return_repr, r.stdout_text) for r in selected}
        for rec in pool:
            if len(selected) >= min_witnesses:
                break
            out_sig = (rec.return_repr, rec.stdout_text)
            if rec.exception_type is not None:
                continue
            if rec.args_key not in selected_keys and out_sig not in seen_outputs:
                selected.append(rec)
                selected_keys.add(rec.args_key)
                seen_outputs.add(out_sig)

    def _build_pytest_suite(
        self,
        code: str,
        records: Sequence[CandidateRecord],
    ) -> Tuple[List[GeneratedTestCase], str]:
        """Çift kanallı (return + capsys stdout) ve pytest.raises oracle'lı çalıştırılabilir pytest kodu üretir."""
        if not records:
            return [], ""

        known_exc_names = {n.name for n in ast.walk(ast.parse(code)) if isinstance(n, ast.ClassDef)}
        needs_pytest = False
        cases: List[GeneratedTestCase] = []
        fn_blocks: List[str] = []
        counters: Dict[str, int] = {}

        for rec in records:
            counters[rec.target] = counters.get(rec.target, 0) + 1
            case, uses_pytest = self._render_single_pytest(rec, counters[rec.target], known_exc_names)
            needs_pytest = needs_pytest or uses_pytest
            cases.append(case)
            fn_blocks.append(case.pytest_code)

        header = ["import pytest", ""] if needs_pytest else []
        return cases, "\n\n".join(header + fn_blocks).strip() + "\n"

    @staticmethod
    def _call_expression(rec: CandidateRecord) -> str:
        if rec.call_kind == "method" and "." in rec.target:
            cls_name, meth = rec.target.split(".", 1)
            ctor = ", ".join(rec.args_repr[: rec.ctor_arity])
            rest = ", ".join(rec.args_repr[rec.ctor_arity :])
            return f"{cls_name}({ctor}).{meth}({rest})"
        return f"{rec.target}({', '.join(rec.args_repr)})"

    def _render_single_pytest(
        self, rec: CandidateRecord, idx: int, known_exc_names: Set[str]
    ) -> Tuple[GeneratedTestCase, bool]:
        safe_target = re.sub(r"\W+", "_", rec.target)
        test_name = f"test_{safe_target}_rl_{idx}"
        call_expr = self._call_expression(rec)
        has_ret = rec.return_repr is not None and rec.return_repr != "None"
        has_out = bool(rec.stdout_text)
        ret_assert, needs_pytest = self._format_return_assertion(rec.return_repr)
        ret_known = has_ret and ret_assert is not None

        if rec.exception_type is not None:
            oracle = "raises"
            needs_pytest = True
            exc_name = (
                rec.exception_type
                if rec.exception_type in known_exc_names or hasattr(builtins, rec.exception_type)
                else "Exception"
            )
            lines = [
                f"def {test_name}():",
                f"    with pytest.raises({exc_name}):",
                f"        {call_expr}",
            ]
        elif ret_known and has_out:
            oracle = "both"
            lines = [
                f"def {test_name}(capsys):",
                f"    result = {call_expr}",
                "    captured = capsys.readouterr()",
                f"    assert result == {ret_assert}",
                f"    assert captured.out == {repr(rec.stdout_text)}",
            ]
        elif has_out:
            oracle = "stdout"
            lines = [
                f"def {test_name}(capsys):",
                f"    {call_expr}",
                "    captured = capsys.readouterr()",
                f"    assert captured.out == {repr(rec.stdout_text)}",
            ]
        elif ret_known:
            oracle = "return"
            lines = [f"def {test_name}():", f"    assert {call_expr} == {ret_assert}"]
        elif has_ret:
            # Dönüş değeri repr ile yeniden kurulamıyor (nesne, NaN vb.): var olduğunu doğrula
            oracle = "smoke"
            lines = [
                f"def {test_name}():",
                f"    result = {call_expr}",
                "    assert result is not None",
            ]
        else:
            oracle = "smoke"
            lines = [
                f"def {test_name}(capsys):",
                f"    result = {call_expr}",
                "    captured = capsys.readouterr()",
                "    assert result is None",
                f"    assert captured.out == {repr(rec.stdout_text)}",
            ]

        return (
            GeneratedTestCase(
                name=test_name,
                args_repr=rec.args_repr,
                oracle_type=oracle,
                target=rec.target,
                expected_return_repr=rec.return_repr,
                expected_stdout=rec.stdout_text,
                pytest_code="\n".join(lines),
                covered_lines=sorted(rec.covered_lines),
                covered_branches=sorted(rec.covered_branches),
                action_used=rec.action_name,
            ),
            needs_pytest,
        )

    def _format_return_assertion(self, ret_repr: Optional[str]) -> Tuple[Optional[str], bool]:
        if ret_repr is None or ret_repr in ("None", "<unrepresentable>"):
            return None, False
        try:
            val = ast.literal_eval(ret_repr)
        except Exception:
            return None, False
        if isinstance(val, float):
            if math.isnan(val) or math.isinf(val):
                return None, False
            return f"pytest.approx({repr(val)}, rel=1e-6, abs=1e-6)", True
        return repr(val), False

    def _compute_optimal_estimation(
        self,
        code: str,
        sigs: Sequence[FunctionSignatureInfo],
        episode_history: Sequence[EpisodePoint],
        branch_cover_rate: float,
        actual_test_count: int,
    ) -> OptimalEstimationResult:
        """[K1-3 Opsiyonel] Radon/AST metrikleri ve RL doygunluğundan hata ve optimum test tahmini."""
        cc_blocks = cc_visit(code)
        fn_blocks = [b for b in cc_blocks if type(b).__name__ == "Function"]
        if len(sigs) > 1 and fn_blocks:
            # Çok hedefli kodda bağımsız yollar hedeflerin karmaşıklıkları toplamıdır
            wanted = {sg.entry_point.split(".")[-1] for sg in sigs}
            mccabe_paths = sum(b.complexity for b in fn_blocks if b.name in wanted) or 1
        else:
            mccabe_paths = max((b.complexity for b in cc_blocks), default=1)
        comparison_count = sum(sg.comparison_count for sg in sigs)
        param_count = sum(len(sg.params) for sg in sigs)
        number_count = len({n for sg in sigs for n in sg.global_numbers})
        mi_score = float(mi_visit(code, multi=True))
        halstead_bugs = round(float(h_visit(code).total.bugs), 4)

        boundary_count = number_count * 2 + comparison_count
        optimal_tests = max(
            mccabe_paths,
            int(math.ceil(mccabe_paths + 0.5 * comparison_count + 0.25 * param_count)),
        )
        sat_ep = self._find_saturation_episode(episode_history)

        uncovered_ratio = max(0.0, (100.0 - branch_cover_rate) / 100.0)
        est_bugs = round(
            halstead_bugs * (1.0 + 0.12 * max(0, mccabe_paths - 1))
            + 0.05 * max(0, mccabe_paths - 2) * uncovered_ratio,
            4,
        )
        risk_score = min(
            100.0,
            round(3.5 * mccabe_paths + 0.35 * max(0.0, 100.0 - mi_score) + 35.0 * uncovered_ratio + 25.0 * halstead_bugs, 2),
        )
        risk_level = "Düşük" if risk_score < 25 else ("Orta" if risk_score < 50 else ("Yüksek" if risk_score < 75 else "Kritik"))
        adequacy = round(min(100.0, 50.0 * min(1.0, actual_test_count / max(1, optimal_tests)) + 0.5 * branch_cover_rate), 2)

        return OptimalEstimationResult(
            estimated_bugs=est_bugs,
            halstead_bugs_raw=halstead_bugs,
            risk_level=risk_level,
            risk_score=risk_score,
            optimal_test_count=optimal_tests,
            mccabe_independent_paths=mccabe_paths,
            boundary_value_count=boundary_count,
            rl_saturation_episode=sat_ep,
            actual_generated_tests=actual_test_count,
            adequacy_ratio_pct=adequacy,
            explanation=(
                f"McCabe bağımsız yol sayısı ({mccabe_paths}) ve AST sınır karşılaştırmaları "
                f"({comparison_count}) baz alınarak optimum test paketi büyüklüğü {optimal_tests} "
                f"olarak hesaplandı. RL ajanı {sat_ep}. bölümde doygunluğa ulaştı ve "
                f"{actual_test_count} budanmış test üretti."
            ),
        )

    def _find_saturation_episode(self, history: Sequence[EpisodePoint]) -> int:
        if not history:
            return 1
        threshold = 0.98 * max(p.line_coverage_pct + p.branch_coverage_pct for p in history)
        for pt in history:
            if (pt.line_coverage_pct + pt.branch_coverage_pct) >= threshold:
                return pt.episode
        return len(history)


class RLAgentService:
    """US-3, US-4 ve K1-3 tahminleme akışlarını dış katmanlara sunan servis cephesi."""

    def __init__(
        self,
        sandbox: Optional[SandboxRunner] = None,
        coverage_service: Optional[CoverageService] = None,
    ) -> None:
        self._sandbox = sandbox or SandboxRunner.get_shared()
        self._coverage = coverage_service or CoverageService(self._sandbox)
        self._generator = QLearningTestGenerator(self._sandbox, self._coverage)

    def generate_tests_and_coverage(self, request: RLCoverageRequest) -> RLCoverageResponse:
        return self._generator.generate(request)

    def evaluate_manual_tests(
        self,
        code: str,
        test_code: str,
        timeout_sec: float = 1.0,
    ) -> CoverageReport:
        return self._coverage.evaluate_code_with_tests(
            code=code,
            test_code=test_code,
            timeout_sec=timeout_sec,
        )
