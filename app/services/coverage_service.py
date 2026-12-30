"""Satır, Dal ve Fonksiyon Bazlı Kapsama Servisi (CoverageService - K1-1).

Kaynak kodun statik AST analizinden yürütülebilir satırları ve karar dallarını
çıkarır; SandboxRunner izleme çıktılarıyla birleştirerek Emma / ReSharper stili
fonksiyon bazlı ve satır bazlı (covered / partial / missed / non_executable)
kapsama raporu üretir.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Set

from app.models.schemas import CoverageReport, FunctionCoverageItem, LineCoverageItem, UnitTestResult
from app.services.sandbox_runner import SandboxRunner


@dataclass
class FunctionStaticTarget:
    """Tek bir fonksiyonun statik yürütülebilir satır ve dal hedefleri."""

    name: str
    start_line: int
    end_line: int
    executable_lines: Set[int]
    branch_lines: Set[int]
    total_branches: Set[str]


@dataclass
class StaticCoverageTargets:
    """Kaynak kodun tamamına ait statik kapsama hedefleri."""

    executable_lines: Set[int]
    branch_lines: Set[int]
    total_branches: Set[str]
    functions: List[FunctionStaticTarget]


def _is_docstring_expr(stmt: ast.stmt) -> bool:
    return (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, str)
    )


class CoverageService:
    """Python kaynak kodu için Line Cover Rate (%) ve Branch Cover Rate (%) hesaplar."""

    def __init__(self, sandbox: Optional[SandboxRunner] = None) -> None:
        self._sandbox = sandbox or SandboxRunner.get_shared()

    def extract_static_targets(self, code: str) -> StaticCoverageTargets:
        """AST üzerinden yürütülebilir satırları, karar dallarını ve fonksiyon sınırlarını çıkarır."""
        tree = ast.parse(code)
        lines = code.splitlines()
        total_line_count = len(lines)

        exec_lines: Set[int] = set()
        branch_lines: Set[int] = set()
        functions: List[FunctionStaticTarget] = []

        def collect_expr_branches(node: ast.AST, target_branches: Set[int]) -> None:
            for sub in ast.walk(node):
                if isinstance(sub, ast.IfExp) and hasattr(sub, "lineno"):
                    target_branches.add(sub.lineno)

        def collect_block(
            stmts: List[ast.stmt],
            target_exec: Set[int],
            target_branch: Set[int],
            is_top_level: bool = False,
        ) -> None:
            for idx, stmt in enumerate(stmts):
                if idx == 0 and _is_docstring_expr(stmt):
                    continue

                if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                    continue

                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fn_exec: Set[int] = set()
                    fn_branch: Set[int] = set()
                    collect_block(stmt.body, fn_exec, fn_branch, is_top_level=False)
                    end_ln = getattr(stmt, "end_lineno", None) or (
                        max(fn_exec) if fn_exec else stmt.lineno
                    )
                    fn_total_branches = {
                        f"{ln}:{side}" for ln in fn_branch for side in ("T", "F")
                    }
                    functions.append(
                        FunctionStaticTarget(
                            name=stmt.name,
                            start_line=stmt.lineno,
                            end_line=min(end_ln, max(1, total_line_count)),
                            executable_lines=fn_exec,
                            branch_lines=fn_branch,
                            total_branches=fn_total_branches,
                        )
                    )
                    exec_lines.update(fn_exec)
                    branch_lines.update(fn_branch)
                    continue

                if isinstance(stmt, ast.ClassDef):
                    collect_block(stmt.body, target_exec, target_branch, is_top_level=False)
                    continue

                lineno = getattr(stmt, "lineno", None)
                if lineno is not None:
                    target_exec.add(lineno)

                if isinstance(stmt, ast.If):
                    if lineno is not None:
                        target_branch.add(lineno)
                    collect_expr_branches(stmt.test, target_branch)
                    collect_block(stmt.body, target_exec, target_branch)
                    collect_block(stmt.orelse, target_exec, target_branch)
                elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                    if lineno is not None:
                        target_branch.add(lineno)
                    collect_block(stmt.body, target_exec, target_branch)
                    collect_block(stmt.orelse, target_exec, target_branch)
                elif isinstance(stmt, ast.Try):
                    collect_block(stmt.body, target_exec, target_branch)
                    for handler in stmt.handlers:
                        if getattr(handler, "lineno", None) is not None:
                            target_exec.add(handler.lineno)
                        collect_block(handler.body, target_exec, target_branch)
                    collect_block(stmt.orelse, target_exec, target_branch)
                    collect_block(stmt.finalbody, target_exec, target_branch)
                elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                    collect_block(stmt.body, target_exec, target_branch)
                else:
                    collect_expr_branches(stmt, target_branch)

        collect_block(tree.body, exec_lines, branch_lines, is_top_level=True)

        total_branches = {f"{ln}:{side}" for ln in branch_lines for side in ("T", "F")}
        return StaticCoverageTargets(
            executable_lines=exec_lines,
            branch_lines=branch_lines,
            total_branches=total_branches,
            functions=functions,
        )

    def build_report_from_traces(
        self,
        code: str,
        targets: StaticCoverageTargets,
        executed_lines: Iterable[int],
        executed_branches: Iterable[str],
        line_hits: Optional[Dict[int, int]] = None,
        execution_time_ms: float = 0.0,
        timed_out: bool = False,
        runtime_error: Optional[str] = None,
    ) -> CoverageReport:
        """İzleme kümelerinden satır/dal/fonksiyon kapsama raporunu oluşturur."""
        exec_set = set(executed_lines)
        branch_set = set(executed_branches)
        hits = line_hits or {}

        covered_exec = targets.executable_lines.intersection(exec_set)
        covered_branches = targets.total_branches.intersection(branch_set)

        total_exec_count = len(targets.executable_lines)
        covered_exec_count = len(covered_exec)
        line_rate = (
            round((covered_exec_count / total_exec_count) * 100.0, 2)
            if total_exec_count > 0
            else 100.0
        )

        total_branch_count = len(targets.total_branches)
        covered_branch_count = len(covered_branches)
        branch_rate = (
            round((covered_branch_count / total_branch_count) * 100.0, 2)
            if total_branch_count > 0
            else line_rate
        )

        raw_lines = code.splitlines()
        line_items: List[LineCoverageItem] = []
        for idx, text in enumerate(raw_lines, start=1):
            if idx not in targets.executable_lines:
                status = "non_executable"
                hit_count = 0
            elif idx in covered_exec:
                hit_count = max(1, int(hits.get(idx, 1)))
                if idx in targets.branch_lines:
                    has_t = f"{idx}:T" in branch_set
                    has_f = f"{idx}:F" in branch_set
                    status = "covered" if (has_t and has_f) else "partial"
                else:
                    status = "covered"
            else:
                status = "missed"
                hit_count = 0

            line_items.append(
                LineCoverageItem(
                    lineno=idx,
                    code=text,
                    status=status,
                    hit_count=hit_count,
                )
            )

        fn_items: List[FunctionCoverageItem] = []
        for fn in targets.functions:
            fn_cov_lines = len(fn.executable_lines.intersection(exec_set))
            fn_tot_lines = len(fn.executable_lines)
            fn_line_pct = (
                round((fn_cov_lines / fn_tot_lines) * 100.0, 2) if fn_tot_lines > 0 else 100.0
            )
            fn_cov_br = len(fn.total_branches.intersection(branch_set))
            fn_tot_br = len(fn.total_branches)
            fn_br_pct = (
                round((fn_cov_br / fn_tot_br) * 100.0, 2) if fn_tot_br > 0 else fn_line_pct
            )
            fn_items.append(
                FunctionCoverageItem(
                    name=fn.name,
                    start_line=fn.start_line,
                    end_line=fn.end_line,
                    executable_lines=fn_tot_lines,
                    covered_lines=fn_cov_lines,
                    line_coverage_pct=fn_line_pct,
                    total_branches=fn_tot_br,
                    covered_branches=fn_cov_br,
                    branch_coverage_pct=fn_br_pct,
                )
            )

        return CoverageReport(
            compilation_ok=True,
            syntax_error=None,
            timed_out=timed_out,
            runtime_error=runtime_error,
            line_cover_rate=line_rate,
            branch_cover_rate=branch_rate,
            covered_lines_count=covered_exec_count,
            executable_lines_count=total_exec_count,
            covered_branches_count=covered_branch_count,
            total_branches_count=total_branch_count,
            execution_time_ms=round(execution_time_ms, 3),
            lines=line_items,
            functions=fn_items,
        )

    def evaluate_code_with_tests(
        self,
        code: str,
        test_code: str = "",
        timeout_sec: float = 1.0,
        entry_point: Optional[str] = None,
    ) -> CoverageReport:
        """Kaynak kodu ve test kodunu birlikte izole çalıştırarak CoverageReport döner."""
        try:
            targets = self.extract_static_targets(code)
        except SyntaxError as exc:
            raw_lines = code.splitlines()
            return CoverageReport(
                compilation_ok=False,
                syntax_error=f"Satır {exc.lineno}: {exc.msg}",
                lines=[
                    LineCoverageItem(lineno=i, code=t, status="non_executable", hit_count=0)
                    for i, t in enumerate(raw_lines, start=1)
                ],
            )

        exec_res, raw = self._sandbox.run_code_and_tests(
            code=code,
            test_code=test_code,
            timeout_sec=timeout_sec,
            entry_point=entry_point,
        )
        if exec_res.syntax_error:
            raw_lines = code.splitlines()
            return CoverageReport(
                compilation_ok=False,
                syntax_error=exec_res.syntax_error,
                execution_time_ms=exec_res.duration_ms,
                lines=[
                    LineCoverageItem(lineno=i, code=t, status="non_executable", hit_count=0)
                    for i, t in enumerate(raw_lines, start=1)
                ],
            )

        runtime_err = None
        if not exec_res.ok and exec_res.exception_msg:
            runtime_err = f"{exec_res.exception_type}: {exec_res.exception_msg}"

        raw_hits = {int(k): int(v) for k, v in raw.get("line_hits", {}).items()}
        report = self.build_report_from_traces(
            code=code,
            targets=targets,
            executed_lines=exec_res.executed_lines,
            executed_branches=exec_res.executed_branches,
            line_hits=raw_hits,
            execution_time_ms=exec_res.duration_ms,
            timed_out=exec_res.timed_out,
            runtime_error=runtime_err,
        )
        self._attach_test_stats(report, raw, test_code)
        return report

    @staticmethod
    def _attach_test_stats(report: CoverageReport, raw: Dict[str, object], test_code: str) -> None:
        """Test bazlı geçti/kaldı/derlenemedi sayılarını ve kullanıcı uyarılarını rapora ekler."""
        results = raw.get("test_results") or []
        report.test_results = [UnitTestResult(**item) for item in results]  # type: ignore[arg-type]
        for key in ("tests_run", "tests_passed", "tests_failed", "tests_errors", "tests_compile_errors", "tests_skipped"):
            setattr(report, key, int(raw.get(key, 0) or 0))

        rewritten = [m for m in (raw.get("rewritten_imports") or []) if m]  # type: ignore[union-attr]
        if rewritten:
            report.warnings.append(
                "Test kodundaki şu modül import'ları yapıştırılan kaynak koda yönlendirildi: "
                + ", ".join(sorted(set(rewritten)))
            )
        if report.timed_out:
            report.warnings.append("Test koşumu zaman aşımına uğradı; kapsama değerleri eksik olabilir.")
        elif test_code.strip() and not results:
            report.warnings.append(
                "Test kodunda çalıştırılabilir test bulunamadı. Desteklenen biçimler: test_* fonksiyonları, "
                "Test* sınıfları, unittest.TestCase sınıfları, check(candidate) ve düz assert satırları."
            )
        elif not test_code.strip():
            report.warnings.append("Test kodu boş; yalnızca modül düzeyi satırlar çalıştırıldı.")
