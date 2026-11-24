"""Giữ factory public tương thích lệnh uvicorn insightagent.api:create_app."""
from insightagent.api.app import create_app

__all__ = ["create_app"]
