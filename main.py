import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.config import settings
from api.core.database import get_db
from api.core.http_cache import ConditionalGetCacheMiddleware
from api.core.rate_limit import limiter
from api.routers import anos, marcas, modelos, versoes

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Veículo Dados BR",
        description=(
            "Public REST API with structured technical specifications for vehicles in Brazil. "
            "Data is collected from third-party sources; source and verification metadata are "
            "provided where available. This project is not an official FIPE or manufacturer API."
        ),
        version="2.1.0",
        contact={
            "name": "GitHub",
            "url": "https://github.com/4gu14r/veiculo-dados-br",
        },
        license_info={"name": "MIT"},
        lifespan=lifespan,
    )

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    # Keep CORS outside the cache middleware so 304 responses also receive CORS headers.
    app.add_middleware(
        ConditionalGetCacheMiddleware,
        max_age_seconds=settings.HTTP_CACHE_MAX_AGE_SECONDS,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_methods=["GET"],
        allow_headers=["*"],
        expose_headers=[
            "X-Total-Count",
            "X-Page",
            "X-Page-Limit",
            "X-Total-Pages",
            "Retry-After",
            "X-RateLimit-Limit",
            "X-RateLimit-Remaining",
            "ETag",
            "Cache-Control",
        ],
    )

    def check_health(db: Session = Depends(get_db)):
        try:
            db.execute(text("SELECT 1"))
            return {"status": "ok", "version": "2.1.0", "database": "connected"}
        except Exception as exc:
            logger.exception("Health check could not reach the database: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database is currently unavailable.",
            ) from exc

    app.get("/", tags=["Health"], summary="Health check")(check_health)
    app.get("/health", tags=["Health"], summary="Health check")(check_health)

    app.include_router(marcas.router, prefix="/api/v1/marcas", tags=["Marcas"])
    app.include_router(modelos.router, prefix="/api/v1/modelos", tags=["Modelos"])
    app.include_router(anos.router, prefix="/api/v1/anos", tags=["Anos"])
    app.include_router(versoes.router, prefix="/api/v1/versoes", tags=["Versões"])

    return app


app = create_app()
