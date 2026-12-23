"""Aggregator router for API version 1 endpoints."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    animals,
    auth,
    cooperatives,
    farms,
    interventions,
    recovery,
    reproduction,
)

api_v1_router = APIRouter()
api_v1_router.include_router(auth.router)
api_v1_router.include_router(farms.router)
api_v1_router.include_router(cooperatives.router)
api_v1_router.include_router(animals.router)
api_v1_router.include_router(reproduction.router)
api_v1_router.include_router(recovery.router)
api_v1_router.include_router(interventions.router)

__all__ = ["api_v1_router"]
