"""User Story 5 FastAPI Rotaları: AST Mutasyon Skoru, Süre ve Derlenme Oranı (K1-4)."""

from fastapi import APIRouter, HTTPException

from app.models.schemas import MutationRequest, MutationResponse
from app.services.mutation_service import MutationService

router = APIRouter(
    prefix="/api/story5",
    tags=["User Story 5 - Mutation Score, Süre & Compilation Rate"],
)

_mutation_service = MutationService()


@router.post("/analyze", response_model=MutationResponse)
def analyze_mutation_and_quality(payload: MutationRequest) -> MutationResponse:
    """Kaynak kod ve test paketi için Mutation Score, Execution Time ve Compilation Rate hesaplar."""
    if not payload.code.strip():
        raise HTTPException(status_code=400, detail="Kaynak kod boş olamaz.")
    return _mutation_service.analyze(payload)
