"""AWS Lambda entrypoint for the FastAPI HTTP application via Mangum."""

from __future__ import annotations

from mangum import Mangum

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.services.adaptive_route_service import register_handlers as register_route_handlers
from app.services.progress_service import register_handlers
from main import app

configure_logging(get_settings().LOG_LEVEL)
register_handlers()
register_route_handlers()

handler = Mangum(app, lifespan="off")
