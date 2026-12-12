"""LLM'siz Tabular Q-Learning Otomatik Test Üretim Motoru ve Tahminleme Modülü (K1-2 & K1-3).

Bu servis hiçbir Büyük Dil Modeli (LLM) kullanmadan;
1. ASTSignatureExtractor ile fonksiyon imzasını, parametre bazlı sınır sabitlerini (c-1, c, c+1)
   ve yapısal string/liste desenlerini çıkarır.
2. QLearningTestGenerator ile 8 aksiyonlu MDP üzerinde epsilon-greedy Tabular Q-Learning
   koşturarak satır/dal kapsamasını ve dal yaklaşma ödülünü (ApproachBonus) maksimize eder.
3. Hem dönüş değerini (return) hem konsol çıktısını (capsys stdout) doğrulayan budanmış
   (Test Suite Minimization) gerçek pytest birim testleri üretir.
4. [K1-3 Opsiyonel] Radon/AST kod metrikleri ve RL doygunluk (elbow) noktasından
   Tahmini Hata Sayısı ve Optimum Test Sayısı hesaplar.
"""

from __future__ import annotations

import ast
import math
import random
import time
from dataclasses import dataclass, field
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
from app.services.coverage_service import CoverageService, StaticCoverageTargets
from app.services.sandbox_runner import SandboxRunner

ACTION_NAMES: Tuple[str, ...] = (
    "CONST_EXACT",
    "CONST_NEIGHBOR_LOW",
    "CONST_NEIGHBOR_HIGH",
    "ZERO_EMPTY",
    "NEGATIVE_EXTREME",
    "PERTURB_BEST",
    "STRUCTURAL_PATTERN",
    "RANDOM_TYPED",
)

COMBINATORIAL_HINTS = (
    "permut",
    "combin",
    "sub_set",
    "subset",
    "parenthes",
    "backtrack",
    "factorial",
    "fibonacci",
    "pattern",
    "triangle",
    "diamond",
    "pyramid",
    "sandglass",
    "floyd",
    "square",
    "arrow",
)


@dataclass
class ParamSpec:
    """Tek bir fonksiyon parametresinin AST'den çıkarılan tip ve sınır havuzu."""

    name: str
    kind: str  # int, float, str, bool, list_int, list_float, list_str, any
    is_vararg: bool = False
    has_default: bool = False
    default_val: Any = None
    bound_numbers: List[float] = field(default_factory=list)
    bound_strings: List[str] = field(default_factory=list)


@dataclass
class FunctionSignatureInfo:
    """Hedef fonksiyonun statik AST imza ve sabit analizi çıktısı."""

    entry_point: str
    params: List[ParamSpec]
    global_numbers: List[float]
    global_strings: List[str]
    modulo_constants: List[int]
    comparison_count: int
    has_return_value: bool
    has_print_call: bool
    is_combinatorial: bool


@dataclass
class CandidateRecord:
    """Başarıyla çalışan ve test paketi aday havuzuna giren tek bir girdi kaydı."""

    args: Tuple[Any, ...]
    args_key: str
    args_repr: List[str]
    return_repr: Optional[str]
    stdout_text: str
    covered_lines: Set[int]
    covered_branches: Set[str]
    action_name: str
    reward: float


class ASTSignatureExtractor:
    """Kaynak kodun AST ağacından parametre tiplerini ve sınır değer sabitlerini çıkarır."""

    def extract(self, code: str, preferred_entry: Optional[str] = None) -> FunctionSignatureInfo:
        tree = ast.parse(code)
        fn_nodes = [
            n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        if not fn_nodes:
            fn_nodes = [
                n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
        if not fn_nodes:
            raise ValueError("Kaynak kod içinde test edilecek bir fonksiyon (def) bulunamadı.")

        target_fn = fn_nodes[0]
        if preferred_entry:
            for cand in fn_nodes:
                if cand.name == preferred_entry:
                    target_fn = cand
                    break

        is_comb = self._detect_combinatorial(target_fn)
        param_map: Dict[str, ParamSpec] = {}
        ordered_params: List[ParamSpec] = []

        pos_args = list(target_fn.args.args)
        defaults = list(target_fn.args.defaults)
        default_offset = len(pos_args) - len(defaults)

        for idx, arg in enumerate(pos_args):
            if arg.arg in ("self", "cls"):
                continue
            kind = self._parse_annotation(arg.annotation)
            has_def = idx >= default_offset
            def_val = None
            if has_def:
                def_val = self._safe_literal(defaults[idx - default_offset])
                if kind == "any" and def_val is not None:
                    kind = self._kind_from_value(def_val)
            spec = ParamSpec(
                name=arg.arg,
                kind=kind,
                is_vararg=False,
                has_default=has_def,
                default_val=def_val,
            )
            param_map[arg.arg] = spec
            ordered_params.append(spec)

        if target_fn.args.vararg is not None:
            varg = target_fn.args.vararg
            vkind = self._parse_annotation(varg.annotation)
            if vkind == "any":
                vkind = "float"
            vspec = ParamSpec(name=varg.arg, kind=vkind, is_vararg=True)
            param_map[varg.arg] = vspec
            ordered_params.append(vspec)

        global_nums: Set[float] = set()
        global_strs: Set[str] = set()
        mod_consts: Set[int] = set()
        cmp_count = 0
        has_ret = False
        has_print = False

        self._mine_function_body(
            target_fn=target_fn,
            param_map=param_map,
            global_nums=global_nums,
            global_strs=global_strs,
            mod_consts=mod_consts,
        )

        for node in ast.walk(target_fn):
            if isinstance(node, ast.Compare):
                cmp_count += len(node.ops)
            elif isinstance(node, ast.Return) and node.value is not None:
                if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                    has_ret = True
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "print"
            ):
                has_print = True

        self._infer_unannotated_kinds(target_fn, param_map)

        return FunctionSignatureInfo(
            entry_point=target_fn.name,
            params=ordered_params,
            global_numbers=sorted(global_nums),
            global_strings=sorted(global_strs),
            modulo_constants=sorted(mod_consts),
            comparison_count=cmp_count,
            has_return_value=has_ret,
            has_print_call=has_print,
            is_combinatorial=is_comb,
        )

    def _detect_combinatorial(self, fn_node: ast.AST) -> bool:
        fn_name = getattr(fn_node, "name", "").lower()
        if any(h in fn_name for h in COMBINATORIAL_HINTS):
            return True
        nested_loops = 0
        has_self_call = False
        for sub in ast.walk(fn_node):
            if isinstance(sub, (ast.For, ast.While)):
                nested_loops += 1
            if (
                isinstance(sub, ast.Call)
                and isinstance(sub.func, ast.Name)
                and sub.func.id == getattr(fn_node, "name", "")
            ):
                has_self_call = True
        return has_self_call or nested_loops >= 2

    def _parse_annotation(self, ann: Optional[ast.AST]) -> str:
        if ann is None or not hasattr(ast, "unparse"):
            return "any"
        text = ast.unparse(ann).lower().replace("typing.", "")
        if text.startswith("list") or text.startswith("sequence") or text.startswith("iterable"):
            if "float" in text and "int" not in text:
                return "list_float"
            if "str" in text and "int" not in text:
                return "list_str"
            return "list_int"
        if "bool" in text:
            return "bool"
        if "float" in text:
            return "float"
        if "int" in text:
            return "int"
        if "str" in text:
            return "str"
        return "any"

    def _safe_literal(self, node: ast.AST) -> Any:
        try:
            return ast.literal_eval(node)
        except Exception:
            return None

    def _kind_from_value(self, val: Any) -> str:
        if isinstance(val, bool):
            return "bool"
        if isinstance(val, int):
            return "int"
        if isinstance(val, float):
            return "float"
        if isinstance(val, str):
            return "str"
        if isinstance(val, list):
            return "list_int"
        return "any"

    def _extract_number(self, node: ast.AST) -> Optional[float]:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(
            node.value, bool
        ):
            return float(node.value)
        if (
            isinstance(node, ast.UnaryOp)
            and isinstance(node.op, ast.USub)
            and isinstance(node.operand, ast.Constant)
            and isinstance(node.operand.value, (int, float))
        ):
            return -float(node.operand.value)
        return None

    def _mine_function_body(
        self,
        target_fn: ast.AST,
        param_map: Dict[str, ParamSpec],
        global_nums: Set[float],
        global_strs: Set[str],
        mod_consts: Set[int],
    ) -> None:
        docstring_node = None
        body = getattr(target_fn, "body", [])
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            docstring_node = body[0].value

        for node in ast.walk(target_fn):
            if node is docstring_node:
                continue

            if isinstance(node, ast.Constant):
                if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                    if abs(node.value) <= 1_000_000:
                        global_nums.add(float(node.value))
                elif isinstance(node.value, str) and len(node.value) <= 120:
                    global_strs.add(node.value)

            elif isinstance(node, ast.Dict):
                for k in node.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, str) and len(k.value) <= 16:
                        global_strs.add(k.value)

            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
                num = self._extract_number(node.right)
                if num is not None and 1 <= abs(int(num)) <= 10000:
                    mod_consts.add(abs(int(num)))
                    if isinstance(node.left, ast.Name) and node.left.id in param_map:
                        c_int = abs(int(num))
                        param_map[node.left.id].bound_numbers.extend(
                            [float(c_int), float(c_int * 2), float(c_int + 1)]
                        )

            elif isinstance(node, ast.Compare):
                self._bind_compare_constants(node, param_map)

    def _bind_compare_constants(
        self, node: ast.Compare, param_map: Dict[str, ParamSpec]
    ) -> None:
        pairs: List[Tuple[ast.AST, ast.AST]] = []
        if node.comparators:
            pairs.append((node.left, node.comparators[0]))
            pairs.append((node.comparators[0], node.left))

        for left_side, right_side in pairs:
            pname: Optional[str] = None
            is_len = False
            if isinstance(left_side, ast.Name) and left_side.id in param_map:
                pname = left_side.id
            elif (
                isinstance(left_side, ast.Call)
                and isinstance(left_side.func, ast.Name)
                and left_side.func.id == "len"
                and len(left_side.args) == 1
                and isinstance(left_side.args[0], ast.Name)
                and left_side.args[0].id in param_map
            ):
                pname = left_side.args[0].id
                is_len = True

            if pname is None:
                continue

            num = self._extract_number(right_side)
            if num is not None and not is_len:
                param_map[pname].bound_numbers.append(num)
            elif (
                isinstance(right_side, ast.Constant)
                and isinstance(right_side.value, str)
                and len(right_side.value) <= 40
            ):
                param_map[pname].bound_strings.append(right_side.value)

    def _infer_unannotated_kinds(
        self, target_fn: ast.AST, param_map: Dict[str, ParamSpec]
    ) -> None:
        for node in ast.walk(target_fn):
            if isinstance(node, ast.For) and isinstance(node.iter, ast.Name):
                spec = param_map.get(node.iter.id)
                if spec and spec.kind == "any":
                    spec.kind = "list_int"
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                spec = param_map.get(node.value.id)
                if spec and spec.kind == "any":
                    if node.attr in ("lower", "upper", "split", "strip", "replace", "isalpha", "isdigit"):
                        spec.kind = "str"
                    elif node.attr in ("append", "sort", "pop", "extend"):
                        spec.kind = "list_int"

        for spec in param_map.values():
            if spec.kind == "any":
                low_name = spec.name.lower()
                if any(k in low_name for k in ("str", "txt", "text", "word", "name", "email", "roman", "paren")):
                    spec.kind = "str"
                elif any(k in low_name for k in ("list", "arr", "nums", "numbers", "seq", "values", "ops")):
                    spec.kind = "list_int"
                elif spec.bound_strings:
                    spec.kind = "str"
                elif any(not float(x).is_integer() for x in spec.bound_numbers):
                    spec.kind = "float"
                else:
                    spec.kind = "int"


class _InputActionSynthesizer:
    """8 RL aksiyonunu parametre tiplerine ve AST sabitlerine göre somut Python girdilerine çevirir."""

    STRUCTURAL_STRINGS: Tuple[str, ...] = (
        "() (()) ((()))",
        "(()()) ()",
        "racecar",
        "aba",
        "Hello World 123!",
        "elma armut kiraz",
        "example@domain.com",
        "invalid_email",
        "MCMXCIV",
        "XIV",
        "abcabcbb",
        "a",
    )

    def __init__(self, sig: FunctionSignatureInfo, rng: random.Random) -> None:
        self._sig = sig
        self._rng = rng
        self._max_list_len = 3 if sig.is_combinatorial else 5
        self._max_small_int = 5 if sig.is_combinatorial else 14

    def generate_args(
        self,
        action_idx: int,
        best_records: Sequence[CandidateRecord],
    ) -> Tuple[Any, ...]:
        action = ACTION_NAMES[action_idx]

        if action == "PERTURB_BEST" and best_records:
            chosen = self._rng.choice(best_records)
            return self._perturb_tuple(chosen.args)

        built: List[Any] = []
        for spec in self._sig.params:
            if spec.is_vararg:
                count = 0 if action == "ZERO_EMPTY" else self._rng.randint(1, 3)
                for _ in range(count):
                    built.append(self._sample_for_param(spec, action))
            else:
                built.append(self._sample_for_param(spec, action))
        return tuple(built)

    def _numeric_pool_for(self, spec: ParamSpec) -> List[float]:
        pool: List[float] = []
        if spec.bound_numbers:
            pool.extend(spec.bound_numbers)
        else:
            for g in self._sig.global_numbers:
                if self._sig.is_combinatorial and abs(g) > self._max_small_int:
                    continue
                pool.append(g)
        for m in self._sig.modulo_constants:
            if not self._sig.is_combinatorial or m <= 400:
                pool.extend([float(m), float(m * 2), float(m * 5)])

        if spec.kind == "float":
            pool.extend([0.3, 0.5, 1.5, 18.0, 22.0, 27.0, 35.0, 50.0, 70.0, 85.0, 105.0, 170.0])
        else:
            if self._sig.is_combinatorial:
                pool.extend([1.0, 2.0, 3.0, 4.0])
            else:
                pool.extend([1.0, 2.0, 3.0, 5.0, 6.0, 7.0, 10.0, 28.0, 65.0, 96.0, 153.0, 2000.0, 2023.0, 2024.0])
        return pool or [1.0, 2.0, 5.0]

    def _string_pool_for(self, spec: ParamSpec) -> List[str]:
        short_globals = [s for s in self._sig.global_strings if len(s) <= 36]
        pool = list(spec.bound_strings) + short_globals
        if any("@" in s for s in self._sig.global_strings):
            pool.append("user@example.com")
        if any("(" in s or ")" in s for s in self._sig.global_strings):
            pool.append("(()()) ()")
        if len(short_globals) >= 2:
            joined = "".join(s for s in short_globals[:4] if len(s) <= 4)
            if joined:
                pool.append(joined)
        return [s for s in pool if s != ""] or ["test", "a", "Hello"]

    def _cast_num(self, val: float, as_float: bool) -> Any:
        if as_float:
            return round(float(val), 3)
        iv = int(round(val))
        if self._sig.is_combinatorial:
            return max(-1, min(self._max_small_int, iv))
        return iv

    def _sample_for_param(self, spec: ParamSpec, action: str) -> Any:
        kind = spec.kind
        if kind == "bool":
            return False if action in ("ZERO_EMPTY", "CONST_NEIGHBOR_LOW") else self._rng.choice([True, False])

        if kind in ("int", "float"):
            as_fl = kind == "float"
            pool = self._numeric_pool_for(spec)
            base = self._rng.choice(pool)
            if action == "CONST_EXACT":
                return self._cast_num(base, as_fl)
            if action == "CONST_NEIGHBOR_LOW":
                delta = self._rng.choice([0.05, 0.5, 1.0]) if as_fl else 1.0
                return self._cast_num(base - delta, as_fl)
            if action == "CONST_NEIGHBOR_HIGH":
                delta = self._rng.choice([0.05, 0.5, 1.0]) if as_fl else 1.0
                return self._cast_num(base + delta, as_fl)
            if action == "ZERO_EMPTY":
                return 0.0 if as_fl else 0
            if action == "NEGATIVE_EXTREME":
                neg = -abs(base) if base != 0 else -1.0
                if self._sig.is_combinatorial:
                    return -1.0 if as_fl else -1
                return self._cast_num(self._rng.choice([-1.0, -5.0, neg]), as_fl)
            if action == "STRUCTURAL_PATTERN":
                special = [0.25, 0.95, 3.5, 50.0, 72.0, 95.0, 170.0] if as_fl else [2, 6, 7, 12, 153, 1900, 2000, 2024]
                if self._sig.is_combinatorial:
                    special = [1, 2, 3, 4]
                return self._cast_num(self._rng.choice(special), as_fl)
            # RANDOM_TYPED
            hi = self._max_small_int if self._sig.is_combinatorial else 120
            return round(self._rng.uniform(-5.0, float(hi)), 2) if as_fl else self._rng.randint(-3, hi)

        if kind == "str":
            spool = self._string_pool_for(spec)
            if action == "ZERO_EMPTY":
                return ""
            if action == "CONST_EXACT":
                return self._rng.choice(spool)
            if action == "CONST_NEIGHBOR_LOW":
                s = self._rng.choice(spool)
                return s[:-1] if len(s) > 1 else "a"
            if action == "CONST_NEIGHBOR_HIGH":
                s = self._rng.choice(spool)
                return s + self._rng.choice(["a", "1", " ()"])
            if action == "NEGATIVE_EXTREME":
                return self._rng.choice(["   ", "!@#$%", "99999", "Z A B"])
            if action == "STRUCTURAL_PATTERN":
                return self._rng.choice(self.STRUCTURAL_STRINGS)
            # RANDOM_TYPED: AST ipucu olmadan saf rastgele karakter dizisi keşfi
            alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _"
            rlen = self._rng.randint(1, 10)
            return "".join(self._rng.choice(alphabet) for _ in range(rlen))

        if kind.startswith("list"):
            elem_kind = "float" if "float" in kind else ("str" if "str" in kind else "int")
            if action == "ZERO_EMPTY":
                return []
            if action == "CONST_NEIGHBOR_LOW":
                return [self._sample_list_elem(elem_kind, action)]
            if action == "NEGATIVE_EXTREME":
                return [-4, -1, 2] if elem_kind == "int" else ([-2.5, 0.0, 1.5] if elem_kind == "float" else ["z", "a"])
            if action == "STRUCTURAL_PATTERN":
                if elem_kind == "float":
                    return self._rng.choice([[1.0, 1.1, 3.0], [1.0, 5.0, 9.0], [2.0, 4.0, 6.0]])
                if elem_kind == "str":
                    return self._rng.choice([["xxx", "asd", "xxxAAA"], ["a", "b", "a"]])
                if self._sig.is_combinatorial:
                    return self._rng.choice([[1, 2], [1, 2, 3]])
                return self._rng.choice([[1, 2, -4, 5], [1, 1, 2, 3], [4, 2, 7, 1], [1, 8, 6, 2, 5, 4]])

            length = self._rng.randint(1, self._max_list_len)
            return [self._sample_list_elem(elem_kind, action) for _ in range(length)]

        return 1

    def _sample_list_elem(self, elem_kind: str, action: str) -> Any:
        if elem_kind == "str":
            return self._rng.choice(["a", "b", "xxx", "test", ""])
        if elem_kind == "float":
            return round(self._rng.uniform(-3.0, 12.0), 2)
        hi = 5 if self._sig.is_combinatorial else 15
        return self._rng.randint(-3, hi)

    def _perturb_tuple(self, args: Tuple[Any, ...]) -> Tuple[Any, ...]:
        if not args:
            return args
        out = list(args)
        idx = self._rng.randrange(len(out))
        val = out[idx]
        if isinstance(val, bool):
            out[idx] = not val
        elif isinstance(val, int):
            step = self._rng.choice([-2, -1, 1, 2, 5])
            cand = val + step
            if self._sig.is_combinatorial:
                cand = max(-1, min(self._max_small_int, cand))
            out[idx] = cand
        elif isinstance(val, float):
            factor_or_step = self._rng.choice(["add", "scale"])
            if factor_or_step == "scale" and val != 0:
                out[idx] = round(val * self._rng.choice([0.65, 0.85, 1.2, 1.45]), 3)
            else:
                out[idx] = round(val + self._rng.choice([-5.0, -1.0, -0.2, 0.2, 1.0, 10.0]), 3)
        elif isinstance(val, str):
            if not val:
                out[idx] = "a"
            elif self._rng.random() < 0.5 and len(val) > 1:
                out[idx] = val[::-1]
            else:
                out[idx] = val + self._rng.choice(["a", "()", " 1"])
        elif isinstance(val, list):
            copied = list(val)
            if not copied:
                copied.append(1)
            elif len(copied) < self._max_list_len and self._rng.random() < 0.5:
                copied.append(copied[-1])
            else:
                pos = self._rng.randrange(len(copied))
                if isinstance(copied[pos], (int, float)):
                    copied[pos] = copied[pos] + self._rng.choice([-3, -1, 1, 2])
            out[idx] = copied
        return tuple(out)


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
            sig = self._extractor.extract(code, preferred_entry=request.entry_point)
        except (SyntaxError, ValueError) as exc:
            err_msg = (
                f"Satır {exc.lineno}: {exc.msg}"
                if isinstance(exc, SyntaxError)
                else str(exc)
            )
            empty_cov = CoverageReport(
                compilation_ok=False,
                syntax_error=err_msg,
                lines=[],
                functions=[],
            )
            return RLCoverageResponse(
                entry_point=request.entry_point or "unknown",
                compilation_ok=False,
                syntax_error=err_msg,
                coverage_report=empty_cov,
                generation_time_ms=round((time.perf_counter_ns() - start_ns) / 1_000_000, 2),
            )

        rl_result = self._run_policy(
            code=code,
            sig=sig,
            targets=targets,
            episodes=request.episodes,
            steps_per_episode=request.steps_per_episode,
            alpha=request.alpha,
            gamma=request.gamma,
            epsilon_start=request.epsilon_start,
            epsilon_decay=request.epsilon_decay,
            seed=request.seed,
            timeout_sec=request.timeout_sec,
            use_q_learning=True,
        )

        # Aynı bütçeyle saf rastgele (RANDOM_TYPED) baseline karşılaştırması
        baseline_episodes = max(5, min(request.episodes, 25))
        rnd_result = self._run_policy(
            code=code,
            sig=sig,
            targets=targets,
            episodes=baseline_episodes,
            steps_per_episode=request.steps_per_episode,
            alpha=0.0,
            gamma=0.0,
            epsilon_start=1.0,
            epsilon_decay=1.0,
            seed=request.seed + 997,
            timeout_sec=request.timeout_sec,
            use_q_learning=False,
        )

        selected_records = self._minimize_test_suite(rl_result["records"], targets)
        test_cases, pytest_code = self._build_pytest_suite(sig.entry_point, selected_records)

        # Üretilen gerçek pytest paketini izole çalıştırarak kesin kapsama raporunu doğrula
        if pytest_code.strip():
            final_report = self._coverage.evaluate_code_with_tests(
                code=code,
                test_code=pytest_code,
                timeout_sec=max(1.0, request.timeout_sec * 2),
            )
        else:
            final_report = self._coverage.build_report_from_traces(
                code=code,
                targets=targets,
                executed_lines=rl_result["lines"],
                executed_branches=rl_result["branches"],
            )

        rl_line_cov = final_report.line_cover_rate
        rl_branch_cov = final_report.branch_cover_rate
        rnd_line_cov = rnd_result["line_pct"]
        rnd_branch_cov = rnd_result["branch_pct"]
        lift = round(max(rl_line_cov - rnd_line_cov, rl_branch_cov - rnd_branch_cov), 2)

        estimation = self._compute_optimal_estimation(
            code=code,
            sig=sig,
            episode_history=rl_result["history"],
            branch_cover_rate=rl_branch_cov,
            actual_test_count=len(test_cases),
        )

        elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000, 2)
        return RLCoverageResponse(
            entry_point=sig.entry_point,
            compilation_ok=True,
            syntax_error=None,
            cover_rate=rl_line_cov,
            branch_cover_rate=rl_branch_cov,
            random_baseline_cover_rate=rnd_line_cov,
            random_baseline_branch_rate=rnd_branch_cov,
            rl_coverage_lift=lift,
            test_count=len(test_cases),
            pytest_suite_code=pytest_code,
            test_cases=test_cases,
            episode_history=rl_result["history"],
            coverage_report=final_report,
            estimation=estimation,
            generation_time_ms=elapsed_ms,
        )

    def _run_policy(
        self,
        code: str,
        sig: FunctionSignatureInfo,
        targets: StaticCoverageTargets,
        episodes: int,
        steps_per_episode: int,
        alpha: float,
        gamma: float,
        epsilon_start: float,
        epsilon_decay: float,
        seed: int,
        timeout_sec: float,
        use_q_learning: bool,
    ) -> Dict[str, Any]:
        rng = random.Random(seed)
        synth = _InputActionSynthesizer(sig, rng)

        q_table: Dict[Tuple[int, int, int], List[float]] = {}
        seen_inputs: Set[str] = set()
        cum_lines: Set[int] = set()
        cum_branches: Set[str] = set()
        best_distances: Dict[str, float] = {}
        records: List[CandidateRecord] = []
        top_records: List[CandidateRecord] = []
        history: List[EpisodePoint] = []

        total_exec = max(1, len(targets.executable_lines))
        total_br = len(targets.total_branches)

        epsilon = epsilon_start
        stagnation = 0
        last_outcome = 0

        def get_q(state: Tuple[int, int, int]) -> List[float]:
            if state not in q_table:
                # Sutton & Barto İyimser Başlangıç Değerleri (Optimistic Q-Initialization)
                q_table[state] = [2.5] * len(ACTION_NAMES)
            return q_table[state]

        def current_state() -> Tuple[int, int, int]:
            ratio = (
                len(cum_branches) / total_br
                if total_br > 0
                else len(cum_lines) / total_exec
            )
            cov_bucket = min(4, int(ratio * 4.0))
            stag_bucket = 0 if stagnation <= 2 else (1 if stagnation <= 6 else 2)
            return (cov_bucket, last_outcome, stag_bucket)

        for ep in range(1, episodes + 1):
            ep_reward = 0.0
            state = current_state()

            for _ in range(steps_per_episode):
                if not use_q_learning:
                    action_idx = 7  # Saf RANDOM_TYPED baseline
                elif rng.random() < epsilon:
                    action_idx = rng.randrange(len(ACTION_NAMES))
                else:
                    q_vals = get_q(state)
                    max_q = max(q_vals)
                    best_actions = [i for i, v in enumerate(q_vals) if v == max_q]
                    action_idx = rng.choice(best_actions)

                args = synth.generate_args(action_idx, top_records)
                args_key = repr(args)
                is_dup = args_key in seen_inputs
                seen_inputs.add(args_key)

                exec_res, raw = self._sandbox.run_function_call(
                    code=code,
                    entry_point=sig.entry_point,
                    args=args,
                    timeout_sec=min(timeout_sec, 0.45),
                )

                step_lines = targets.executable_lines.intersection(exec_res.executed_lines)
                step_branches = targets.total_branches.intersection(exec_res.executed_branches)

                new_lines = len(step_lines - cum_lines)
                new_branches = len(step_branches - cum_branches)
                cum_lines.update(step_lines)
                cum_branches.update(step_branches)

                approach_bonus = self._compute_approach_bonus(
                    raw.get("branch_distances", {}),
                    cum_branches,
                    best_distances,
                )

                reward = (
                    20.0 * new_branches
                    + 10.0 * new_lines
                    + 3.0 * approach_bonus
                    - (2.0 if is_dup else 0.0)
                    - 0.5
                )
                if exec_res.timed_out:
                    reward -= 5.0

                if new_branches > 0 or new_lines > 0:
                    last_outcome = 1
                    stagnation = 0
                elif exec_res.ok:
                    last_outcome = 2
                    stagnation += 1
                else:
                    last_outcome = 3
                    stagnation += 1

                next_state = current_state()
                if use_q_learning:
                    q_cur = get_q(state)
                    q_next_max = max(get_q(next_state))
                    q_cur[action_idx] += alpha * (reward + gamma * q_next_max - q_cur[action_idx])

                state = next_state
                ep_reward += reward

                if exec_res.ok and self._is_roundtrip_safe_args(args):
                    rec = CandidateRecord(
                        args=args,
                        args_key=args_key,
                        args_repr=[repr(a) for a in args],
                        return_repr=exec_res.return_value_repr,
                        stdout_text=exec_res.stdout_text,
                        covered_lines=step_lines,
                        covered_branches=step_branches,
                        action_name=ACTION_NAMES[action_idx],
                        reward=reward,
                    )
                    if not is_dup or new_branches > 0 or new_lines > 0:
                        records.append(rec)
                    if reward > 0 or len(top_records) < 8:
                        top_records.append(rec)
                        top_records.sort(key=lambda r: r.reward, reverse=True)
                        del top_records[12:]

            line_pct = round((len(cum_lines) / total_exec) * 100.0, 2)
            branch_pct = (
                round((len(cum_branches) / total_br) * 100.0, 2)
                if total_br > 0
                else line_pct
            )
            q_now = get_q(state)
            best_act = ACTION_NAMES[q_now.index(max(q_now))] if use_q_learning else "RANDOM_TYPED"

            history.append(
                EpisodePoint(
                    episode=ep,
                    total_reward=round(ep_reward, 2),
                    line_coverage_pct=line_pct,
                    branch_coverage_pct=branch_pct,
                    epsilon=round(epsilon, 3),
                    best_action=best_act,
                )
            )

            if use_q_learning:
                epsilon = max(0.08, epsilon * epsilon_decay)

            # Tam kapsamaya ulaşıldıysa ve yeterli çeşitlilikte aday toplandıysa erken tamamla
            if (
                use_q_learning
                and ep >= 12
                and line_pct >= 100.0
                and branch_pct >= 100.0
                and len(records) >= 6
            ):
                break

        final_line_pct = round((len(cum_lines) / total_exec) * 100.0, 2)
        final_branch_pct = (
            round((len(cum_branches) / total_br) * 100.0, 2)
            if total_br > 0
            else final_line_pct
        )
        return {
            "records": records,
            "lines": cum_lines,
            "branches": cum_branches,
            "history": history,
            "line_pct": final_line_pct,
            "branch_pct": final_branch_pct,
        }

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

        unique_by_args: Dict[str, CandidateRecord] = {}
        for rec in records:
            if rec.args_key not in unique_by_args:
                unique_by_args[rec.args_key] = rec
        pool = list(unique_by_args.values())

        uncovered_units: Set[str] = set()
        for rec in pool:
            uncovered_units.update(f"B:{b}" for b in rec.covered_branches)
            uncovered_units.update(f"L:{ln}" for ln in rec.covered_lines)

        selected: List[CandidateRecord] = []
        selected_keys: Set[str] = set()

        while uncovered_units:
            best_rec: Optional[CandidateRecord] = None
            best_gain = 0
            for rec in pool:
                if rec.args_key in selected_keys:
                    continue
                units = {f"B:{b}" for b in rec.covered_branches} | {
                    f"L:{ln}" for ln in rec.covered_lines
                }
                gain = len(units & uncovered_units)
                if gain > best_gain:
                    best_gain = gain
                    best_rec = rec
            if best_rec is None or best_gain == 0:
                break
            selected.append(best_rec)
            selected_keys.add(best_rec.args_key)
            covered_now = {f"B:{b}" for b in best_rec.covered_branches} | {
                f"L:{ln}" for ln in best_rec.covered_lines
            }
            uncovered_units -= covered_now

        # Mutasyon öldürme gücünü korumak için en az 3 farklı çıktı tanığı tut
        min_witnesses = min(len(pool), max(3, len(targets.branch_lines) + 1))
        seen_outputs = {(r.return_repr, r.stdout_text) for r in selected}
        for rec in pool:
            if len(selected) >= min_witnesses:
                break
            if rec.args_key in selected_keys:
                continue
            out_sig = (rec.return_repr, rec.stdout_text)
            if out_sig not in seen_outputs:
                selected.append(rec)
                selected_keys.add(rec.args_key)
                seen_outputs.add(out_sig)

        for rec in pool:
            if len(selected) >= min(len(pool), 2):
                break
            if rec.args_key not in selected_keys:
                selected.append(rec)
                selected_keys.add(rec.args_key)

        return selected

    def _build_pytest_suite(
        self,
        entry_point: str,
        records: Sequence[CandidateRecord],
    ) -> Tuple[List[GeneratedTestCase], str]:
        """Çift kanallı (return + capsys stdout) çalıştırılabilir pytest kodu üretir."""
        if not records:
            return [], ""

        uses_approx = False
        cases: List[GeneratedTestCase] = []
        fn_blocks: List[str] = []

        for idx, rec in enumerate(records, start=1):
            test_name = f"test_{entry_point}_rl_{idx}"
            call_expr = f"{entry_point}({', '.join(rec.args_repr)})"

            has_ret = rec.return_repr is not None and rec.return_repr != "None"
            has_out = bool(rec.stdout_text)
            ret_assert_expr, needs_approx = self._format_return_assertion(rec.return_repr)
            if needs_approx:
                uses_approx = True

            if has_ret and has_out:
                oracle_type = "both"
                lines = [
                    f"def {test_name}(capsys):",
                    f"    result = {call_expr}",
                    "    captured = capsys.readouterr()",
                    f"    assert result == {ret_assert_expr}",
                    f"    assert captured.out == {repr(rec.stdout_text)}",
                ]
            elif has_out:
                oracle_type = "stdout"
                lines = [
                    f"def {test_name}(capsys):",
                    f"    {call_expr}",
                    "    captured = capsys.readouterr()",
                    f"    assert captured.out == {repr(rec.stdout_text)}",
                ]
            elif has_ret and ret_assert_expr is not None:
                oracle_type = "return"
                lines = [
                    f"def {test_name}():",
                    f"    assert {call_expr} == {ret_assert_expr}",
                ]
            else:
                oracle_type = "smoke"
                lines = [
                    f"def {test_name}(capsys):",
                    f"    result = {call_expr}",
                    "    captured = capsys.readouterr()",
                    "    assert result is None",
                    f"    assert captured.out == {repr(rec.stdout_text)}",
                ]

            block = "\n".join(lines)
            fn_blocks.append(block)
            cases.append(
                GeneratedTestCase(
                    name=test_name,
                    args_repr=rec.args_repr,
                    oracle_type=oracle_type,
                    expected_return_repr=rec.return_repr,
                    expected_stdout=rec.stdout_text,
                    pytest_code=block,
                    covered_lines=sorted(rec.covered_lines),
                    covered_branches=sorted(rec.covered_branches),
                    action_used=rec.action_name,
                )
            )

        header = ["import pytest", ""] if uses_approx else []
        full_suite = "\n\n".join(header + fn_blocks).strip() + "\n"
        return cases, full_suite

    def _format_return_assertion(self, ret_repr: Optional[str]) -> Tuple[Optional[str], bool]:
        if ret_repr is None or ret_repr == "None" or ret_repr == "<unrepresentable>":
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
        sig: FunctionSignatureInfo,
        episode_history: Sequence[EpisodePoint],
        branch_cover_rate: float,
        actual_test_count: int,
    ) -> OptimalEstimationResult:
        """[K1-3 Opsiyonel] Radon/AST metrikleri ve RL doygunluğundan hata ve optimum test tahmini."""
        cc_blocks = cc_visit(code)
        mccabe_paths = max((b.complexity for b in cc_blocks), default=1)
        mi_score = float(mi_visit(code, multi=True))
        halstead = h_visit(code).total
        halstead_bugs = round(float(halstead.bugs), 4)

        boundary_count = len(sig.global_numbers) * 2 + sig.comparison_count
        optimal_tests = max(
            mccabe_paths,
            int(
                math.ceil(
                    mccabe_paths
                    + 0.5 * sig.comparison_count
                    + 0.25 * len(sig.params)
                )
            ),
        )

        # RL doygunluk (elbow) bölümü: nihai kapsamanın %98'ine ilk ulaşılan episode
        sat_ep = len(episode_history) or 1
        if episode_history:
            peak_score = max(
                p.line_coverage_pct + p.branch_coverage_pct for p in episode_history
            )
            threshold = 0.98 * peak_score
            for pt in episode_history:
                if (pt.line_coverage_pct + pt.branch_coverage_pct) >= threshold:
                    sat_ep = pt.episode
                    break

        uncovered_ratio = max(0.0, (100.0 - branch_cover_rate) / 100.0)
        est_bugs = round(
            halstead_bugs * (1.0 + 0.12 * max(0, mccabe_paths - 1))
            + 0.05 * max(0, mccabe_paths - 2) * uncovered_ratio,
            4,
        )

        risk_score = min(
            100.0,
            round(
                3.5 * mccabe_paths
                + 0.35 * max(0.0, 100.0 - mi_score)
                + 35.0 * uncovered_ratio
                + 25.0 * halstead_bugs,
                2,
            ),
        )
        if risk_score < 25.0:
            risk_level = "Düşük"
        elif risk_score < 50.0:
            risk_level = "Orta"
        elif risk_score < 75.0:
            risk_level = "Yüksek"
        else:
            risk_level = "Kritik"

        test_ratio = min(1.0, actual_test_count / max(1, optimal_tests))
        adequacy = round(min(100.0, 50.0 * test_ratio + 0.5 * branch_cover_rate), 2)

        explanation = (
            f"McCabe bağımsız yol sayısı ({mccabe_paths}) ve AST sınır karşılaştırmaları "
            f"({sig.comparison_count}) baz alınarak optimum test paketi büyüklüğü {optimal_tests} "
            f"olarak hesaplandı. RL ajanı {sat_ep}. bölümde doygunluğa ulaştı ve "
            f"{actual_test_count} budanmış test üretti."
        )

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
            explanation=explanation,
        )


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
        """RL ajanıyla otomatik pytest testleri üretir ve kapsama/tahmin raporu döner."""
        return self._generator.generate(request)

    def evaluate_manual_tests(
        self,
        code: str,
        test_code: str,
        timeout_sec: float = 1.0,
    ) -> CoverageReport:
        """Kullanıcının kendi kodu ve test kodunu birlikte çalıştırarak kapsama raporu üretir."""
        return self._coverage.evaluate_code_with_tests(
            code=code,
            test_code=test_code,
            timeout_sec=timeout_sec,
        )
