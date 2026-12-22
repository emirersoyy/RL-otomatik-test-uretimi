"""User Story 1 API Rotaları: HumanEval veri seti ve Graph oluşturma."""

import json
from typing import List

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.models.schemas import (
    DatasetProblem,
    DatasetSummary,
    GraphRequest,
    GraphResponse,
    HumanEvalProblem,
)
from app.repositories.dataset_repository import DatasetRepository
from app.repositories.humaneval_repository import HumanEvalRepository
from app.services.graph_service import GraphService

router = APIRouter(prefix="/api/story1", tags=["User Story 1 - HumanEval & Graph"])

_repo = HumanEvalRepository()
_dataset_repo = DatasetRepository()
_graph_service = GraphService()


@router.get("/humaneval", response_model=List[HumanEvalProblem])
def list_humaneval_problems() -> List[HumanEvalProblem]:
    """HumanEval veri setindeki problemleri listeler."""
    return _repo.list_all()


@router.post("/humaneval/upload")
async def upload_humaneval_jsonl(file: UploadFile = File(...)) -> dict:
    """Kullanıcının kendi HumanEval .jsonl dosyasını yüklemesini sağlar."""
    filename = (file.filename or "").lower()
    if filename.endswith((".xlsx", ".xls")):
        raise HTTPException(
            status_code=400,
            detail="HumanEval uç noktası yalnızca .jsonl kabul eder; .xlsx dosyaları için US-6 veri seti yüklemesini kullanın.",
        )
    try:
        raw = await file.read()
        text = raw.decode("utf-8")
        count = _repo.load_from_jsonl_text(text, replace=False)
        return {"status": "ok", "loaded": count, "total": len(_repo.list_all())}
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"Geçersiz JSONL dosyası: {exc}") from exc


@router.post("/graph", response_model=GraphResponse)
def generate_code_graph(payload: GraphRequest) -> GraphResponse:
    """Verilen Python kodundan CFG, AST veya Call Graph verisi üretir."""
    try:
        return _graph_service.build_graph(payload.code, payload.graph_type)
    except SyntaxError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Python sözdizimi hatası (satır {exc.lineno}): {exc.msg}",
        ) from exc


@router.get("/datasets", response_model=List[DatasetSummary])
def list_all_datasets() -> List[DatasetSummary]:
    """4 deney veri setinin (HumanEval, Small67, TestGenEvalLite, TestGenEval) özetini döndürür."""
    return _dataset_repo.list_datasets()


@router.get("/datasets/{dataset_name}", response_model=List[DatasetProblem])
def list_dataset_problems(dataset_name: str) -> List[DatasetProblem]:
    """Belirtilen veri setindeki problemleri tekil task_id ile listeler."""
    problems = _dataset_repo.list_problems(dataset_name)
    if not problems:
        raise HTTPException(status_code=404, detail=f"Veri seti bulunamadı veya boş: {dataset_name}")
    return problems
