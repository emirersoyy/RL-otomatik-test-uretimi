"""User Story 3, 4 ve Opsiyonel Tahminleme (K1-2 & K1-3) FastAPI Rotaları."""

from fastapi import APIRouter, HTTPException

from app.models.schemas import (
    CoverageReport,
    ManualCoverageRequest,
    RLCoverageRequest,
    RLCoverageResponse,
)
from app.services.rl_agent_service import RLAgentService

router = APIRouter(
    prefix="/api/story3",
    tags=["User Story 3 & 4 - RL Otomatik Test Üretimi & Cover Rate"],
)

_rl_service = RLAgentService()


@router.post("/evaluate-manual", response_model=CoverageReport)
def evaluate_manual_coverage(payload: ManualCoverageRequest) -> CoverageReport:
    """Kullanıcının kaynak kodunu ve kendi yazdığı test kodunu izole çalıştırıp Cover Rate döner."""
    if not payload.code.strip():
        raise HTTPException(status_code=400, detail="Kaynak kod boş olamaz.")
    return _rl_service.evaluate_manual_tests(
        code=payload.code,
        test_code=payload.test_code,
        timeout_sec=payload.timeout_sec,
    )


@router.post("/generate-rl", response_model=RLCoverageResponse)
def generate_rl_tests_and_coverage(payload: RLCoverageRequest) -> RLCoverageResponse:
    """LLM kullanmadan Tabular Q-Learning ile pytest testleri üretir, Cover Rate ve tahminleri döner."""
    if not payload.code.strip():
        raise HTTPException(status_code=400, detail="Kaynak kod boş olamaz.")
    return _rl_service.generate_tests_and_coverage(payload)
