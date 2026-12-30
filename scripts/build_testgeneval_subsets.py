"""Gerçek TestGenEval / TestGenEvalLite veri setlerinden çalıştırılabilir alt küme üretir.

Kaynak: HuggingFace `kjain14/testgenevallite` ve `kjain14/testgeneval` (test bölümü).
Bu veri setleri SWE-bench depolarından (django, sympy, scikit-learn, ...) alınmış tam kaynak
dosyaları (`code_src`) içerir. Dosyaların tamamı ancak ilgili deponun Docker ortamında
çalışabildiği için, bu betik her dosyadan *kendi başına çalışabilen* üst düzey fonksiyonları
statik (AST + symtable) ölçütlerle ayıklar:

  * dekoratörsüz, en az 1 parametreli, *args / **kwargs içermeyen normal fonksiyon,
  * en az bir karar noktası (if / for / while) ve 4-45 satır gövde,
  * serbest isimleri yalnızca Python yerleşikleri veya saf standart kütüphane modülleri,
  * parametrelerine yalnızca yerleşik tiplerin (str, list, dict, ...) metotlarıyla erişen,
  * dosya / ağ / exec gibi yan etkili çağrı içermeyen,
  * tanımı (def) tek başına hatasız yüklenebilen.

Seçim yalnızca statik ölçütlere dayanır; RL aracının sonuçlarına göre eleme YAPILMAZ.
Data leakage önlemi: TestGenEvalLite'ta geçen (depo, dosya) çiftleri ve aynı kaynaklı
fonksiyonlar TestGenEval alt kümesinden çıkarılır.

Kullanım:
    python scripts/build_testgeneval_subsets.py [--cache-dir .cache/testgeneval]
"""

from __future__ import annotations

import argparse
import ast
import builtins
import hashlib
import json
import random
import symtable
import sys
import time
import urllib.request
import warnings
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

ROWS_API = "https://datasets-server.huggingface.co/rows"
PAGE = 100
PURE_STDLIB = {
    "re", "math", "string", "itertools", "functools", "collections", "operator", "textwrap",
    "unicodedata", "decimal", "fractions", "datetime", "keyword", "numbers", "binascii",
    "base64", "json", "posixpath", "html", "bisect", "heapq", "copy", "enum", "cmath",
}
BANNED_NAMES = {
    "open", "exec", "eval", "input", "__import__", "compile", "globals", "locals", "exit",
    "quit", "breakpoint", "vars", "setattr", "delattr", "getattr",
}
BUILTIN_METHODS: Set[str] = set()
for _typ in (str, bytes, list, dict, set, frozenset, tuple, int, float):
    BUILTIN_METHODS.update(n for n in dir(_typ) if not n.startswith("_"))
BUILTIN_NAMES = set(dir(builtins))


def fetch_rows(dataset: str, split: str, cache_dir: Path) -> Iterator[Dict[str, Any]]:
    """Veri setinin satırlarını sayfa sayfa indirir (yerel önbellekli)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    offset = 0
    total: Optional[int] = None
    while total is None or offset < total:
        cache_file = cache_dir / f"{dataset.replace('/', '__')}_{split}_{offset}.json"
        if cache_file.exists():
            payload = json.loads(cache_file.read_text(encoding="utf-8"))
        else:
            url = f"{ROWS_API}?dataset={dataset}&config=default&split={split}&offset={offset}&length={PAGE}"
            payload = None
            for attempt in range(4):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "dataset-subset-builder"})
                    with urllib.request.urlopen(req, timeout=180) as resp:
                        payload = json.loads(resp.read().decode("utf-8"))
                    break
                except Exception as exc:  # ağ hatası: bekle ve yeniden dene
                    print(f"  [uyarı] {offset}. sayfa indirilemedi ({exc}); yeniden deneniyor", file=sys.stderr)
                    time.sleep(5 * (attempt + 1))
            if payload is None:
                raise RuntimeError(f"{dataset} offset={offset} indirilemedi")
            slim = {
                "num_rows_total": payload["num_rows_total"],
                "rows": [
                    {k: r["row"].get(k) for k in ("repo", "instance_id", "base_commit", "code_file", "code_src", "id")}
                    for r in payload["rows"]
                ],
            }
            cache_file.write_text(json.dumps(slim), encoding="utf-8")
            payload = slim
        total = payload["num_rows_total"]
        yield from payload["rows"]
        offset += PAGE
        print(f"  {dataset}: {min(offset, total)}/{total} satır okundu", file=sys.stderr)


def _module_imports(tree: ast.Module) -> Dict[str, str]:
    """Dosyanın üst düzey saf-stdlib import'ları: yerel isim -> import satırı."""
    found: Dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in PURE_STDLIB and "." not in alias.name:
                    local = alias.asname or alias.name
                    found[local] = f"import {alias.name}" + (f" as {alias.asname}" if alias.asname else "")
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module.split(".")[0] in PURE_STDLIB:
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    local = alias.asname or alias.name
                    found[local] = f"from {node.module} import {alias.name}" + (
                        f" as {alias.asname}" if alias.asname else ""
                    )
    return found


def _free_names(fn_src: str) -> Optional[Set[str]]:
    """Fonksiyonun (iç kapsamlar dahil) kendi tanımlamadığı isimleri döner."""
    try:
        table = symtable.symtable(fn_src, "<fn>", "exec")
    except SyntaxError:
        return None
    children = table.get_children()
    if len(children) != 1:
        return None
    free: Set[str] = set()

    def walk(scope: symtable.SymbolTable) -> None:
        for sym in scope.get_symbols():
            if sym.is_global() or (sym.is_free() and scope is children[0]):
                free.add(sym.get_name())
        for child in scope.get_children():
            walk(child)

    walk(children[0])
    return free


def _is_candidate(fn: ast.FunctionDef) -> bool:
    args = fn.args
    params = [a.arg for a in args.args]
    if fn.decorator_list or args.vararg or args.kwarg or args.kwonlyargs or args.posonlyargs:
        return False
    if not 1 <= len(params) <= 4 or params[0] in ("self", "cls") or fn.name.startswith(("test", "__")):
        return False
    length = (fn.end_lineno or fn.lineno) - fn.lineno + 1
    if not 4 <= length <= 45:
        return False
    has_branch = False
    for node in ast.walk(fn):
        if node is fn:
            continue
        if isinstance(
            node,
            (ast.Yield, ast.YieldFrom, ast.Await, ast.Global, ast.Nonlocal, ast.FunctionDef,
             ast.AsyncFunctionDef, ast.ClassDef, ast.With, ast.AsyncWith, ast.Import, ast.ImportFrom),
        ):
            return False
        if isinstance(node, (ast.If, ast.For, ast.While)):
            has_branch = True
        if isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            return False
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in params:
            if node.attr not in BUILTIN_METHODS:
                return False
    return has_branch


def extract_functions(code_src: str) -> List[Tuple[str, str]]:
    """Dosyadan (fonksiyon adı, bağımsız çalışabilir kaynak) çiftlerini çıkarır."""
    try:
        tree = ast.parse(code_src)
    except (SyntaxError, ValueError):
        return []
    imports = _module_imports(tree)
    out: List[Tuple[str, str]] = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not _is_candidate(node):
            continue
        fn_src = ast.get_source_segment(code_src, node)
        if not fn_src:
            continue
        free = _free_names(fn_src)
        if free is None:
            continue
        needed: List[str] = []
        ok = True
        for name in sorted(free):
            if name in BUILTIN_NAMES or name == node.name:
                continue
            if name in imports:
                needed.append(imports[name])
            else:
                ok = False
                break
        if not ok:
            continue
        has_annotations = node.returns is not None or any(a.annotation is not None for a in node.args.args)
        header = (["from __future__ import annotations"] if has_annotations else []) + needed
        snippet = ("\n".join(header) + "\n\n\n" if header else "") + fn_src.rstrip() + "\n"
        try:
            # Yalnızca tanımı çalıştır (çağrı yok): varsayılan değerler ve import'lar çözülebilmeli
            exec(compile(snippet, "<snippet>", "exec"), {"__name__": "__snippet__"})
        except Exception:
            continue
        out.append((node.name, snippet))
    return out


def build(dataset: str, label: str, cache_dir: Path, per_file: int, limit: int,
          skip_files: Set[Tuple[str, str]], skip_hashes: Set[str], seed: int) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    seen_files: Set[Tuple[str, str]] = set()
    for row in fetch_rows(dataset, "test", cache_dir):
        key = (row["repo"], row["code_file"])
        if key in seen_files or key in skip_files:
            continue
        seen_files.add(key)
        taken = 0
        for name, snippet in extract_functions(row["code_src"] or ""):
            digest = hashlib.sha1(snippet.encode("utf-8")).hexdigest()
            if digest in skip_hashes:
                continue
            skip_hashes.add(digest)
            items.append(
                {
                    "task_id": f"{label}/{row['instance_id']}::{name}",
                    "entry_point": name,
                    "full_code": snippet,
                    "test": "",
                    "source_dataset": dataset,
                    "repo": row["repo"],
                    "instance_id": row["instance_id"],
                    "base_commit": row["base_commit"],
                    "code_file": row["code_file"],
                }
            )
            taken += 1
            if taken >= per_file:
                break
    random.Random(seed).shuffle(items)
    return items[:limit]


def main() -> None:
    warnings.simplefilter("ignore", SyntaxWarning)
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cache-dir", default=".cache/testgeneval")
    parser.add_argument("--out-dir", default="data")
    parser.add_argument("--lite-limit", type=int, default=40)
    parser.add_argument("--full-limit", type=int, default=100)
    parser.add_argument("--per-file", type=int, default=2)
    opts = parser.parse_args()
    cache_dir, out_dir = Path(opts.cache_dir), Path(opts.out_dir)

    hashes: Set[str] = set()
    lite = build("kjain14/testgenevallite", "TestGenEvalLite", cache_dir, opts.per_file, opts.lite_limit, set(), hashes, 7)
    lite_files = {(it["repo"], it["code_file"]) for it in lite}
    # Leakage önlemi: Lite'ın TÜM dosyalarını (seçilmeyenler dahil) ana deneyden çıkar
    for row in fetch_rows("kjain14/testgenevallite", "test", cache_dir):
        lite_files.add((row["repo"], row["code_file"]))
    full = build("kjain14/testgeneval", "TestGenEval", cache_dir, opts.per_file, opts.full_limit, lite_files, hashes, 11)

    for name, items in (("testgeneval_lite.jsonl", lite), ("testgeneval.jsonl", full)):
        path = out_dir / name
        path.write_text("".join(json.dumps(it, ensure_ascii=False) + "\n" for it in items), encoding="utf-8")
        repos = sorted({it["repo"] for it in items})
        print(f"{path}: {len(items)} fonksiyon, {len(repos)} depo -> {', '.join(repos)}")


if __name__ == "__main__":
    main()
