"""AST İmza/Sabit Çıkarıcı ve 8 Aksiyonlu RL Girdi Sentezleyici (K1-2 Yardımcı Modülü).

SonarQube yüksek bakım yapılabilirlik (MI Rank A) ve düşük bilişsel karmaşıklık
ilkelerine uygun olarak AST analizi ve aksiyon tabanlı girdi üretimi ayrıştırılmıştır.
"""

from __future__ import annotations

import ast
import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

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

STR_METHODS = ("lower", "upper", "split", "strip", "replace", "isalpha", "isdigit")
LIST_METHODS = ("append", "sort", "pop", "extend")


@dataclass
class ParamSpec:
    """Tek bir fonksiyon parametresinin AST'den çıkarılan tip ve sınır havuzu."""

    name: str
    kind: str
    is_vararg: bool = False
    has_default: bool = False
    default_val: Any = None
    has_type_guard: bool = False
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
    call_kind: str = "function"  # function | method | static
    ctor_arity: int = 0
    lineno: int = 0


@dataclass
class TargetInfo:
    """Kaynak kodda RL ile test edilebilecek tek bir hedef (fonksiyon ya da sınıf metodu)."""

    qualname: str
    lineno: int
    call_kind: str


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
    target: str = ""
    call_kind: str = "function"
    ctor_arity: int = 0
    exception_type: Optional[str] = None


class ASTSignatureExtractor:
    """Kaynak kodun AST ağacından parametre tiplerini ve sınır değer sabitlerini çıkarır."""

    def list_targets(self, code: str) -> List[TargetInfo]:
        """Koddaki tüm test edilebilir üst düzey fonksiyonları ve sınıf metotlarını listeler."""
        tree = ast.parse(code)
        fn_types = (ast.FunctionDef, ast.AsyncFunctionDef)
        functions: List[TargetInfo] = []
        methods: List[TargetInfo] = []
        for node in tree.body:
            if isinstance(node, fn_types):
                functions.append(TargetInfo(node.name, node.lineno, "function"))
            elif isinstance(node, ast.ClassDef):
                for item in node.body:
                    if not isinstance(item, fn_types):
                        continue
                    kind = self._method_kind(item)
                    if kind is None or (item.name.startswith("__") and item.name.endswith("__")):
                        continue
                    methods.append(TargetInfo(f"{node.name}.{item.name}", item.lineno, kind))

        def _public(items: List[TargetInfo]) -> List[TargetInfo]:
            pub = [t for t in items if not t.qualname.split(".")[-1].startswith("_")]
            return pub or items

        targets = _public(functions) + _public(methods)
        if not targets:
            # Yalnızca iç içe tanımlı fonksiyon varsa eski davranış: ilk bulunan def
            targets = [
                TargetInfo(n.name, n.lineno, "function")
                for n in ast.walk(tree)
                if isinstance(n, fn_types) and not (n.name.startswith("__") and n.name.endswith("__"))
            ][:1]
        return targets

    @staticmethod
    def _method_kind(fn_node: ast.AST) -> Optional[str]:
        """Metot türü: method / static; property ve soyut metotlar için None."""
        kind = "method"
        for deco in getattr(fn_node, "decorator_list", []):
            name = deco.id if isinstance(deco, ast.Name) else getattr(deco, "attr", "")
            if name in ("staticmethod", "classmethod"):
                kind = "static"
            elif name in ("property", "abstractmethod", "setter", "getter", "deleter", "cached_property"):
                return None
        return kind

    def extract(self, code: str, preferred_entry: Optional[str] = None) -> FunctionSignatureInfo:
        tree = ast.parse(code)
        if preferred_entry and "." in preferred_entry:
            method_sig = self._extract_method(tree, preferred_entry)
            if method_sig is not None:
                return method_sig
        target_fn = self._find_target_function(tree, preferred_entry)
        return self._build_signature(target_fn, target_fn.name, [], "function")

    def _extract_method(self, tree: ast.Module, qualname: str) -> Optional[FunctionSignatureInfo]:
        cls_name, meth_name = qualname.split(".", 1)
        fn_types = (ast.FunctionDef, ast.AsyncFunctionDef)
        for node in tree.body:
            if not (isinstance(node, ast.ClassDef) and node.name == cls_name):
                continue
            members = {m.name: m for m in node.body if isinstance(m, fn_types)}
            target = members.get(meth_name)
            if target is None:
                return None
            kind = self._method_kind(target) or "method"
            ctor_params: List[ParamSpec] = []
            init = members.get("__init__")
            if kind == "method" and init is not None:
                ctor_params, ctor_map = self._extract_parameters(init)
                self._mine_function_body(init, ctor_map, set(), set(), set())
                self._infer_unannotated_kinds(init, ctor_map)
                ctor_params = [p for p in ctor_params if not p.is_vararg and not p.has_default]
            return self._build_signature(target, qualname, ctor_params, kind)
        return None

    def _build_signature(
        self,
        target_fn: ast.FunctionDef | ast.AsyncFunctionDef,
        qualname: str,
        ctor_params: List[ParamSpec],
        call_kind: str,
    ) -> FunctionSignatureInfo:
        is_comb = self._detect_combinatorial(target_fn)
        ordered_params, param_map = self._extract_parameters(target_fn)

        global_nums: Set[float] = set()
        global_strs: Set[str] = set()
        mod_consts: Set[int] = set()
        self._mine_function_body(target_fn, param_map, global_nums, global_strs, mod_consts)

        cmp_count, has_ret, has_print = self._scan_return_and_print(target_fn)
        self._infer_unannotated_kinds(target_fn, param_map)

        return FunctionSignatureInfo(
            entry_point=qualname,
            params=list(ctor_params) + ordered_params,
            call_kind=call_kind,
            ctor_arity=len(ctor_params),
            lineno=target_fn.lineno,
            global_numbers=sorted(global_nums),
            global_strings=sorted(global_strs),
            modulo_constants=sorted(mod_consts),
            comparison_count=cmp_count,
            has_return_value=has_ret,
            has_print_call=has_print,
            is_combinatorial=is_comb,
        )

    def _find_target_function(
        self, tree: ast.Module, preferred_entry: Optional[str]
    ) -> ast.FunctionDef | ast.AsyncFunctionDef:
        fn_nodes = [
            n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        if not fn_nodes:
            fn_nodes = [
                n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
        if not fn_nodes:
            raise ValueError("Kaynak kod içinde test edilecek bir fonksiyon (def) bulunamadı.")
        if preferred_entry:
            for cand in fn_nodes:
                if cand.name == preferred_entry:
                    return cand
        return fn_nodes[0]

    def _extract_parameters(
        self, target_fn: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> Tuple[List[ParamSpec], Dict[str, ParamSpec]]:
        param_map: Dict[str, ParamSpec] = {}
        ordered: List[ParamSpec] = []
        pos_args = list(target_fn.args.args)
        defaults = list(target_fn.args.defaults)
        default_offset = len(pos_args) - len(defaults)

        for idx, arg in enumerate(pos_args):
            if arg.arg in ("self", "cls"):
                continue
            kind = self._parse_annotation(arg.annotation)
            has_def = idx >= default_offset
            def_val = self._safe_literal(defaults[idx - default_offset]) if has_def else None
            if kind == "any" and def_val is not None:
                kind = self._kind_from_value(def_val)
            spec = ParamSpec(
                name=arg.arg,
                kind=kind,
                has_default=has_def,
                default_val=def_val,
            )
            param_map[arg.arg] = spec
            ordered.append(spec)

        if target_fn.args.vararg is not None:
            varg = target_fn.args.vararg
            vkind = self._parse_annotation(varg.annotation)
            vspec = ParamSpec(
                name=varg.arg,
                kind="float" if vkind == "any" else vkind,
                is_vararg=True,
            )
            param_map[varg.arg] = vspec
            ordered.append(vspec)

        return ordered, param_map

    def _scan_return_and_print(self, target_fn: ast.AST) -> Tuple[int, bool, bool]:
        cmp_count = 0
        has_ret = False
        has_print = False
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
        return cmp_count, has_ret, has_print

    def _detect_combinatorial(self, fn_node: ast.AST) -> bool:
        fn_name = getattr(fn_node, "name", "").lower()
        if any(h in fn_name for h in COMBINATORIAL_HINTS):
            return True
        nested_loops = 0
        for sub in ast.walk(fn_node):
            if isinstance(sub, (ast.For, ast.While)):
                nested_loops += 1
            if (
                isinstance(sub, ast.Call)
                and isinstance(sub.func, ast.Name)
                and sub.func.id == getattr(fn_node, "name", "")
            ):
                return True
        return nested_loops >= 2

    def _parse_annotation(self, ann: Optional[ast.AST]) -> str:
        if ann is None or not hasattr(ast, "unparse"):
            return "any"
        text = ast.unparse(ann).lower().replace("typing.", "")
        if text.startswith(("list", "sequence", "iterable")):
            if "float" in text and "int" not in text:
                return "list_float"
            if "str" in text and "int" not in text:
                return "list_str"
            return "list_int"
        for token, kind in (("bool", "bool"), ("float", "float"), ("int", "int"), ("str", "str")):
            if token in text:
                return kind
        return "any"

    def _safe_literal(self, node: ast.AST) -> Any:
        try:
            return ast.literal_eval(node)
        except Exception:
            return None

    def _kind_from_value(self, val: Any) -> str:
        for typ, kind in ((bool, "bool"), (int, "int"), (float, "float"), (str, "str"), (list, "list_int")):
            if isinstance(val, typ):
                return kind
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
        body = getattr(target_fn, "body", [])
        doc_node = (
            body[0].value
            if body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
            else None
        )

        for node in ast.walk(target_fn):
            if node is doc_node:
                continue
            if isinstance(node, ast.Constant):
                self._collect_constant(node.value, global_nums, global_strs)
            elif isinstance(node, ast.Dict):
                for k in node.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, str) and len(k.value) <= 16:
                        global_strs.add(k.value)
            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
                self._collect_modulo(node, param_map, mod_consts)
            elif isinstance(node, ast.Call):
                self._collect_type_guard_call(node, param_map)
            elif isinstance(node, ast.Compare):
                self._bind_compare_constants(node, param_map)

    def _collect_constant(
        self, val: Any, global_nums: Set[float], global_strs: Set[str]
    ) -> None:
        if isinstance(val, (int, float)) and not isinstance(val, bool) and abs(val) <= 1_000_000:
            global_nums.add(float(val))
        elif isinstance(val, str) and len(val) <= 120:
            global_strs.add(val)

    def _collect_modulo(
        self, node: ast.BinOp, param_map: Dict[str, ParamSpec], mod_consts: Set[int]
    ) -> None:
        num = self._extract_number(node.right)
        if num is None or not (1 <= abs(int(num)) <= 10000):
            return
        c_int = abs(int(num))
        mod_consts.add(c_int)
        if isinstance(node.left, ast.Name) and node.left.id in param_map:
            param_map[node.left.id].bound_numbers.extend(
                [float(c_int), float(c_int * 2), float(c_int + 1)]
            )

    def _collect_type_guard_call(
        self, node: ast.Call, param_map: Dict[str, ParamSpec]
    ) -> None:
        if not isinstance(node.func, ast.Name) or not node.args:
            return
        first_arg = node.args[0]
        if (
            node.func.id in ("isinstance", "type")
            and isinstance(first_arg, ast.Name)
            and first_arg.id in param_map
        ):
            param_map[first_arg.id].has_type_guard = True

    def _bind_compare_constants(
        self, node: ast.Compare, param_map: Dict[str, ParamSpec]
    ) -> None:
        if not node.comparators:
            return
        for left_side, right_side in ((node.left, node.comparators[0]), (node.comparators[0], node.left)):
            if not (isinstance(left_side, ast.Name) and left_side.id in param_map):
                continue
            spec = param_map[left_side.id]
            num = self._extract_number(right_side)
            if num is not None:
                spec.bound_numbers.append(num)
            elif isinstance(right_side, ast.Constant) and isinstance(right_side.value, str) and len(right_side.value) <= 40:
                spec.bound_strings.append(right_side.value)

    def _infer_unannotated_kinds(
        self, target_fn: ast.AST, param_map: Dict[str, ParamSpec]
    ) -> None:
        loop_var_to_param = self._collect_loop_params(target_fn, param_map)
        for node in ast.walk(target_fn):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                self._apply_attr_hint(node.value.id, node.attr, param_map, loop_var_to_param)
            elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
                spec = param_map.get(node.value.id)
                if spec and spec.kind == "any":
                    spec.kind = "list_int"
            elif isinstance(node, ast.Compare) and node.comparators:
                self._apply_loop_compare_hint(node, loop_var_to_param)

        for spec in param_map.values():
            if spec.kind == "any":
                spec.kind = self._fallback_kind_from_name(spec)

    def _collect_loop_params(
        self, target_fn: ast.AST, param_map: Dict[str, ParamSpec]
    ) -> Dict[str, ParamSpec]:
        mapping: Dict[str, ParamSpec] = {}
        for node in ast.walk(target_fn):
            if isinstance(node, ast.For) and isinstance(node.iter, ast.Name):
                spec = param_map.get(node.iter.id)
                if spec and spec.kind == "any":
                    spec.kind = "list_int"
                    if isinstance(node.target, ast.Name):
                        mapping[node.target.id] = spec
        return mapping

    def _apply_attr_hint(
        self,
        var_name: str,
        attr: str,
        param_map: Dict[str, ParamSpec],
        loop_map: Dict[str, ParamSpec],
    ) -> None:
        spec = param_map.get(var_name)
        if spec and spec.kind == "any":
            if attr in STR_METHODS:
                spec.kind = "str"
            elif attr in LIST_METHODS:
                spec.kind = "list_int"
            elif attr in {"keys", "values", "items", "get", "setdefault", "popitem", "update"}:
                spec.kind = "dict"
        loop_spec = loop_map.get(var_name)
        if loop_spec and attr in STR_METHODS:
            loop_spec.kind = "list_str"

    def _apply_loop_compare_hint(
        self, node: ast.Compare, loop_map: Dict[str, ParamSpec]
    ) -> None:
        if not (isinstance(node.left, ast.Name) and node.left.id in loop_map):
            return
        comp = node.comparators[0]
        if isinstance(comp, ast.Constant) and isinstance(comp.value, str):
            loop_map[node.left.id].kind = "list_str"
        elif isinstance(comp, ast.Constant) and isinstance(comp.value, float):
            loop_map[node.left.id].kind = "list_float"

    def _fallback_kind_from_name(self, spec: ParamSpec) -> str:
        low = spec.name.lower()
        if any(k in low for k in ("str", "txt", "text", "word", "name", "email", "roman", "paren")):
            return "str"
        if any(k in low for k in ("list", "arr", "nums", "numbers", "seq", "values", "ops")):
            return "list_int"
        if spec.bound_strings:
            return "str"
        if any(not float(x).is_integer() for x in spec.bound_numbers):
            return "float"
        return "int"


class InputActionSynthesizer:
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
            return self._perturb_tuple(self._rng.choice(best_records).args)

        built: List[Any] = []
        for spec in self._sig.params:
            if spec.is_vararg:
                count = 0 if action == "ZERO_EMPTY" else self._rng.randint(1, 3)
                built.extend(self._sample_for_param(spec, action) for _ in range(count))
            else:
                built.append(self._sample_for_param(spec, action))
        return tuple(built)

    def _sample_for_param(self, spec: ParamSpec, action: str) -> Any:
        if spec.has_type_guard and action == "NEGATIVE_EXTREME" and self._rng.random() < 0.65:
            return self._sample_cross_type_probe(spec.kind)
        if spec.kind == "bool":
            return False if action in ("ZERO_EMPTY", "CONST_NEIGHBOR_LOW") else self._rng.choice([True, False])
        if spec.kind in ("int", "float"):
            return self._sample_number(spec, action)
        if spec.kind == "str":
            return self._sample_string(spec, action)
        if spec.kind.startswith("list"):
            return self._sample_list(spec.kind, action)
        if spec.kind == "dict":
            return self._sample_dict(action)
        return 1

    def _sample_dict(self, action: str) -> Dict[Any, Any]:
        if action == "ZERO_EMPTY":
            return {}
        if action == "CONST_NEIGHBOR_LOW":
            return {"a": "apple"}
        if action == "CONST_NEIGHBOR_HIGH":
            return {"STATE": "NC", "ZIP": "12345"}
        if action == "NEGATIVE_EXTREME":
            return {"a": "apple", 8: "banana"}
        if action == "STRUCTURAL_PATTERN":
            return self._rng.choice([{"a": "1", "b": "2"}, {"A": "1", "a": "2"}, {"Name": "John"}])
        return {"k": "v"}

    def _sample_cross_type_probe(self, declared_kind: str) -> Any:
        """isinstance/type savunma dallarını tetiklemek için alternatif tipte güvenli girdi döner."""
        if declared_kind == "str":
            return self._rng.choice([[1, 2, 3], (1, 2), 123])
        if declared_kind in ("int", "float"):
            return self._rng.choice(["invalid", [1, 2]])
        if declared_kind.startswith("list"):
            return self._rng.choice(["abc", 123])
        return None

    def _sample_number(self, spec: ParamSpec, action: str) -> Any:
        as_fl = spec.kind == "float"
        base = self._rng.choice(self._numeric_pool_for(spec))
        if action == "CONST_EXACT":
            return self._cast_num(base, as_fl)
        if action in ("CONST_NEIGHBOR_LOW", "CONST_NEIGHBOR_HIGH"):
            delta = self._rng.choice([0.05, 0.5, 1.0]) if as_fl else 1.0
            signed = -delta if action == "CONST_NEIGHBOR_LOW" else delta
            return self._cast_num(base + signed, as_fl)
        if action == "ZERO_EMPTY":
            return 0.0 if as_fl else 0
        if action == "NEGATIVE_EXTREME":
            if self._sig.is_combinatorial:
                return -1.0 if as_fl else -1
            neg = -abs(base) if base != 0 else -1.0
            return self._cast_num(self._rng.choice([-1.0, -5.0, neg]), as_fl)
        if action == "STRUCTURAL_PATTERN":
            special = (
                [1, 2, 3, 4]
                if self._sig.is_combinatorial
                else ([0.25, 0.95, 3.5, 50.0, 72.0, 95.0, 170.0] if as_fl else [2, 6, 7, 12, 153, 1900, 2000, 2024])
            )
            return self._cast_num(self._rng.choice(special), as_fl)
        hi = self._max_small_int if self._sig.is_combinatorial else 120
        return round(self._rng.uniform(-5.0, float(hi)), 2) if as_fl else self._rng.randint(-3, hi)

    def _sample_string(self, spec: ParamSpec, action: str) -> str:
        spool = self._string_pool_for(spec)
        if action == "ZERO_EMPTY":
            return ""
        if action == "CONST_EXACT":
            return self._rng.choice(spool)
        if action == "CONST_NEIGHBOR_LOW":
            s = self._rng.choice(spool)
            return s[:-1] if len(s) > 1 else "a"
        if action == "CONST_NEIGHBOR_HIGH":
            return self._rng.choice(spool) + self._rng.choice(["a", "1", " ()"])
        if action == "NEGATIVE_EXTREME":
            return self._rng.choice(["   ", "!@#$%", "99999", "Z A B"])
        if action == "STRUCTURAL_PATTERN":
            return self._rng.choice(self.STRUCTURAL_STRINGS)
        alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _"
        return "".join(self._rng.choice(alphabet) for _ in range(self._rng.randint(1, 10)))

    def _sample_list(self, kind: str, action: str) -> List[Any]:
        elem_kind = "float" if "float" in kind else ("str" if "str" in kind else "int")
        if action == "ZERO_EMPTY":
            return []
        if action == "CONST_NEIGHBOR_LOW":
            return [self._sample_list_elem(elem_kind)]
        if action == "NEGATIVE_EXTREME":
            return [-4, -1, 2] if elem_kind == "int" else ([-2.5, 0.0, 1.5] if elem_kind == "float" else ["z", "a"])
        if action == "STRUCTURAL_PATTERN":
            return self._sample_structural_list(elem_kind)
        length = self._rng.randint(1, self._max_list_len)
        return [self._sample_list_elem(elem_kind) for _ in range(length)]

    def _sample_structural_list(self, elem_kind: str) -> List[Any]:
        if elem_kind == "float":
            return list(self._rng.choice([[1.0, 1.1, 3.0], [1.0, 5.0, 9.0], [2.0, 4.0, 6.0]]))
        if elem_kind == "str":
            return list(self._rng.choice([["xxx", "asd", "xxxAAA"], ["elma", "su", "kiraz"]]))
        if self._sig.is_combinatorial:
            return list(self._rng.choice([[1, 2], [1, 2, 3]]))
        return list(self._rng.choice([[1, 2, -4, 5], [1, 1, 2, 3], [4, 2, 7, 1], [1, 8, 6, 2, 5, 4]]))

    def _numeric_pool_for(self, spec: ParamSpec) -> List[float]:
        pool = list(spec.bound_numbers) if spec.bound_numbers else [
            g for g in self._sig.global_numbers
            if not self._sig.is_combinatorial or abs(g) <= self._max_small_int
        ]
        for m in self._sig.modulo_constants:
            if not self._sig.is_combinatorial or m <= 400:
                pool.extend([float(m), float(m * 2), float(m * 5)])

        defaults = (
            [0.3, 0.5, 1.5, 18.0, 22.0, 27.0, 35.0, 50.0, 70.0, 85.0, 105.0, 170.0]
            if spec.kind == "float"
            else ([1.0, 2.0, 3.0, 4.0] if self._sig.is_combinatorial else [1.0, 2.0, 3.0, 5.0, 6.0, 7.0, 10.0, 28.0, 65.0, 96.0, 153.0, 2000.0, 2023.0, 2024.0])
        )
        pool.extend(defaults)
        return pool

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
        return max(-1, min(self._max_small_int, iv)) if self._sig.is_combinatorial else iv

    def _sample_list_elem(self, elem_kind: str) -> Any:
        if elem_kind == "str":
            return self._rng.choice(["elma", "su", "xxx", "test", ""])
        if elem_kind == "float":
            return round(self._rng.uniform(-3.0, 12.0), 2)
        return self._rng.randint(-3, 5 if self._sig.is_combinatorial else 15)

    def _perturb_tuple(self, args: Tuple[Any, ...]) -> Tuple[Any, ...]:
        if not args:
            return args
        out = list(args)
        idx = self._rng.randrange(len(out))
        out[idx] = self._perturb_single_value(out[idx])
        return tuple(out)

    def _perturb_single_value(self, val: Any) -> Any:
        if isinstance(val, bool):
            return not val
        if isinstance(val, int):
            cand = val + self._rng.choice([-2, -1, 1, 2, 5])
            return max(-1, min(self._max_small_int, cand)) if self._sig.is_combinatorial else cand
        if isinstance(val, float):
            if val != 0 and self._rng.random() < 0.5:
                return round(val * self._rng.choice([0.65, 0.85, 1.2, 1.45]), 3)
            return round(val + self._rng.choice([-5.0, -1.0, -0.2, 0.2, 1.0, 10.0]), 3)
        if isinstance(val, str):
            if not val:
                return "a"
            return val[::-1] if (len(val) > 1 and self._rng.random() < 0.5) else val + self._rng.choice(["a", "()", " 1"])
        if isinstance(val, list):
            return self._perturb_list(val)
        return val

    def _perturb_list(self, val: List[Any]) -> List[Any]:
        copied = list(val)
        if not copied:
            return [1]
        if len(copied) < self._max_list_len and self._rng.random() < 0.5:
            copied.append(copied[-1])
        else:
            pos = self._rng.randrange(len(copied))
            if isinstance(copied[pos], (int, float)):
                copied[pos] = copied[pos] + self._rng.choice([-3, -1, 1, 2])
        return copied
