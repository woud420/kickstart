"""FastAPI application entrypoint for {{ service_name }}."""

from fastapi import FastAPI

from .config import get_settings
{% if example %}
from .routes import health_router, users_router
{% else %}
from .routes import health_router
{% endif %}


def create_app() -> FastAPI:
    """Create the FastAPI application."""
    settings = get_settings()
    app = FastAPI(title=settings.service_name, version="0.1.0")
    app.include_router(health_router)
{% if example %}
    app.include_router(users_router)
{% endif %}
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(app, host=settings.host, port=settings.port)
