"""Shared FastAPI dependency providers.

Database session injection is exposed here so endpoint modules can import
common dependencies from a single place. Future dependencies (such as
`get_current_user`, role guards, and pagination helpers) belong here.
"""

from app.db.session import get_db

__all__ = ["get_db"]
