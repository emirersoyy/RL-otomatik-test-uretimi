"""AST Tabanlı Mutasyon Testi, Süre ve Derlenme Oranı Servisi (MutationService - K1-4 / US-5).

ast.NodeTransformer kullanarak tekli (first-order) mutantlar üretir:
- AOR (Arithmetic Operator Replacement): +, -, *, /, //, %
- ROR (Relational Operator Replacement): <, <=, >, >=, ==, !=
- LCR (Logical Connector Replacement): and, or
- CRP (Constant & Condition Replacement): sayısal sabit, bool sabit, çıktı sabiti ve koşul tersleme

Üretilen her mutantı SandboxRunner üzerinde zaman aşımı korumalı olarak test paketine
karşı çalıştırarak Mutation Score (%), Test Execution Time (ms) ve Compilation Rate (%) hesaplar.
"""

from __future__ import annotations

import ast
import copy
import math
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple, Type

from app.models.schemas import (
    MutantResultItem,
    MutationRequest,
    MutationResponse,
    RLCoverageRequest,
    UnitTestResult,
)
from app.services.rl_agent_service import RLAgentService
from app.services.sandbox_runner import SandboxRunner


@dataclass
class _MutantCandidate:
    """Tek bir AST mutasyon adayının konum ve dönüşüm bilgisi."""

    operator: str
    lineno: int
    original_snippet: str
    mutated_snippet: str
    mutated_source: str
    is_boundary_ror: bool = False


_AOR_MAP: Dict[Type[ast.operator], Type[ast.operator]] = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.Add,
    ast.Div: ast.Mult,
    ast.FloorDiv: ast.Mult,
    ast.Mod: ast.Add,
}

_ROR_MAP: Dict[Type[ast.cmpop], List[Type[ast.cmpop]]] = {
    ast.Lt: [ast.GtE, ast.LtE],
    ast.LtE: [ast.Gt, ast.Lt],
    ast.Gt: [ast.LtE, ast.GtE],
    ast.GtE: [ast.Lt, ast.Gt],
    ast.Eq: [ast.NotEq],
    ast.NotEq: [ast.Eq],
    ast.In: [ast.NotIn],
    ast.NotIn: [ast.In],
    ast.Is: [ast.IsNot],
    ast.IsNot: [ast.Is],
}

_LCR_MAP: Dict[Type[ast.boolop], Type[ast.boolop]] = {
    ast.And: ast.Or,
    ast.Or: ast.And,
}


def _collect_docstring_ids(tree: ast.AST) -> set[int]:
    """Docstring sabit düğümlerinin mutasyona uğramasını engellemek için id kümesi döner."""
    doc_ids: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (
            isinstance(body, list)
            and body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            doc_ids.add(id(body[0].value))
    return doc_ids


class _SingleNodeMutator(ast.NodeTransformer):
    """Belirli sıra indeksindeki tek bir AST düğümüne mutasyon uygular."""

    def __init__(self, target_order: int, transform_fn: Callable[[ast.AST], ast.AST]) -> None:
        super().__init__()
        self._target_order = target_order
        self._transform_fn = transform_fn
        self._counter = 0

    def visit(self, node: ast.AST) -> ast.AST:
        idx = self._counter
        self._counter += 1
        if idx == self._target_order:
            new_node = self._transform_fn(copy.deepcopy(node))
            return ast.copy_location(new_node, node)
        return super().visit(node)


@dataclass
class _CompilationStats:
    """Test paketinin derlenme / geçme ölçüm sonucu."""

    compilation_rate: float
    compiled: int
    total: int
    runnable_code: str
    passing_ids: List[str]
    results: List[UnitTestResult]


class MutationService:
    """US-5 Mutation Score, Test Execution Time ve Compilation Rate hesaplayıcısı."""

    def __init__(
        self,
        sandbox: Optional[SandboxRunner] = None,
        rl_service: Optional[RLAgentService] = None,
    ) -> None:
        self._sandbox = sandbox or SandboxRunner.get_shared()
        self._rl_service = rl_service or RLAgentService(self._sandbox)

    def analyze(self, request: MutationRequest) -> MutationResponse:
        """Kaynak kod ve test paketi üzerinde tam mutasyon analizini yürütür."""
        analysis_start_ns = time.perf_counter_ns()
        code = request.code

        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return MutationResponse(
                compilation_ok=False,
                syntax_error=f"Satır {exc.lineno}: {exc.msg}",
                compilation_rate=0.0,
                compiled_tests_count=0,
                total_tests_count=0,
                mutation_score=0.0,
                total_analysis_time_ms=round(
                    (time.perf_counter_ns() - analysis_start_ns) / 1_000_000, 2
                ),
            )

        used_test_code = (request.test_code or "").strip()
        if not used_test_code:
            rl_resp = self._rl_service.generate_tests_and_coverage(
                RLCoverageRequest(
                    code=code,
                    episodes=35,
                    steps_per_episode=8,
                    timeout_sec=request.timeout_sec,
                )
            )
            used_test_code = rl_resp.pytest_suite_code

        stats = self._measure_compilation_rate(
            code=code,
            test_code=used_test_code,
            timeout_sec=request.timeout_sec,
        )
        comp_rate, compiled_cnt, total_cnt = stats.compilation_rate, stats.compiled, stats.total
        clean_test_code = stats.runnable_code
        passing_ids = stats.passing_ids
        pass_rate = round((len(passing_ids) / total_cnt) * 100.0, 2) if total_cnt else 0.0

        # Orijinal kod üzerinde yalnızca geçen testlerin baz çalışma süresini ve kapsamasını ölç
        base_res, _ = self._sandbox.run_code_and_tests(
            code=code,
            test_code=clean_test_code,
            timeout_sec=max(1.0, request.timeout_sec * 1.5),
            select_tests=passing_ids or None,
        )
        base_exec_ms = round(base_res.duration_ms, 3)

        if not passing_ids:
            if total_cnt == 0:
                note = "Çalıştırılabilir test bulunamadı; mutasyon analizi yapılamadı."
            elif compiled_cnt == 0:
                note = "Testlerin hiçbiri derlenemedi (sözdizimi / tanımsız isim / import hatası); mutasyon analizi yapılamadı."
            else:
                note = (
                    f"{compiled_cnt}/{total_cnt} test derlendi ancak hiçbiri orijinal kodda geçmedi. "
                    "Mutasyon analizi, orijinal kodda geçen testlerle yapılır; önce testleri düzeltin."
                )
            return MutationResponse(
                compilation_ok=True,
                compilation_rate=comp_rate,
                compiled_tests_count=compiled_cnt,
                total_tests_count=total_cnt,
                passed_tests_count=0,
                test_pass_rate=0.0,
                note=note,
                test_results=stats.results,
                mutation_score=0.0,
                test_execution_time_ms=base_exec_ms,
                total_analysis_time_ms=round(
                    (time.perf_counter_ns() - analysis_start_ns) / 1_000_000, 2
                ),
                used_test_code=used_test_code,
                mutants=[],
            )

        candidates = self._generate_mutants(tree, code, max_mutants=request.effective_max_mutants())
        covered_base_lines = set(base_res.executed_lines)
        covered_base_branches = set(base_res.executed_branches)

        mutant_items: List[MutantResultItem] = []
        killed = 0
        survived = 0
        timed_out_cnt = 0
        equiv_hints = 0
        per_mutant_timeout = min(request.timeout_sec, max(0.35, (base_exec_ms / 1000.0) * 4.0 + 0.35))

        for idx, cand in enumerate(candidates, start=1):
            m_id = f"M-{idx:02d}"
            m_res, _ = self._sandbox.run_code_and_tests(
                code=cand.mutated_source,
                test_code=clean_test_code,
                timeout_sec=per_mutant_timeout,
                select_tests=passing_ids,
            )

            is_equiv = False
            if m_res.timed_out:
                status = "timeout"
                timed_out_cnt += 1
                reason = "Sonsuz döngü / zaman aşımı (Timeout ile yakalandı)"
            elif not m_res.ok:
                status = "killed"
                killed += 1
                reason = m_res.exception_msg or (m_res.exception_type or "AssertionError")
            else:
                status = "survived"
                survived += 1
                both_sides_covered = (
                    f"{cand.lineno}:T" in covered_base_branches
                    and f"{cand.lineno}:F" in covered_base_branches
                )
                if cand.is_boundary_ror and (both_sides_covered or cand.lineno in covered_base_lines):
                    is_equiv = True
                    equiv_hints += 1
                    reason = (
                        "Olası Eşdeğer (Equivalent) Mutant: Karar dalı kapsanmasına rağmen "
                        "sınır eşitliği (<= / >=) değişimi çıktıyı etkilemedi"
                    )
                else:
                    reason = f"Satır {cand.lineno} üzerindeki değişimi mevcut assert'ler yakalayamadı"

            mutant_items.append(
                MutantResultItem(
                    mutant_id=m_id,
                    operator=cand.operator,
                    lineno=cand.lineno,
                    original_code=cand.original_snippet,
                    mutated_code=cand.mutated_snippet,
                    status=status,
                    is_equivalent_hint=is_equiv,
                    kill_reason=reason[:180],
                    duration_ms=round(m_res.duration_ms, 3),
                )
            )

        total_mutants = len(mutant_items)
        detected = killed + timed_out_cnt
        mut_score = (
            round((detected / total_mutants) * 100.0, 2)
            if total_mutants > 0
            else 100.0
        )

        total_ms = round((time.perf_counter_ns() - analysis_start_ns) / 1_000_000, 2)
        return MutationResponse(
            compilation_ok=True,
            syntax_error=None,
            compilation_rate=comp_rate,
            compiled_tests_count=compiled_cnt,
            total_tests_count=total_cnt,
            passed_tests_count=len(passing_ids),
            test_pass_rate=pass_rate,
            note=(
                None
                if len(passing_ids) == total_cnt
                else f"{total_cnt - len(passing_ids)} test orijinal kodda geçmediği için mutasyon analizinin dışında tutuldu."
            ),
            test_results=stats.results,
            mutation_score=mut_score,
            total_mutants=total_mutants,
            killed_mutants=killed,
            survived_mutants=survived,
            timeout_mutants=timed_out_cnt,
            equivalent_mutant_hints=equiv_hints,
            test_execution_time_ms=base_exec_ms,
            total_analysis_time_ms=total_ms,
            used_test_code=used_test_code,
            mutants=mutant_items,
        )

    def _measure_compilation_rate(
        self,
        code: str,
        test_code: str,
        timeout_sec: float,
    ) -> "_CompilationStats":
        """Test paketinin Compilation Rate değerini ve orijinal kodda geçen testleri ölçer.

        Compilation Rate = derlenebilen test sayısı / toplam test sayısı. Bir test; sözdizimi
        hatası, tanımsız isim (NameError) veya çözülemeyen import içeriyorsa "derlenemedi"
        sayılır. Assertion'ı başarısız olan veya çalışma zamanı hatası veren test derlenmiş
        kabul edilir; bu testler ayrı olarak "geçme oranı"nda raporlanır.
        """
        if not test_code.strip():
            return _CompilationStats(0.0, 0, 0, "", [], [])

        unparsable = 0
        runnable = test_code
        try:
            ast.parse(test_code)
        except SyntaxError:
            # Satır bazlı ayıklama: sözdizimi geçerli def test_* bloklarını kurtar
            blocks = self._salvage_test_blocks(test_code)
            valid_blocks: List[str] = []
            for blk in blocks:
                try:
                    ast.parse(blk)
                    valid_blocks.append(blk)
                except SyntaxError:
                    unparsable += 1
            if not valid_blocks:
                return _CompilationStats(0.0, 0, max(1, len(blocks)), "", [], [])
            runnable = "\n\n".join(valid_blocks)

        _, raw = self._sandbox.run_code_and_tests(code, runnable, timeout_sec=max(1.0, timeout_sec * 1.5))
        results = [UnitTestResult(**item) for item in raw.get("test_results", [])]
        counted = [r for r in results if r.status != "skipped"]
        total = len(counted) + unparsable
        compiled = sum(1 for r in counted if r.status != "compile_error")
        passing = [r.name for r in counted if r.status == "passed"]
        rate = round((compiled / total) * 100.0, 2) if total else 0.0
        return _CompilationStats(rate, compiled, total, runnable, passing, results)

    def _salvage_test_blocks(self, raw_test_code: str) -> List[str]:
        blocks: List[str] = []
        current: List[str] = []
        for line in raw_test_code.splitlines():
            if line.startswith("def test_"):
                if current:
                    blocks.append("\n".join(current))
                current = [line]
            elif current:
                current.append(line)
        if current:
            blocks.append("\n".join(current))
        return blocks

    def _generate_mutants(
        self,
        tree: ast.AST,
        code: str,
        max_mutants: int,
    ) -> List[_MutantCandidate]:
        """AST düğümlerini tarayarak AOR, ROR, LCR ve CRP mutant adaylarını üretir."""
        doc_ids = _collect_docstring_ids(tree)
        lines = code.splitlines()
        specs: List[Tuple[str, int, int, Callable[[ast.AST], ast.AST], bool]] = []

        # ast.NodeTransformer.visit sırasıyla birebir aynı ön-gezinti (pre-order) indekslemesi
        counter = 0
        boundary_pairs = {
            (ast.Lt, ast.LtE),
            (ast.LtE, ast.Lt),
            (ast.Gt, ast.GtE),
            (ast.GtE, ast.Gt),
        }

        def walk_preorder(node: ast.AST, inside_fn: bool = False) -> None:
            nonlocal counter
            order_idx = counter
            counter += 1

            now_inside = inside_fn or isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            lineno = getattr(node, "lineno", 0)

            if now_inside and id(node) not in doc_ids:
                if isinstance(node, ast.BinOp) and type(node.op) in _AOR_MAP:
                    new_op_cls = _AOR_MAP[type(node.op)]
                    specs.append(
                        (
                            "AOR",
                            lineno,
                            order_idx,
                            lambda n, cls=new_op_cls: ast.BinOp(
                                left=n.left, op=cls(), right=n.right
                            ),
                            False,
                        )
                    )
                elif isinstance(node, ast.AugAssign) and type(node.op) in _AOR_MAP:
                    new_op_cls = _AOR_MAP[type(node.op)]
                    specs.append(
                        (
                            "AOR",
                            lineno,
                            order_idx,
                            lambda n, cls=new_op_cls: ast.AugAssign(
                                target=n.target, op=cls(), value=n.value
                            ),
                            False,
                        )
                    )
                elif isinstance(node, ast.Compare) and len(node.ops) == 1:
                    op_type = type(node.ops[0])
                    for repl_cls in _ROR_MAP.get(op_type, []):
                        is_bnd = (op_type, repl_cls) in boundary_pairs
                        specs.append(
                            (
                                "ROR",
                                lineno,
                                order_idx,
                                lambda n, cls=repl_cls: ast.Compare(
                                    left=n.left,
                                    ops=[cls()],
                                    comparators=n.comparators,
                                ),
                                is_bnd,
                            )
                        )
                elif isinstance(node, ast.BoolOp) and type(node.op) in _LCR_MAP:
                    new_bool_cls = _LCR_MAP[type(node.op)]
                    specs.append(
                        (
                            "LCR",
                            lineno,
                            order_idx,
                            lambda n, cls=new_bool_cls: ast.BoolOp(
                                op=cls(), values=n.values
                            ),
                            False,
                        )
                    )
                elif isinstance(node, ast.Constant):
                    if isinstance(node.value, bool):
                        specs.append(
                            (
                                "CRP",
                                lineno,
                                order_idx,
                                lambda n: ast.Constant(value=not n.value),
                                False,
                            )
                        )
                    elif isinstance(node.value, int):
                        new_val = 1 if node.value == 0 else node.value + 1
                        specs.append(
                            (
                                "CRP",
                                lineno,
                                order_idx,
                                lambda n, v=new_val: ast.Constant(value=v),
                                False,
                            )
                        )
                    elif isinstance(node.value, float):
                        new_val = 1.0 if math.isclose(node.value, 0.0, abs_tol=1e-12) else round(node.value + 1.0, 4)
                        specs.append(
                            (
                                "CRP",
                                lineno,
                                order_idx,
                                lambda n, v=new_val: ast.Constant(value=v),
                                False,
                            )
                        )
                    elif isinstance(node.value, str) and 1 <= len(node.value) <= 30:
                        specs.append(
                            (
                                "CRP",
                                lineno,
                                order_idx,
                                lambda n: ast.Constant(value=f"{n.value}_MUT"),
                                False,
                            )
                        )
                elif isinstance(node, ast.Return) and node.value is not None:
                    is_none_ret = isinstance(node.value, ast.Constant) and node.value.value is None
                    specs.append(
                        (
                            "RVR",
                            lineno,
                            order_idx,
                            lambda n, nr=is_none_ret: ast.Return(value=ast.Constant(value=1 if nr else None)),
                            False,
                        )
                    )

            for _, value in ast.iter_fields(node):
                if isinstance(value, list):
                    for item in value:
                        if isinstance(item, ast.AST):
                            walk_preorder(item, now_inside)
                elif isinstance(value, ast.AST):
                    walk_preorder(value, now_inside)

        walk_preorder(tree, inside_fn=False)

        # Öncelik sıralaması: ROR, AOR, LCR önce; CRP ve RVR tamamlayıcı olarak seçilir
        priority = {"ROR": 0, "AOR": 1, "LCR": 2, "CRP": 3, "RVR": 4}
        specs.sort(key=lambda s: (priority.get(s[0], 9), s[1]))

        if len(specs) > max_mutants:
            selected_specs = specs[:max_mutants]
        else:
            selected_specs = specs

        selected_specs.sort(key=lambda s: s[1])

        mutants: List[_MutantCandidate] = []
        seen_sources: set[str] = set()

        for op_name, lineno, order_idx, fn, is_bnd in selected_specs:
            cloned = copy.deepcopy(tree)
            mutated_tree = _SingleNodeMutator(order_idx, fn).visit(cloned)
            ast.fix_missing_locations(mutated_tree)
            try:
                mut_src = ast.unparse(mutated_tree)
            except Exception:
                continue

            if mut_src in seen_sources:
                continue
            seen_sources.add(mut_src)

            orig_line = (
                lines[lineno - 1].strip() if 1 <= lineno <= len(lines) else f"Satır {lineno}"
            )
            mut_snippet = self._extract_changed_line(code, mut_src, orig_line)
            mutants.append(
                _MutantCandidate(
                    operator=op_name,
                    lineno=lineno,
                    original_snippet=orig_line,
                    mutated_snippet=mut_snippet,
                    mutated_source=mut_src,
                    is_boundary_ror=is_bnd,
                )
            )

        return mutants

    def _extract_changed_line(self, orig_code: str, mut_src: str, fallback_orig: str) -> str:
        try:
            norm_orig_lines = ast.unparse(ast.parse(orig_code)).splitlines()
            mut_lines = mut_src.splitlines()
            for o_ln, m_ln in zip(norm_orig_lines, mut_lines):
                if o_ln.strip() != m_ln.strip():
                    return m_ln.strip()
        except Exception:
            pass
        return f"[Mutated] {fallback_orig}"
