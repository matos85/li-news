from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .database import Base, engine
from .routers.api import router as api_router

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="Личный календарь и новости",
    description="Тестовое задание: персональный кабинет с привычками, календарём и адаптивной лентой.",
    version="1.0.0",
)

Base.metadata.create_all(bind=engine)
app.include_router(api_router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")
