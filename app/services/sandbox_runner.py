"""İzole Alt Süreç Çalıştırıcı (SandboxRunner - K1-1).

Kullanıcı kodlarını, RL aday girdilerini ve AST mutantlarını FastAPI ana sürecinden
tamamen izole bir Python alt sürecinde (subprocess.Popen kalıcı işçi) katı zaman
aşımı (timeout), bellek/stdout sınırı ve otomatik yeniden başlatma korumasıyla çalıştırır.
Windows'ta multiprocessing.Queue bozulması ve spawn __main__ sorunlarından %100 muaftır.
"""

from __future__ import annotations

import ast
import asyncio
import base64
import builtins
import importlib
import inspect
import io
import math
import os
import pickle
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from app.models.schemas import ExecutionResult

USER_CODE_FILENAME = "<user_code>"
TEST_CODE_FILENAME = "<test_code>"
MAX_STDOUT_CHARS = 65536
PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
_WORKER_COMPILE_CACHE: Dict[str, Tuple[Any, List[str]]] = {}


class _BoundedStringIO(io.StringIO):
    """Sonsuz print döngülerinde bellek taşmasını önleyen sınırlı StringIO."""

    def __init__(self, max_chars: int = MAX_STDOUT_CHARS) -> None:
        super().__init__()
        self._max_chars = max_chars
        self._current_len = 0

    def write(self, s: str) -> int:
        if not isinstance(s, str):
            s = str(s)
        remaining = self._max_chars - self._current_len
        if remaining <= 0:
            return len(s)
        chunk = s[:remaining]
        self._current_len += len(chunk)
        return super().write(chunk)


class _CapturedOutErr:
    """Pytest capsys.readouterr() uyumlu çıktı nesnesi."""

    def __init__(self, out: str, err: str = "") -> None:
        self.out = out
        self.err = err


class _MiniCapsys:
    """Sandbox içinde pytest capsys fikstürünü taklit eden hafif yakalayıcı."""

    def __init__(self, stream: _BoundedStringIO) -> None:
        self._stream = stream
        self._last_pos = 0

    def readouterr(self) -> _CapturedOutErr:
        full_val = self._stream.getvalue()
        delta = full_val[self._last_pos :]
        self._last_pos = len(full_val)
        return _CapturedOutErr(out=delta, err="")


class _BranchInstrumentor(ast.NodeTransformer):
    """If, While, For ve IfExp karar noktalarını dal ve yaklaşma mesafesi için izler."""

    def visit_If(self, node: ast.If) -> ast.AST:
        self.generic_visit(node)
        node.test = self._wrap_condition(node.test, getattr(node, "lineno", 0))
        return node

    def visit_While(self, node: ast.While) -> ast.AST:
        self.generic_visit(node)
        node.test = self._wrap_condition(node.test, getattr(node, "lineno", 0))
        return node

    def visit_IfExp(self, node: ast.IfExp) -> ast.AST:
        self.generic_visit(node)
        node.test = self._wrap_condition(node.test, getattr(node, "lineno", 0))
        return node

    def visit_For(self, node: ast.For) -> ast.AST:
        self.generic_visit(node)
        lineno = getattr(node, "lineno", 0)
        node.iter = ast.copy_location(
            ast.Call(
                func=ast.Name(id="__rl_iter_branch__", ctx=ast.Load()),
                args=[ast.Constant(value=lineno), node.iter],
                keywords=[],
            ),
            node.iter,
        )
        return node

    def _wrap_condition(self, test_node: ast.expr, lineno: int) -> ast.expr:
        if (
            isinstance(test_node, ast.Compare)
            and len(test_node.ops) == 1
            and len(test_node.comparators) == 1
        ):
            op_name = type(test_node.ops[0]).__name__
            call = ast.Call(
                func=ast.Name(id="__rl_cmp_branch__", ctx=ast.Load()),
                args=[
                    ast.Constant(value=lineno),
                    test_node.left,
                    ast.Constant(value=op_name),
                    test_node.comparators[0],
                ],
                keywords=[],
            )
            return ast.copy_location(call, test_node)

        call = ast.Call(
            func=ast.Name(id="__rl_bool_branch__", ctx=ast.Load()),
            args=[ast.Constant(value=lineno), test_node],
            keywords=[],
        )
        return ast.copy_location(call, test_node)


def _compute_numeric_distance(left: Any, op_name: str, right: Any, result: bool) -> Optional[float]:
    """Korel/McMinn dal mesafesini (karşıt dala ne kadar yaklaşıldığını) hesaplar."""
    if isinstance(left, bool) or isinstance(right, bool):
        return None
    if not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
        if isinstance(left, (str, list, tuple, set, dict)) and isinstance(
            right, (str, list, tuple, set, dict)
        ):
            diff = abs(len(left) - len(right))
            return 0.0 if diff == 0 else float(diff)
        return None

    if math.isnan(left) or math.isnan(right) or math.isinf(left) or math.isinf(right):
        return None

    diff = abs(float(left) - float(right))
    k = 1.0
    if op_name == "Eq":
        return k if result else diff + k
    if op_name == "NotEq":
        return diff + k if result else k
    if op_name in ("Lt", "Gt", "LtE", "GtE"):
        return diff + k
    return None


def _make_trace_helpers(
    executed_branches: Set[str],
    branch_distances: Dict[str, float],
) -> Dict[str, Any]:
    """Enstrümante edilmiş AST düğümlerinin çalışma zamanı yardımcı fonksiyonları."""

    def __rl_bool_branch__(lineno: int, val: Any) -> bool:
        truth = bool(val)
        executed_branches.add(f"{lineno}:{'T' if truth else 'F'}")
        return truth

    def __rl_cmp_branch__(lineno: int, left: Any, op_name: str, right: Any) -> bool:
        if op_name == "Eq":
            res = left == right
        elif op_name == "NotEq":
            res = left != right
        elif op_name == "Lt":
            res = left < right
        elif op_name == "LtE":
            res = left <= right
        elif op_name == "Gt":
            res = left > right
        elif op_name == "GtE":
            res = left >= right
        elif op_name == "In":
            res = left in right
        elif op_name == "NotIn":
            res = left not in right
        elif op_name == "Is":
            res = left is right
        elif op_name == "IsNot":
            res = left is not right
        else:
            res = False

        truth = bool(res)
        taken_key = f"{lineno}:{'T' if truth else 'F'}"
        opposite_key = f"{lineno}:{'F' if truth else 'T'}"
        executed_branches.add(taken_key)

        dist = _compute_numeric_distance(left, op_name, right, truth)
        if dist is not None:
            prev = branch_distances.get(opposite_key)
            if prev is None or dist < prev:
                branch_distances[opposite_key] = dist
        return truth

    def __rl_iter_branch__(lineno: int, iterable: Any):
        it = iter(iterable)
        entered = False
        for item in it:
            if not entered:
                entered = True
                executed_branches.add(f"{lineno}:T")
            yield item
        executed_branches.add(f"{lineno}:F")

    return {
        "__rl_bool_branch__": __rl_bool_branch__,
        "__rl_cmp_branch__": __rl_cmp_branch__,
        "__rl_iter_branch__": __rl_iter_branch__,
    }


def _safe_input_factory(max_calls: int = 16):
    """Kullanıcı kodunda input() varsa kilitlenmeyi önleyen sahte girdi sağlayıcı."""
    samples = ["1", "2", "3", "0", "test", "a", "10", "5"]
    calls = 0

    def _fake_input(prompt: Any = "") -> str:
        nonlocal calls
        if prompt:
            sys.stdout.write(str(prompt))
        if calls >= max_calls:
            raise EOFError("Sandbox maksimum input() çağrı sınırına ulaştı.")
        val = samples[calls % len(samples)]
        calls += 1
        return val

    return _fake_input


def _run_call_mode(
    task: Dict[str, Any],
    env: Dict[str, Any],
    out_stream: _BoundedStringIO,
    executed_lines: Set[int],
    line_hits: Dict[int, int],
    executed_branches: Set[str],
    branch_distances: Dict[str, float],
    start_ns: int,
) -> Dict[str, Any]:
    entry_point = task["entry_point"]
    args_code = task.get("args_code")
    args = task.get("args", ())
    kwargs = task.get("kwargs", {})

    fn, cls_obj = _resolve_call_target(env, entry_point)
    if fn is None:
        return {
            "ok": False,
            "timed_out": False,
            "syntax_error": None,
            "exception_type": "NameError",
            "exception_msg": f"Fonksiyon bulunamadı: {entry_point}",
            "return_value_repr": None,
            "stdout_text": out_stream.getvalue(),
            "executed_lines": sorted(executed_lines),
            "line_hits": line_hits,
            "executed_branches": sorted(executed_branches),
            "branch_distances": branch_distances,
            "duration_ms": round((time.perf_counter_ns() - start_ns) / 1_000_000, 3),
        }

    call_stream = _BoundedStringIO()
    sys.stdout = call_stream
    all_args = tuple(eval(args_code, env, env)) if args_code is not None else tuple(args)
    if cls_obj is not None and task.get("call_kind", "method") == "method":
        ctor_arity = int(task.get("ctor_arity", 0))
        instance = cls_obj(*all_args[:ctor_arity])
        ret_val = getattr(instance, entry_point.split(".", 1)[1])(*all_args[ctor_arity:], **kwargs)
    else:
        ret_val = fn(*all_args, **kwargs)
    try:
        ret_repr = repr(ret_val)
    except Exception:
        ret_repr = "<unrepresentable>"

    return {
        "ok": True,
        "timed_out": False,
        "syntax_error": None,
        "exception_type": None,
        "exception_msg": None,
        "return_value_repr": ret_repr,
        "stdout_text": call_stream.getvalue(),
        "executed_lines": sorted(executed_lines),
        "line_hits": line_hits,
        "executed_branches": sorted(executed_branches),
        "branch_distances": branch_distances,
        "duration_ms": round((time.perf_counter_ns() - start_ns) / 1_000_000, 3),
    }


COMPILE_ERROR_TYPES = (
    "SyntaxError",
    "IndentationError",
    "TabError",
    "NameError",
    "UnboundLocalError",
    "ImportError",
    "ModuleNotFoundError",
)
MODULE_LEVEL_TEST_ID = "<modül düzeyi>"


def _resolve_call_target(env: Dict[str, Any], entry_point: str) -> Tuple[Any, Any]:
    """'fonksiyon' veya 'Sinif.metot' hedefini (çağrılabilir, sınıf) ikilisine çözer."""
    if "." in entry_point:
        cls_name, meth_name = entry_point.split(".", 1)
        cls_obj = env.get(cls_name)
        if isinstance(cls_obj, type) and callable(getattr(cls_obj, meth_name, None)):
            return getattr(cls_obj, meth_name), cls_obj
        return None, None
    fn = env.get(entry_point)
    return (fn, None) if callable(fn) else (None, None)


class _UserModuleProxy:
    """Test kodundaki `import modul` ifadelerini yapıştırılan kaynak koda bağlayan vekil modül."""

    def __init__(self, env: Dict[str, Any]) -> None:
        object.__setattr__(self, "_env", env)

    def __getattr__(self, name: str) -> Any:
        env = object.__getattribute__(self, "_env")
        if name in env:
            return env[name]
        if name.startswith("__"):
            raise AttributeError(name)
        return self  # paket.modul.fonksiyon zinciri


def _is_external_module(mod_name: str, names: List[str], env: Dict[str, Any]) -> bool:
    """Modül gerçekten kurulu bir kütüphane mi (True), yoksa kullanıcının kendi modülü mü (False)?"""
    try:
        mod = importlib.import_module(mod_name)
    except BaseException:
        return False
    for name in names:
        if name == "*" or hasattr(mod, name):
            continue
        try:
            importlib.import_module(f"{mod_name}.{name}")
        except BaseException:
            if name in env:
                return False
    return True


class _TestImportRewriter(ast.NodeTransformer):
    """Test dosyasındaki kullanıcı modülü import'larını kaynak kod ad alanına yönlendirir.

    Gerçek test dosyaları `from hesap import topla` gibi satırlar içerir; kaynak kod
    metin olarak verildiği için bu modül diskte yoktur. Kurulu olmayan modüller
    kullanıcı modülü sayılır ve isimler doğrudan kaynak kod ad alanından çözülür.
    """

    def __init__(self, env: Dict[str, Any]) -> None:
        self._env = env
        self.rewritten: List[str] = []

    @staticmethod
    def _bind(target: str, source: str) -> ast.stmt:
        return ast.Assign(
            targets=[ast.Name(id=target, ctx=ast.Store())],
            value=ast.Name(id=source, ctx=ast.Load()),
        )

    def visit_Import(self, node: ast.Import) -> Any:
        keep: List[ast.alias] = []
        out: List[ast.stmt] = []
        for alias in node.names:
            if _is_external_module(alias.name, [], self._env):
                keep.append(alias)
                continue
            self.rewritten.append(alias.name)
            out.append(self._bind(alias.asname or alias.name.split(".")[0], "__rl_user_module__"))
        result: List[ast.stmt] = ([ast.Import(names=keep)] if keep else []) + out
        return [ast.copy_location(n, node) for n in result]

    def visit_ImportFrom(self, node: ast.ImportFrom) -> Any:
        names = [a.name for a in node.names]
        if node.level == 0 and node.module and _is_external_module(node.module, names, self._env):
            return node
        self.rewritten.append(("." * node.level) + (node.module or ""))
        out: List[ast.stmt] = []
        for alias in node.names:
            if alias.name == "*":
                continue
            source = alias.name if alias.name in self._env else "__rl_user_module__"
            target = alias.asname or alias.name
            if target != source:
                out.append(self._bind(target, source))
        if not out:
            out.append(ast.Pass())
        return [ast.copy_location(n, node) for n in out]


def _unwrap_fixture(obj: Any) -> Any:
    """@pytest.fixture ile sarılmış nesnenin altındaki gerçek fonksiyonu döner (yoksa None)."""
    getter = getattr(obj, "_get_wrapped_function", None)
    if callable(getter):
        try:
            return getter()
        except Exception:
            return None
    wrapped = getattr(obj, "__pytest_wrapped__", None)
    if wrapped is not None:
        return getattr(wrapped, "obj", None)
    if hasattr(obj, "_pytestfixturefunction"):
        return getattr(obj, "__wrapped__", obj)
    return None


class _FixtureContext:
    """capsys, monkeypatch, tmp_path ve kullanıcı tanımlı @pytest.fixture çözücüsü."""

    def __init__(self, env: Dict[str, Any], out_stream: _BoundedStringIO) -> None:
        self._env = env
        self._out = out_stream
        self._cache: Dict[str, Any] = {}
        self._finalizers: List[Any] = []

    def resolve(self, name: str, depth: int = 0) -> Any:
        if name in self._cache:
            return self._cache[name]
        if depth > 8:
            raise RecursionError(f"fixture '{name}' döngüsel bağımlılık içeriyor")
        if name == "capsys":
            val: Any = _MiniCapsys(self._out)
        elif name == "monkeypatch":
            import pytest

            val = pytest.MonkeyPatch()
            self._finalizers.append(val.undo)
        elif name in ("tmp_path", "tmpdir"):
            tmp = tempfile.mkdtemp(prefix="rl_sandbox_")
            val = Path(tmp)
            self._finalizers.append(lambda: shutil.rmtree(tmp, ignore_errors=True))
        else:
            fx_fn = _unwrap_fixture(self._env.get(name))
            if fx_fn is None:
                raise NameError(f"fixture '{name}' bulunamadı")
            kwargs = {p: self.resolve(p, depth + 1) for p in inspect.signature(fx_fn).parameters}
            produced = fx_fn(**kwargs)
            if inspect.isgenerator(produced):
                val = next(produced)
                self._finalizers.append(lambda: next(produced, None))
            else:
                val = produced
        self._cache[name] = val
        return val

    def close(self) -> None:
        for fin in reversed(self._finalizers):
            try:
                fin()
            except BaseException:
                pass


def _parametrize_cases(fn: Any) -> List[Tuple[str, Dict[str, Any]]]:
    """@pytest.mark.parametrize işaretlerini (etiket, argümanlar) listesine açar."""
    cases: List[Tuple[str, Dict[str, Any]]] = [("", {})]
    for mark in getattr(fn, "pytestmark", []) or []:
        if getattr(mark, "name", "") != "parametrize" or len(getattr(mark, "args", ())) < 2:
            continue
        raw_names, raw_values = mark.args[0], mark.args[1]
        names = (
            [x.strip() for x in raw_names.split(",") if x.strip()]
            if isinstance(raw_names, str)
            else [str(x) for x in raw_names]
        )
        expanded: List[Tuple[str, Dict[str, Any]]] = []
        for label, base in cases:
            for idx, vals in enumerate(list(raw_values)):
                if type(vals).__name__ == "ParameterSet":
                    vals = vals.values if len(names) > 1 else vals.values[0]
                bound = {names[0]: vals} if len(names) == 1 else dict(zip(names, vals))
                expanded.append((f"{label}-{idx}" if label else str(idx), {**base, **bound}))
        cases = expanded
    return cases


def _skip_or_xfail(fn: Any) -> Tuple[bool, bool]:
    skip = False
    xfail = False
    for mark in getattr(fn, "pytestmark", []) or []:
        m_name = getattr(mark, "name", "")
        m_args = getattr(mark, "args", ())
        if m_name == "skip":
            skip = True
        elif m_name == "skipif" and m_args and not isinstance(m_args[0], str) and bool(m_args[0]):
            skip = True
        elif m_name == "xfail":
            xfail = True
    if getattr(fn, "__unittest_skip__", False):
        skip = True
    return skip, xfail


def _classify_test_exception(exc: BaseException) -> str:
    type_name = type(exc).__name__
    if isinstance(exc, unittest.SkipTest) or type_name == "Skipped":
        return "skipped"
    if isinstance(exc, AssertionError):
        return "failed"
    if type_name in COMPILE_ERROR_TYPES:
        return "compile_error"
    return "error"


def _call_test_callable(
    fn: Any, bound_args: Dict[str, Any], env: Dict[str, Any], out_stream: _BoundedStringIO
) -> None:
    fixtures = _FixtureContext(env, out_stream)
    try:
        kwargs = dict(bound_args)
        for p_name, param in inspect.signature(fn).parameters.items():
            if p_name in kwargs or param.default is not inspect.Parameter.empty:
                continue
            if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                continue
            kwargs[p_name] = fixtures.resolve(p_name)
        result = fn(**kwargs)
        if inspect.iscoroutine(result):
            asyncio.run(result)
    finally:
        fixtures.close()


def _run_single_test(
    test_id: str,
    fn: Any,
    bound_args: Dict[str, Any],
    env: Dict[str, Any],
    out_stream: _BoundedStringIO,
    before: Any = None,
    after: Any = None,
) -> Dict[str, str]:
    skip, xfail = _skip_or_xfail(fn)
    if skip:
        return {"name": test_id, "status": "skipped", "message": "skip işaretli"}
    status, message = "passed", ""
    try:
        if before is not None:
            before()
        _call_test_callable(fn, bound_args, env, out_stream)
    except BaseException as exc:
        status = _classify_test_exception(exc)
        message = f"{type(exc).__name__}: {exc}"[:300]
    finally:
        if after is not None:
            try:
                after()
            except BaseException as exc:
                if status == "passed":
                    status, message = "error", f"teardown {type(exc).__name__}: {exc}"[:300]
    if xfail and status in ("failed", "error"):
        status, message = "passed", f"xfail: {message}"
    return {"name": test_id, "status": status, "message": message}


def _optional_hook(obj: Any, names: Tuple[str, ...], arg: Any = None) -> Any:
    """setUp / setup_method gibi isteğe bağlı kanca fonksiyonunu çağrılabilir olarak döner."""
    for name in names:
        hook = getattr(obj, name, None)
        if callable(hook):
            def _runner(h: Any = hook) -> None:
                try:
                    takes_arg = len(inspect.signature(h).parameters) >= 1
                except (TypeError, ValueError):
                    takes_arg = False
                if takes_arg and arg is not None:
                    h(arg)
                else:
                    h()

            return _runner
    return None


def _run_test_class(
    cls_name: str,
    cls: type,
    env: Dict[str, Any],
    out_stream: _BoundedStringIO,
    selected: Optional[Set[str]],
) -> List[Dict[str, str]]:
    """unittest.TestCase alt sınıflarını ve pytest tarzı Test* sınıflarını çalıştırır."""
    results: List[Dict[str, str]] = []
    is_unittest = issubclass(cls, unittest.TestCase)
    method_names = [m for m in dir(cls) if m.startswith("test") and callable(getattr(cls, m, None))]
    wanted = [m for m in method_names if selected is None or any(
        s == f"{cls_name}::{m}" or s.startswith(f"{cls_name}::{m}[") for s in selected
    )]
    if not wanted:
        return results

    class_error = ""
    try:
        hook = _optional_hook(cls, ("setUpClass", "setup_class"))
        if hook is not None:
            hook()
    except BaseException as exc:
        class_error = f"{type(exc).__name__}: {exc}"[:300]

    for m_name in wanted:
        base_id = f"{cls_name}::{m_name}"
        if class_error:
            results.append({"name": base_id, "status": "error", "message": f"setUpClass {class_error}"})
            continue
        try:
            instance = cls(m_name) if is_unittest else cls()
        except BaseException as exc:
            results.append(
                {"name": base_id, "status": _classify_test_exception(exc), "message": f"{type(exc).__name__}: {exc}"[:300]}
            )
            continue
        method = getattr(instance, m_name)
        before = _optional_hook(instance, ("setUp", "setup_method"), method)
        teardown = _optional_hook(instance, ("tearDown", "teardown_method"), method)

        def _after(inst: Any = instance, td: Any = teardown) -> None:
            try:
                if td is not None:
                    td()
            finally:
                cleanups = getattr(inst, "doCleanups", None)
                if callable(cleanups):
                    cleanups()

        for label, bound in _parametrize_cases(method):
            test_id = f"{base_id}[{label}]" if label else base_id
            if selected is not None and test_id not in selected:
                continue
            results.append(_run_single_test(test_id, method, bound, env, out_stream, before, _after))

    try:
        hook = _optional_hook(cls, ("tearDownClass", "teardown_class"))
        if hook is not None:
            hook()
    except BaseException:
        pass
    return results


def _collect_and_run_tests(
    test_tree: ast.Module,
    env: Dict[str, Any],
    out_stream: _BoundedStringIO,
    selected: Optional[Set[str]],
) -> List[Dict[str, str]]:
    """Üst düzey test_* fonksiyonlarını, Test* sınıflarını ve unittest.TestCase'leri keşfedip koşturur."""
    results: List[Dict[str, str]] = []
    ordered_names: List[str] = []
    for stmt in test_tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if stmt.name not in ordered_names:
                ordered_names.append(stmt.name)

    for name in ordered_names:
        obj = env.get(name)
        if isinstance(obj, type):
            if issubclass(obj, unittest.TestCase) or name.startswith("Test"):
                results.extend(_run_test_class(name, obj, env, out_stream, selected))
            continue
        if not name.startswith("test") or not callable(obj) or _unwrap_fixture(obj) is not None:
            continue
        for label, bound in _parametrize_cases(obj):
            test_id = f"{name}[{label}]" if label else name
            if selected is not None and test_id not in selected:
                continue
            results.append(_run_single_test(test_id, obj, bound, env, out_stream))
    return results


def _tests_payload(
    results: List[Dict[str, str]],
    out_stream: _BoundedStringIO,
    executed_lines: Set[int],
    line_hits: Dict[int, int],
    executed_branches: Set[str],
    branch_distances: Dict[str, float],
    start_ns: int,
    rewritten_imports: Optional[List[str]] = None,
    syntax_error: Optional[str] = None,
) -> Dict[str, Any]:
    counts = {k: 0 for k in ("passed", "failed", "error", "compile_error", "skipped")}
    for item in results:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    bad = [r for r in results if r["status"] in ("failed", "error", "compile_error")]
    failures = [f"{r['name']}: {r['message']}" for r in bad]
    if syntax_error:
        exc_type: Optional[str] = "SyntaxError"
    elif counts["failed"]:
        exc_type = "AssertionError"
    elif bad:
        exc_type = "TestError"
    else:
        exc_type = None
    return {
        "ok": not bad and syntax_error is None,
        "timed_out": False,
        "syntax_error": syntax_error,
        "exception_type": exc_type,
        "exception_msg": "; ".join(failures[:3]) if failures else syntax_error,
        "return_value_repr": None,
        "stdout_text": out_stream.getvalue(),
        "executed_lines": sorted(executed_lines),
        "line_hits": line_hits,
        "executed_branches": sorted(executed_branches),
        "branch_distances": branch_distances,
        "test_failures": failures,
        "test_results": results,
        "tests_run": len(results) - counts["skipped"],
        "tests_passed": counts["passed"],
        "tests_failed": counts["failed"],
        "tests_errors": counts["error"],
        "tests_compile_errors": counts["compile_error"],
        "tests_skipped": counts["skipped"],
        "rewritten_imports": rewritten_imports or [],
        "duration_ms": round((time.perf_counter_ns() - start_ns) / 1_000_000, 3),
    }


def _run_tests_mode(
    task: Dict[str, Any],
    top_level_fn_names: List[str],
    env: Dict[str, Any],
    out_stream: _BoundedStringIO,
    executed_lines: Set[int],
    line_hits: Dict[int, int],
    executed_branches: Set[str],
    branch_distances: Dict[str, float],
    start_ns: int,
) -> Dict[str, Any]:
    test_code = task.get("test_code", "") or ""
    select = task.get("select_tests")
    selected: Optional[Set[str]] = set(select) if select is not None else None
    trace = (out_stream, executed_lines, line_hits, executed_branches, branch_distances, start_ns)

    if not test_code.strip():
        return _tests_payload([], *trace)

    try:
        test_tree = ast.parse(test_code, filename=TEST_CODE_FILENAME)
    except SyntaxError as exc:
        return _tests_payload(
            [{"name": MODULE_LEVEL_TEST_ID, "status": "compile_error", "message": f"SyntaxError: {exc.msg}"}],
            *trace,
            syntax_error=f"Test kodu sözdizimi hatası (Satır {exc.lineno}): {exc.msg}",
        )

    rewriter = _TestImportRewriter(env)
    test_tree = rewriter.visit(test_tree)
    ast.fix_missing_locations(test_tree)
    env["__rl_user_module__"] = _UserModuleProxy(env)

    try:
        exec(compile(test_tree, TEST_CODE_FILENAME, "exec"), env, env)
    except BaseException as exc:
        return _tests_payload(
            [{
                "name": MODULE_LEVEL_TEST_ID,
                "status": _classify_test_exception(exc) if not isinstance(exc, unittest.SkipTest) else "skipped",
                "message": f"{type(exc).__name__}: {exc}"[:300],
            }],
            *trace,
            rewritten_imports=rewriter.rewritten,
        )

    results = _collect_and_run_tests(test_tree, env, out_stream, selected)

    if not results and (selected is None or selected & {"check", MODULE_LEVEL_TEST_ID}):
        candidate_name = task.get("entry_point") or (top_level_fn_names[-1] if top_level_fn_names else None)
        if callable(env.get("check")) and candidate_name and callable(env.get(candidate_name)):
            # HumanEval biçimi: def check(candidate)
            results.append(
                _run_single_test("check", lambda: env["check"](env[candidate_name]), {}, env, out_stream)
            )
        elif any(
            not isinstance(
                st,
                (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Pass,
                 ast.Assign, ast.AnnAssign, ast.AugAssign),
            )
            and not (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant))
            for st in test_tree.body
        ):
            # Düz assert betiği: modül düzeyi ifadeler hatasız çalıştıysa tek test sayılır
            results.append({"name": MODULE_LEVEL_TEST_ID, "status": "passed", "message": ""})

    return _tests_payload(results, *trace, rewritten_imports=rewriter.rewritten)


def _execute_task_in_worker(task: Dict[str, Any]) -> Dict[str, Any]:
    """Alt süreç içinde tek bir görevi (call_function veya run_tests) izole yürütür."""
    mode = task.get("mode", "call_function")
    code = task.get("code", "")
    start_ns = time.perf_counter_ns()

    cached = _WORKER_COMPILE_CACHE.get(code)
    if cached is not None:
        compiled_user, top_level_fn_names = cached
    else:
        try:
            raw_tree = ast.parse(code, filename=USER_CODE_FILENAME)
        except SyntaxError as exc:
            return {
                "ok": False,
                "timed_out": False,
                "syntax_error": f"Satır {exc.lineno}: {exc.msg}",
                "exception_type": "SyntaxError",
                "exception_msg": str(exc),
                "return_value_repr": None,
                "stdout_text": "",
                "executed_lines": [],
                "line_hits": {},
                "executed_branches": [],
                "branch_distances": {},
                "duration_ms": round((time.perf_counter_ns() - start_ns) / 1_000_000, 3),
            }

        top_level_fn_names = [
            n.name
            for n in raw_tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        inst_tree = _BranchInstrumentor().visit(raw_tree)
        ast.fix_missing_locations(inst_tree)
        compiled_user = compile(inst_tree, USER_CODE_FILENAME, "exec")
        if len(_WORKER_COMPILE_CACHE) > 256:
            _WORKER_COMPILE_CACHE.clear()
        _WORKER_COMPILE_CACHE[code] = (compiled_user, top_level_fn_names)

    executed_lines: Set[int] = set()
    line_hits: Dict[int, int] = {}
    executed_branches: Set[str] = set()
    branch_distances: Dict[str, float] = {}

    def _tracer(frame, event, arg):
        if frame.f_code.co_filename == USER_CODE_FILENAME:
            if event == "line":
                ln = frame.f_lineno
                executed_lines.add(ln)
                line_hits[ln] = line_hits.get(ln, 0) + 1
            return _tracer
        return None

    out_stream = _BoundedStringIO()
    old_stdout, old_stderr, old_stdin = sys.stdout, sys.stderr, sys.stdin
    old_trace = sys.gettrace()

    safe_builtins = dict(builtins.__dict__)
    safe_builtins["input"] = _safe_input_factory()
    env: Dict[str, Any] = {"__builtins__": safe_builtins, "__name__": "__sandbox__"}
    env.update(_make_trace_helpers(executed_branches, branch_distances))

    try:
        sys.stdout = out_stream
        sys.stderr = _BoundedStringIO()
        sys.stdin = io.StringIO("1\n2\n3\ntest\n")
        sys.settrace(_tracer)
        exec(compiled_user, env, env)

        if mode == "call_function":
            return _run_call_mode(
                task, env, out_stream, executed_lines, line_hits, executed_branches, branch_distances, start_ns
            )
        return _run_tests_mode(
            task,
            top_level_fn_names,
            env,
            out_stream,
            executed_lines,
            line_hits,
            executed_branches,
            branch_distances,
            start_ns,
        )
    except BaseException as exc:
        return {
            "ok": False,
            "timed_out": False,
            "syntax_error": None,
            "exception_type": type(exc).__name__,
            "exception_msg": str(exc),
            "return_value_repr": None,
            "stdout_text": out_stream.getvalue(),
            "executed_lines": sorted(executed_lines),
            "line_hits": line_hits,
            "executed_branches": sorted(executed_branches),
            "branch_distances": branch_distances,
            "duration_ms": round((time.perf_counter_ns() - start_ns) / 1_000_000, 3),
        }
    finally:
        sys.settrace(old_trace)
        sys.stdout, sys.stderr, sys.stdin = old_stdout, old_stderr, old_stdin


def _run_pipe_worker() -> None:
    """Alt süreç IPC döngüsü: ayrılmış ham boru üzerinden base64+pickle çerçeveleri işler."""
    comm_in = os.fdopen(os.dup(0), "rb")
    comm_out = os.fdopen(os.dup(1), "wb", buffering=0)

    devnull_out = open(os.devnull, "w", encoding="utf-8")
    sys.stdout = devnull_out
    sys.stderr = devnull_out

    comm_out.write(b"READY\n")

    while True:
        line = comm_in.readline()
        if not line:
            break
        stripped = line.strip()
        if not stripped:
            continue
        if stripped == b"QUIT":
            break
        req_id, task = pickle.loads(base64.b64decode(stripped))
        res = _execute_task_in_worker(task)
        payload = base64.b64encode(pickle.dumps((req_id, res))) + b"\n"
        comm_out.write(payload)


class SandboxRunner:
    """Timeout korumalı, kalıcı ve otomatik yeniden başlatılabilir izole alt süreç yöneticisi."""

    _shared_instance: Optional["SandboxRunner"] = None
    _instance_lock = threading.Lock()

    def __init__(self, default_timeout_sec: float = 0.8) -> None:
        self._default_timeout = default_timeout_sec
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._resp_queue: Optional[queue.Queue] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._work_dir: Optional[str] = None

    @classmethod
    def get_shared(cls) -> "SandboxRunner":
        """Uygulama genelinde süreç başlatma maliyetini sıfırlayan Singleton erişim noktası."""
        with cls._instance_lock:
            if cls._shared_instance is None:
                cls._shared_instance = cls(default_timeout_sec=0.8)
            return cls._shared_instance

    def _ensure_worker(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        self._cleanup_worker()

        env = dict(os.environ)
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = (
            f"{PROJECT_ROOT}{os.pathsep}{existing_pp}" if existing_pp else PROJECT_ROOT
        )

        self._resp_queue = queue.Queue()
        self._proc = subprocess.Popen(
            [sys.executable, "-u", "-m", "app.services.sandbox_runner", "--worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            # Kullanıcı kodunun göreli yollu dosya yazımları proje klasörünü kirletmesin
            cwd=self._ensure_work_dir(),
            env=env,
        )
        proc_ref = self._proc
        q_ref = self._resp_queue

        def _reader() -> None:
            assert proc_ref.stdout is not None
            try:
                while True:
                    line = proc_ref.stdout.readline()
                    if not line:
                        break
                    stripped = line.strip()
                    if not stripped:
                        continue
                    if stripped == b"READY":
                        q_ref.put(("__READY__", None))
                        continue
                    try:
                        item = pickle.loads(base64.b64decode(stripped))
                        q_ref.put(item)
                    except Exception:
                        continue
            except Exception:
                pass
            finally:
                q_ref.put(("__EOF__", None))

        self._reader_thread = threading.Thread(target=_reader, daemon=True)
        self._reader_thread.start()

        # Yeni alt sürecin Python import/başlatma aşamasını tamamlamasını bekle
        try:
            sig_id, _ = self._resp_queue.get(timeout=5.0)
            if sig_id != "__READY__":
                self._cleanup_worker()
        except queue.Empty:
            self._cleanup_worker()

    def _ensure_work_dir(self) -> str:
        if self._work_dir is None or not os.path.isdir(self._work_dir):
            self._work_dir = tempfile.mkdtemp(prefix="rl_sandbox_cwd_")
        return self._work_dir

    def _cleanup_worker(self) -> None:
        if self._proc is not None:
            try:
                if self._proc.poll() is None:
                    self._proc.kill()
                self._proc.wait(timeout=1.0)
            except Exception:
                pass
            for stream in (self._proc.stdin, self._proc.stdout):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
            self._proc = None
        self._resp_queue = None
        self._reader_thread = None

    def close(self) -> None:
        """İşçi alt sürecini güvenli şekilde kapatır."""
        with self._lock:
            if self._proc is not None and self._proc.poll() is None and self._proc.stdin is not None:
                try:
                    self._proc.stdin.write(b"QUIT\n")
                    self._proc.stdin.flush()
                    self._proc.wait(timeout=0.5)
                except Exception:
                    pass
            self._cleanup_worker()
            if self._work_dir is not None:
                shutil.rmtree(self._work_dir, ignore_errors=True)
                self._work_dir = None

    def _dispatch(self, task: Dict[str, Any], timeout_sec: Optional[float] = None) -> Dict[str, Any]:
        timeout = timeout_sec if timeout_sec is not None else self._default_timeout
        start_ns = time.perf_counter_ns()

        with self._lock:
            self._ensure_worker()
            assert self._proc is not None and self._proc.stdin is not None
            assert self._resp_queue is not None

            req_id = uuid.uuid4().hex
            frame = base64.b64encode(pickle.dumps((req_id, task))) + b"\n"
            try:
                self._proc.stdin.write(frame)
                self._proc.stdin.flush()
            except Exception:
                self._cleanup_worker()
                self._ensure_worker()
                assert self._proc is not None and self._proc.stdin is not None
                assert self._resp_queue is not None
                self._proc.stdin.write(frame)
                self._proc.stdin.flush()

            deadline = time.perf_counter() + timeout
            while True:
                remaining = max(0.005, deadline - time.perf_counter())
                try:
                    resp_id, raw_result = self._resp_queue.get(timeout=remaining)
                    if resp_id == "__EOF__":
                        elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000, 3)
                        self._cleanup_worker()
                        return {
                            "ok": False,
                            "timed_out": False,
                            "syntax_error": None,
                            "exception_type": "WorkerTerminatedError",
                            "exception_msg": "Alt süreç beklenmedik biçimde sonlandı (os._exit vb.).",
                            "return_value_repr": None,
                            "stdout_text": "",
                            "executed_lines": [],
                            "line_hits": {},
                            "executed_branches": [],
                            "branch_distances": {},
                            "duration_ms": elapsed_ms,
                        }
                    if resp_id == req_id and raw_result is not None:
                        return raw_result
                except queue.Empty:
                    elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000, 3)
                    self._cleanup_worker()
                    return {
                        "ok": False,
                        "timed_out": True,
                        "syntax_error": None,
                        "exception_type": "TimeoutError",
                        "exception_msg": f"Çalıştırma süresi {timeout:.2f} sn sınırını aştı (Sonsuz döngü koruması).",
                        "return_value_repr": None,
                        "stdout_text": "",
                        "executed_lines": [],
                        "line_hits": {},
                        "executed_branches": [],
                        "branch_distances": {},
                        "duration_ms": elapsed_ms,
                    }

    def run_function_call(
        self,
        code: str,
        entry_point: str,
        args: Tuple[Any, ...] = (),
        kwargs: Optional[Dict[str, Any]] = None,
        args_code: Optional[str] = None,
        timeout_sec: Optional[float] = None,
        call_kind: str = "function",
        ctor_arity: int = 0,
    ) -> Tuple[ExecutionResult, Dict[str, Any]]:
        """Tek bir fonksiyon / sınıf metodu çağrısını alt süreçte koşturur ve izleme detaylarını döner."""
        raw = self._dispatch(
            {
                "mode": "call_function",
                "code": code,
                "entry_point": entry_point,
                "args": args,
                "kwargs": kwargs or {},
                "args_code": args_code,
                "call_kind": call_kind,
                "ctor_arity": ctor_arity,
            },
            timeout_sec=timeout_sec,
        )
        dist_map: Dict[str, float] = raw.get("branch_distances", {})
        result = ExecutionResult(
            ok=raw["ok"],
            timed_out=raw.get("timed_out", False),
            syntax_error=raw.get("syntax_error"),
            exception_type=raw.get("exception_type"),
            exception_msg=raw.get("exception_msg"),
            return_value_repr=raw.get("return_value_repr"),
            stdout_text=raw.get("stdout_text", ""),
            executed_lines=raw.get("executed_lines", []),
            executed_branches=raw.get("executed_branches", []),
            branch_distances=list(dist_map.values()),
            duration_ms=raw.get("duration_ms", 0.0),
        )
        return result, raw

    def run_code_and_tests(
        self,
        code: str,
        test_code: str = "",
        timeout_sec: Optional[float] = None,
        select_tests: Optional[List[str]] = None,
        entry_point: Optional[str] = None,
    ) -> Tuple[ExecutionResult, Dict[str, Any]]:
        """Kaynak kodu ve test kodunu (pytest, unittest veya düz assert) birlikte alt süreçte çalıştırır.

        select_tests verilirse yalnızca bu kimliklere sahip testler koşturulur (mutasyon analizi).
        """
        raw = self._dispatch(
            {
                "mode": "run_tests",
                "code": code,
                "test_code": test_code,
                "select_tests": select_tests,
                "entry_point": entry_point,
            },
            timeout_sec=timeout_sec,
        )
        result = ExecutionResult(
            ok=raw["ok"],
            timed_out=raw.get("timed_out", False),
            syntax_error=raw.get("syntax_error"),
            exception_type=raw.get("exception_type"),
            exception_msg=raw.get("exception_msg"),
            return_value_repr=raw.get("return_value_repr"),
            stdout_text=raw.get("stdout_text", ""),
            executed_lines=raw.get("executed_lines", []),
            executed_branches=raw.get("executed_branches", []),
            duration_ms=raw.get("duration_ms", 0.0),
        )
        return result, raw


if __name__ == "__main__" and "--worker" in sys.argv:
    _run_pipe_worker()
