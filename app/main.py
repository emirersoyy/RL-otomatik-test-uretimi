"""FastAPI Web Uygulaması Ana Giriş Noktası."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.routers.story1_router import router as story1_router
from app.routers.story2_router import router as story2_router
from app.routers.story3_4_router import router as story3_4_router
from app.routers.story5_router import router as story5_router
from app.routers.story6_router import router as story6_router
from app.services.sandbox_runner import SandboxRunner

BASE_DIR = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Uygulama kapanışında kalıcı Sandbox alt sürecini güvenli şekilde sonlandırır."""
    try:
        yield
    finally:
        SandboxRunner.get_shared().close()


app = FastAPI(
    title="RL ile Otomatik TestCase Hazırlama",
    description="Yazılım Sınama Proje I - Reinforcement Learning Tabanlı Test Üretimi ve Analiz Platformu",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

app.include_router(story1_router)
app.include_router(story2_router)
app.include_router(story3_4_router)
app.include_router(story5_router)
app.include_router(story6_router)


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Kabul testlerinde beklenmeyen hataların uygulamayı çökertmesini önleyen kalkan."""
    return JSONResponse(
        status_code=500,
        content={
            "detail": f"Sunucu içi güvenli yakalanan hata ({type(exc).__name__}): {exc}",
        },
    )


@app.get("/", response_class=FileResponse)
def home() -> FileResponse:
    """Ana web arayüzünü sunar."""
    return FileResponse(BASE_DIR / "templates" / "index.html")
