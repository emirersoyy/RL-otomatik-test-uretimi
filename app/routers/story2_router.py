"""User Story 2 API Rotaları: Python kodundan en az 10 adet metrik üretimi."""

from fastapi import APIRouter, HTTPException

from app.models.schemas import MetricsRequest, MetricsResponse
from app.services.metrics_service import MetricsService

router = APIRouter(prefix="/api/story2", tags=["User Story 2 - Kod Metrikleri"])

_metrics_service = MetricsService()


@router.post("/metrics", response_model=MetricsResponse)
def analyze_code_metrics(payload: MetricsRequest) -> MetricsResponse:
    """Verilen Python kodundan 16 adet kod metriği üretir."""
    try:
        return _metrics_service.analyze_code(payload.code)
    except SyntaxError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Python sözdizimi hatası (satır {exc.lineno}): {exc.msg}",
        ) from exc
