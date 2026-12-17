"""4 Veri Seti Erişim Katmanı (Singleton DatasetRepository Pattern).

Desteklenen veri setleri ve data-leakage ayrımı:
- TestGenEvalLite: RL geliştirme ve ödül fonksiyonu kalibrasyonu
- TestGenEval: Ana deneyler (Coverage, Mutation Score, Süre)
- HumanEval: Bağımsız dış test
- 67_Phython_Code_Small: Bağımsız dış test (tekil task_id: Small67/<satır>)
"""

import ast
import json
from pathlib import Path
from typing import Dict, List, Optional

import openpyxl

from app.models.schemas import DatasetProblem, DatasetSummary


class DatasetRepository:
    """4 deney veri setini tekil task_id anahtarlarıyla yöneten Singleton repository."""

    _instance: Optional["DatasetRepository"] = None

    DATASET_ROLES: Dict[str, str] = {
        "TestGenEvalLite": "RL Geliştirme & Ödül Kalibrasyonu",
        "TestGenEval": "Ana Deneyler (Coverage, Mutasyon, Süre)",
        "HumanEval": "Bağımsız Dış Test",
        "67_Phython_Code_Small": "Bağımsız Dış Test (67 Python Fonksiyonu)",
    }

    def __new__(cls) -> "DatasetRepository":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._base_dir = Path(__file__).resolve().parents[2]
        self._datasets: Dict[str, Dict[str, DatasetProblem]] = {
            name: {} for name in self.DATASET_ROLES
        }
        self._load_all_defaults()
        self._initialized = True

    def _load_all_defaults(self) -> None:
        self._load_jsonl("HumanEval", self._base_dir / "data" / "humaneval_samples.jsonl")
        self._load_jsonl("TestGenEvalLite", self._base_dir / "data" / "testgeneval_lite.jsonl")
        self._load_jsonl("TestGenEval", self._base_dir / "data" / "testgeneval.jsonl")
        self._load_small67_xlsx(self._base_dir / "67_Phython_Code_Small_DataSet.xlsx")

    def _load_jsonl(self, dataset_name: str, path: Path) -> int:
        if not path.exists():
            return 0
        return self.load_jsonl_text(dataset_name, path.read_text(encoding="utf-8"), replace=True)

    def load_jsonl_text(self, dataset_name: str, jsonl_text: str, replace: bool = False) -> int:
        """JSONL metninden belirtilen veri setine problem yükler."""
        bucket = self._datasets.setdefault(dataset_name, {})
        if replace:
            bucket.clear()

        loaded = 0
        for idx, raw_line in enumerate(jsonl_text.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            item = json.loads(line)
            task_id = str(item.get("task_id") or f"{dataset_name}/{idx}")
            prompt = item.get("prompt", "")
            solution = item.get("canonical_solution", "")
            full_code = item.get("full_code") or (f"{prompt}{solution}".strip() + "\n")
            entry_point = item.get("entry_point") or self._extract_entry_point(full_code)
            bucket[task_id] = DatasetProblem(
                dataset=dataset_name,
                task_id=task_id,
                entry_point=entry_point,
                full_code=full_code,
                test=item.get("test", ""),
                source_row=idx,
            )
            loaded += 1
        return loaded

    def _load_small67_xlsx(self, path: Path) -> int:
        """67_Phython_Code_Small_DataSet.xlsx dosyasını tekil Small67/<satır> anahtarıyla yükler."""
        if not path.exists():
            return 0
        bucket = self._datasets["67_Phython_Code_Small"]
        bucket.clear()

        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        try:
            ws = wb.active
            loaded = 0
            for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
                if not row or not row[0]:
                    continue
                code = str(row[0]).strip() + "\n"
                task_id = f"Small67/{row_idx}"
                entry_point = self._extract_entry_point(code)
                bucket[task_id] = DatasetProblem(
                    dataset="67_Phython_Code_Small",
                    task_id=task_id,
                    entry_point=entry_point,
                    full_code=code,
                    test="",
                    source_row=row_idx,
                )
                loaded += 1
            return loaded
        finally:
            wb.close()

    @staticmethod
    def _extract_entry_point(code: str) -> str:
        try:
            tree = ast.parse(code)
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    return node.name
        except SyntaxError:
            pass
        return "solution"

    def list_datasets(self) -> List[DatasetSummary]:
        """Kayıtlı veri setlerini ve problem sayılarını döndürür."""
        return [
            DatasetSummary(
                name=name,
                role=self.DATASET_ROLES.get(name, "Özel Veri Seti"),
                count=len(problems),
            )
            for name, problems in self._datasets.items()
        ]

    def list_problems(self, dataset_name: str) -> List[DatasetProblem]:
        """Belirtilen veri setindeki tüm problemleri döndürür."""
        return list(self._datasets.get(dataset_name, {}).values())

    def get_by_id(self, dataset_name: str, task_id: str) -> Optional[DatasetProblem]:
        """Veri seti ve tekil task_id ile problem döndürür."""
        return self._datasets.get(dataset_name, {}).get(task_id)
