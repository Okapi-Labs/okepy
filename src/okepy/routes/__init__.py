"""Route maps for FastAPI, Flask and Django: every endpoint and whether it needs a login."""

from okepy.routes.extract import extract_routes
from okepy.routes.models import Route

__all__ = ["Route", "extract_routes"]
