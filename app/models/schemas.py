"""Pydantic şemaları (N-Katmanlı Mimari - Model Katmanı)."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class HumanEvalProblem(BaseModel):
    """Tek bir HumanEval problemi."""

    task_id: str
    entry_point: str
    prompt: str
    canonical_solution: str
    test: str
    full_code: str = ""


class GraphRequest(BaseModel):
    """Graph oluşturma isteği."""

    code: str = Field(..., min_length=1, description="Analiz edilecek Python kaynak kodu")
    graph_type: Literal["cfg", "ast"] = Field(
        default="cfg", description="Graph tipi: cfg (Kontrol Akış) veya ast (Sözdizimi Ağacı)"
    )


class GraphNode(BaseModel):
    """Graph düğümü."""

    id: str
    label: str
    node_type: str
    lineno: Optional[int] = None
    code_snippet: str = ""
    category: str = "statement"


class GraphEdge(BaseModel):
    """Graph kenarı."""

    id: str
    source: str
    target: str
    label: str = ""
    edge_type: str = "normal"


class GraphStats(BaseModel):
    """NetworkX ile hesaplanan temel graph istatistikleri."""

    node_count: int
    edge_count: int
    cyclomatic_complexity_est: int
    max_depth: int
    branch_count: int


class GraphResponse(BaseModel):
    """Graph oluşturma yanıtı."""

    graph_type: str
    nodes: List[GraphNode]
    edges: List[GraphEdge]
    stats: GraphStats
