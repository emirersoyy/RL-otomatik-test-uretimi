"""İzole Alt Süreç Çalıştırıcı (SandboxRunner - K1-1).

Kullanıcı kodlarını, RL aday girdilerini ve AST mutantlarını FastAPI ana sürecinden
tamamen izole bir Python alt sürecinde (subprocess.Popen kalıcı işçi) katı zaman
aşımı (timeout), bellek/stdout sınırı ve otomatik yeniden başlatma korumasıyla çalıştırır.
Windows'ta multiprocessing.Queue bozulması ve spawn __main__ sorunlarından %100 muaftır.
"""

from __future__ import annotations

import ast
import base64
import builtins
import inspect
import io
import math
import os
import pickle
import queue
import subprocess
import sys
import threading
import time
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

    fn = env.get(entry_point)
    if not callable(fn):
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
    ret_val = fn(*eval(args_code, env, env)) if args_code is not None else fn(*args, **kwargs)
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


def _run_tests_mode(
    test_code: str,
    top_level_fn_names: List[str],
    env: Dict[str, Any],
    out_stream: _BoundedStringIO,
    executed_lines: Set[int],
    line_hits: Dict[int, int],
    executed_branches: Set[str],
    branch_distances: Dict[str, float],
    start_ns: int,
) -> Dict[str, Any]:
    if not test_code.strip():
        return {
            "ok": True,
            "timed_out": False,
            "syntax_error": None,
            "exception_type": None,
            "exception_msg": None,
            "return_value_repr": None,
            "stdout_text": out_stream.getvalue(),
            "executed_lines": sorted(executed_lines),
            "line_hits": line_hits,
            "executed_branches": sorted(executed_branches),
            "branch_distances": branch_distances,
            "test_failures": [],
            "tests_run": 0,
            "tests_passed": 0,
            "duration_ms": round((time.perf_counter_ns() - start_ns) / 1_000_000, 3),
        }

    try:
        test_tree = ast.parse(test_code, filename=TEST_CODE_FILENAME)
    except SyntaxError as exc:
        return {
            "ok": False,
            "timed_out": False,
            "syntax_error": f"Test kodu sözdizimi hatası (Satır {exc.lineno}): {exc.msg}",
            "exception_type": "SyntaxError",
            "exception_msg": str(exc),
            "return_value_repr": None,
            "stdout_text": out_stream.getvalue(),
            "executed_lines": sorted(executed_lines),
            "line_hits": line_hits,
            "executed_branches": sorted(executed_branches),
            "branch_distances": branch_distances,
            "test_failures": [f"SyntaxError: {exc.msg}"],
            "tests_run": 0,
            "tests_passed": 0,
            "duration_ms": round((time.perf_counter_ns() - start_ns) / 1_000_000, 3),
        }

    exec(compile(test_tree, TEST_CODE_FILENAME, "exec"), env, env)
    test_fns = [(name, obj) for name, obj in list(env.items()) if name.startswith("test_") and callable(obj)]
    failures: List[str] = []
    passed = 0

    for t_name, t_fn in test_fns:
        call_kwargs = {"capsys": _MiniCapsys(out_stream)} if "capsys" in inspect.signature(t_fn).parameters else {}
        try:
            t_fn(**call_kwargs)
            passed += 1
        except BaseException as t_exc:
            failures.append(f"{t_name}: {type(t_exc).__name__}: {t_exc}")

    if not test_fns and callable(env.get("check")) and top_level_fn_names and top_level_fn_names[-1] in env:
        test_fns.append(("check", env["check"]))
        try:
            env["check"](env[top_level_fn_names[-1]])
            passed += 1
        except BaseException as c_exc:
            failures.append(f"check: {type(c_exc).__name__}: {c_exc}")

    return {
        "ok": len(failures) == 0,
        "timed_out": False,
        "syntax_error": None,
        "exception_type": "AssertionError" if failures else None,
        "exception_msg": "; ".join(failures[:3]) if failures else None,
        "return_value_repr": None,
        "stdout_text": out_stream.getvalue(),
        "executed_lines": sorted(executed_lines),
        "line_hits": line_hits,
        "executed_branches": sorted(executed_branches),
        "branch_distances": branch_distances,
        "test_failures": failures,
        "tests_run": len(test_fns),
        "tests_passed": passed,
        "duration_ms": round((time.perf_counter_ns() - start_ns) / 1_000_000, 3),
    }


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
            task.get("test_code", ""),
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
            cwd=PROJECT_ROOT,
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
    ) -> Tuple[ExecutionResult, Dict[str, Any]]:
        """Tek bir fonksiyon çağrısını izole alt süreçte koşturur ve izleme detaylarını döner."""
        raw = self._dispatch(
            {
                "mode": "call_function",
                "code": code,
                "entry_point": entry_point,
                "args": args,
                "kwargs": kwargs or {},
                "args_code": args_code,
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
    ) -> Tuple[ExecutionResult, Dict[str, Any]]:
        """Kaynak kodu ve pytest/assert test kodunu birlikte izole alt süreçte çalıştırır."""
        raw = self._dispatch(
            {
                "mode": "run_tests",
                "code": code,
                "test_code": test_code,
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
