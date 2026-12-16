
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.database.connection import engine, Base
from app.database import models
from app.api.routes import transactions


# Create database tables
Base.metadata.create_all(bind=engine)


# Initialize FastAPI
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.API_VERSION
)


# Allow frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Register API routes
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
