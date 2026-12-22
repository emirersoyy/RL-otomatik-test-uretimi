"""User Story 6 (K2-5) API Rotaları: 4 Veri Seti Toplu Test & CSV/JSON/HTML Raporlama."""

import json
from typing import List, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse, PlainTextResponse

from app.models.schemas import (
    BatchJobStatus,
    BatchRunRequest,
    BatchRunResponse,
    DatasetSummary,
)
from app.repositories.dataset_repository import DatasetRepository
from app.services.batch_service import BatchService

router = APIRouter(prefix="/api/story6", tags=["User Story 6 - Toplu Test & Raporlama"])

_repo = DatasetRepository()
_batch_service = BatchService(dataset_repo=_repo)


@router.get("/datasets", response_model=List[DatasetSummary])
def list_datasets() -> List[DatasetSummary]:
    """4 deney veri setinin özetini döndürür."""
    return _repo.list_datasets()


@router.post("/upload")
async def upload_dataset_jsonl(
    dataset_name: str = Form(...),
    file: UploadFile = File(...),
) -> dict:
    """Seçilen veri setine özel .jsonl veya .xlsx dosyası yükler."""
    if not dataset_name or not dataset_name.strip():
        raise HTTPException(status_code=400, detail="Veri seti adı boş olamaz.")
    filename = (file.filename or "").lower()
    try:
        raw = await file.read()
        if filename.endswith((".xlsx", ".xls")):
            count = _repo.load_xlsx_bytes(dataset_name.strip(), raw, replace=False)
        else:
            text = raw.decode("utf-8")
            count = _repo.load_jsonl_text(dataset_name.strip(), text, replace=False)
        return {"status": "ok", "dataset": dataset_name.strip(), "loaded": count}
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"Geçersiz veri seti dosyası: {exc}") from exc


@router.post("/run-batch", response_model=BatchRunResponse)
def run_batch_sync(payload: BatchRunRequest) -> BatchRunResponse:
    """3 aşamalı data-leakage-free toplu testi senkron çalıştırır."""
    if not payload.datasets:
        raise HTTPException(status_code=400, detail="En az bir veri seti seçilmelidir.")
    return _batch_service.run_batch(payload)


@router.post("/run-batch-async", response_model=BatchJobStatus)
def run_batch_async(payload: BatchRunRequest) -> BatchJobStatus:
    """Toplu testi arka planda başlatır ve ilerleme takibi için job_id döndürür."""
    if not payload.datasets:
        raise HTTPException(status_code=400, detail="En az bir veri seti seçilmelidir.")
    return _batch_service.start_async_batch(payload)


@router.get("/jobs/{job_id}", response_model=BatchJobStatus)
def get_batch_job_status(job_id: str) -> BatchJobStatus:
    """Çalışan toplu test işinin anlık ilerleme durumunu döndürür."""
    job = _batch_service.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Toplu test işi bulunamadı.")
    return job


@router.get("/export/{batch_id}")
def export_batch_report(
    batch_id: str,
    format: Literal["csv", "json", "html"] = Query(default="csv"),
):
    """Tamamlanan toplu test sonucunu CSV, JSON veya yazdırılabilir HTML olarak dışa aktarır."""
    if format == "csv":
        content = _batch_service.export_csv(batch_id)
        if content is None:
            raise HTTPException(status_code=404, detail="Rapor bulunamadı.")
        return PlainTextResponse(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="batch_report_{batch_id}.csv"'},
        )
    if format == "json":
        content = _batch_service.export_json(batch_id)
        if content is None:
            raise HTTPException(status_code=404, detail="Rapor bulunamadı.")
        return PlainTextResponse(
            content=content,
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="batch_report_{batch_id}.json"'},
        )

    html_content = _batch_service.export_html(batch_id)
    if html_content is None:
        raise HTTPException(status_code=404, detail="Rapor bulunamadı.")
    return HTMLResponse(content=html_content)
