from fastapi import FastAPI, status
from prometheus_client import make_asgi_app
from sqlalchemy import text
from starlette.requests import Request
from starlette.responses import JSONResponse

from payment_service.api.middleware import RequestContextMiddleware
from payment_service.api.v1.payments import router
from payment_service.config import settings
from payment_service.logging_config import configure_logging
from payment_service.sentry_config import init_sentry

configure_logging(
    log_level=settings.log_level,
    json_format=settings.log_format == 'json',
)
init_sentry(settings.sentry_dsn)

app = FastAPI(title='Payment Service', version='0.1.0')
app.add_middleware(RequestContextMiddleware)
app.include_router(router)

# Prometheus metrics endpoint — scrape at /metrics
app.mount('/metrics', make_asgi_app())


@app.get('/health', tags=['system'])
async def health(request: Request) -> JSONResponse:
    """Liveness + readiness probe — checks DB connectivity."""
    from payment_service.infrastructure.database import AsyncSessionFactory

    db_status = 'ok'
    http_status = status.HTTP_200_OK
    try:
        async with AsyncSessionFactory() as session:
            await session.execute(text('SELECT 1'))
    except Exception:
        db_status = 'error'
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(
        content={'status': 'ok' if http_status == status.HTTP_200_OK else 'degraded', 'db': db_status},
        status_code=http_status,
    )
