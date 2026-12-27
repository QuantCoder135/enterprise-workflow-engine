"""FastAPI application entry point."""

import logging
import re
import uuid

from fastapi import FastAPI

from app.api.v1.health import router as health_router
from app.core.config import get_settings
from app.core.request_context import request_id_var
from app.modules.audit.routes import router as audit_router
from app.modules.auth.routes import router as auth_router
from app.modules.organizations.routes import router as organizations_router
from app.modules.workflows.approval_routes import router as approval_router
from app.modules.workflows.execution_routes import router as workflow_instances_router
from app.modules.workflows.routes import router as workflow_templates_router

settings = get_settings()
app = FastAPI(title=settings.app_name, debug=settings.app_debug)
app.include_router(health_router, prefix=settings.api_v1_prefix)
app.include_router(auth_router, prefix=settings.api_v1_prefix)
app.include_router(organizations_router, prefix=settings.api_v1_prefix)
app.include_router(workflow_templates_router, prefix=settings.api_v1_prefix)
app.include_router(workflow_instances_router, prefix=settings.api_v1_prefix)
app.include_router(approval_router, prefix=settings.api_v1_prefix)
app.include_router(audit_router, prefix=settings.api_v1_prefix)

logger = logging.getLogger("enterprise_workflow_engine")


@app.middleware("http")
async def request_correlation(request, call_next):
    incoming = request.headers.get("x-request-id", "")
    request_id = (
        incoming
        if len(incoming) <= 100 and re.fullmatch(r"[A-Za-z0-9._-]+", incoming)
        else str(uuid.uuid4())
    )
    token = request_id_var.set(request_id)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request_completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
            },
        )
        return response
    finally:
        request_id_var.reset(token)
