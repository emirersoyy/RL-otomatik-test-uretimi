"""FastAPI Web Uygulaması Ana Giriş Noktası."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.routers.story1_router import router as story1_router
from app.routers.story2_router import router as story2_router

BASE_DIR = Path(__file__).resolve().parents[1]

app = FastAPI(
    title="RL ile Otomatik TestCase Hazırlama",
    description="Yazılım Sınama Proje I - Reinforcement Learning Tabanlı Test Üretimi ve Analiz Platformu",
    version="1.0.0",
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

app.include_router(story1_router)
app.include_router(story2_router)


@app.get("/", response_class=FileResponse)
def home() -> FileResponse:
    """Ana web arayüzünü sunar."""
    return FileResponse(BASE_DIR / "templates" / "index.html")
