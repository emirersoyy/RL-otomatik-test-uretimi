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
        parsed_problems: List[HumanEvalProblem] = []
        for idx, raw_line in enumerate(jsonl_text.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError(f"Satır {idx} geçerli bir JSON nesnesi (dict) değil.")
            raw_task_id = item.get("task_id")
            if not isinstance(raw_task_id, str) or not raw_task_id.strip():
                raise ValueError(f"Satır {idx} içinde geçerli 'task_id' alanı bulunamadı.")
            prompt = item.get("prompt", "")
            solution = item.get("canonical_solution", "")
            entry_point = item.get("entry_point", "solution")
            test_code = item.get("test", "")
            if not all(isinstance(v, str) for v in (prompt, solution, entry_point, test_code)):
                raise ValueError(f"Satır {idx} metin alanları geçersiz tipte.")
            full_code = (item.get("full_code") if isinstance(item.get("full_code"), str) else f"{prompt}{solution}").strip() + "\n"
            parsed_problems.append(
                HumanEvalProblem(
                    task_id=raw_task_id.strip(),
                    entry_point=entry_point.strip() or "solution",
                    prompt=prompt,
                    canonical_solution=solution,
                    test=test_code,
                    full_code=full_code,
                )
            )

        if not parsed_problems and not replace:
            raise ValueError("JSONL dosyasında yüklenecek geçerli kayıt bulunamadı.")

        if replace:
            self._problems.clear()
        for problem in parsed_problems:
            self._problems[problem.task_id] = problem
        return len(parsed_problems)

    def list_all(self) -> List[HumanEvalProblem]:
        """Tüm yüklü HumanEval problemlerini döndürür."""
        return list(self._problems.values())

    def get_by_id(self, task_id: str) -> Optional[HumanEvalProblem]:
        """task_id ile tek bir problemi döndürür."""
        return self._problems.get(task_id)
