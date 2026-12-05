"""HumanEval veri seti erişim katmanı (Singleton Repository Pattern)."""

import json
from pathlib import Path
from typing import Dict, List, Optional

from app.models.schemas import HumanEvalProblem


class HumanEvalRepository:
    """HumanEval problemlerini JSONL dosyasından yükleyen Singleton repository."""

    _instance: Optional["HumanEvalRepository"] = None

    def __new__(cls, data_path: Optional[Path] = None) -> "HumanEvalRepository":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, data_path: Optional[Path] = None) -> None:
        if self._initialized:
            return
        base_dir = Path(__file__).resolve().parents[2]
        self._data_path = data_path or (base_dir / "data" / "humaneval_samples.jsonl")
        self._problems: Dict[str, HumanEvalProblem] = {}
        self._load_from_file(self._data_path)
        self._initialized = True

    def _load_from_file(self, path: Path) -> None:
        if not path.exists():
            return
        content = path.read_text(encoding="utf-8")
        self.load_from_jsonl_text(content, replace=True)

    def load_from_jsonl_text(self, jsonl_text: str, replace: bool = False) -> int:
        """JSONL metninden HumanEval problemlerini yükler."""
        if replace:
            self._problems.clear()

        loaded_count = 0
        for raw_line in jsonl_text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            item = json.loads(line)
            prompt = item.get("prompt", "")
            solution = item.get("canonical_solution", "")
            full_code = f"{prompt}{solution}".strip() + "\n"
            problem = HumanEvalProblem(
                task_id=item["task_id"],
                entry_point=item.get("entry_point", "solution"),
                prompt=prompt,
                canonical_solution=solution,
                test=item.get("test", ""),
                full_code=full_code,
            )
            self._problems[problem.task_id] = problem
            loaded_count += 1
        return loaded_count

    def list_all(self) -> List[HumanEvalProblem]:
        """Tüm yüklü HumanEval problemlerini döndürür."""
        return list(self._problems.values())

    def get_by_id(self, task_id: str) -> Optional[HumanEvalProblem]:
        """task_id ile tek bir problemi döndürür."""
        return self._problems.get(task_id)
