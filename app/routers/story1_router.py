"""User Story 1 API Rotaları: HumanEval veri seti ve Graph oluşturma."""

import json
from typing import List

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.models.schemas import GraphRequest, GraphResponse, HumanEvalProblem
from app.repositories.humaneval_repository import HumanEvalRepository
from app.services.graph_service import GraphService

router = APIRouter(prefix="/api/story1", tags=["User Story 1 - HumanEval & Graph"])

_repo = HumanEvalRepository()
_graph_service = GraphService()


@router.get("/humaneval", response_model=List[HumanEvalProblem])
def list_humaneval_problems() -> List[HumanEvalProblem]:
    """HumanEval veri setindeki problemleri listeler."""
    return _repo.list_all()


@router.post("/humaneval/upload")
async def upload_humaneval_jsonl(file: UploadFile = File(...)) -> dict:
    """Kullanıcının kendi HumanEval .jsonl dosyasını yüklemesini sağlar."""
    try:
        raw = await file.read()
        text = raw.decode("utf-8")
        count = _repo.load_from_jsonl_text(text, replace=False)
        return {"status": "ok", "loaded": count, "total": len(_repo.list_all())}
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=f"Geçersiz JSONL dosyası: {exc}") from exc


@router.post("/graph", response_model=GraphResponse)
def generate_code_graph(payload: GraphRequest) -> GraphResponse:
    """Verilen Python kodundan CFG veya AST graph verisi üretir."""
    try:
        return _graph_service.build_graph(payload.code, payload.graph_type)
    except SyntaxError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Python sözdizimi hatası (satır {exc.lineno}): {exc.msg}",
        ) from exc
