from fastapi import FastAPI

from app.core.config import settings
from app.database.connection import engine, Base
from app.api.routes import transactions


Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.API_VERSION
)


app.include_router(
    transactions.router,
    prefix="/api/v1/transactions",
    tags=["Transactions"]
)


@app.get("/")
def root():

    return {
        "message": "FinSentry AI Backend Running"
    }


@app.get("/health")
def health():

    return {
        "status": "healthy",
        "service": "FinSentry Backend"
    }