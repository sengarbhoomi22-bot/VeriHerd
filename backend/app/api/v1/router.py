"""Aggregator router for API version 1 endpoints."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    ai,
    animals,
    assistant,
    auth,
    calfcare,
    cooperatives,
    farms,
    interventions,
    passports,
    recovery,
    reproduction,
    traceability,
    welfare,
)

api_v1_router = APIRouter()
api_v1_router.include_router(auth.router)
api_v1_router.include_router(farms.router)
api_v1_router.include_router(cooperatives.router)
api_v1_router.include_router(animals.router)
api_v1_router.include_router(reproduction.router)
api_v1_router.include_router(recovery.router)
api_v1_router.include_router(interventions.router)
api_v1_router.include_router(welfare.router)
api_v1_router.include_router(passports.router)
api_v1_router.include_router(traceability.router)
api_v1_router.include_router(calfcare.router)
api_v1_router.include_router(ai.router)
api_v1_router.include_router(assistant.router)

__all__ = ["api_v1_router"]
