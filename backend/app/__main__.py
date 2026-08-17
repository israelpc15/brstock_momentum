"""Uvicorn entry: python -m app."""

from app.config import get_settings
from app.main import app

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.api_host, port=settings.api_port, reload=True)
