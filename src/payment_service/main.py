from fastapi import FastAPI

from payment_service.api.v1.payments import router

app = FastAPI(title='Payment Service', version='0.1.0')

app.include_router(router)


@app.get('/health', tags=['system'])
async def health() -> dict[str, str]:
    return {'status': 'ok'}
