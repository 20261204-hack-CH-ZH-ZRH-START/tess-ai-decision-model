"""FastAPI + Uvicorn HTTP interface for System-One routing and conformal calibration."""

from __future__ import annotations

import importlib
from typing import Any

from application.system_one_service import SystemOneService
from config import Config
from domain.errors import DecisionModelError
from infrastructure.logging_redactor import get_structured_logger

SECURITY_HEADERS: dict[str, str] = {
    "Cache-Control": "no-store, max-age=0",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}


def _err(code: str, message: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message}}


class DecisionModelApiDispatcher:
    """Framework-agnostic HTTP router backing FastAPI endpoints and stdlib unit tests."""

    def __init__(
        self,
        config: Config | None = None,
        service: SystemOneService | None = None,
    ) -> None:
        self.config = config or Config.from_env()
        self.service = service or SystemOneService(self.config)
        self._logger = get_structured_logger(__name__, self.config.log_level)

    def handle_http(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> tuple[int, dict[str, str], dict[str, Any]]:
        """Dispatch GET /healthz, GET /v1/model/info, POST /v1/systemone, POST /v1/calibrate."""
        verb = method.upper()
        clean_path = path.split("?", 1)[0]
        try:
            if verb == "GET" and clean_path == "/healthz":
                return 200, dict(SECURITY_HEADERS), self.service.health_status()
            if verb == "GET" and clean_path == "/v1/model/info":
                return 200, dict(SECURITY_HEADERS), self.service.model_info()
            if verb == "POST" and clean_path == "/v1/systemone":
                if not isinstance(payload, dict):
                    return 400, dict(SECURITY_HEADERS), _err("invalid_json", "JSON object body required.")
                return 200, dict(SECURITY_HEADERS), self.service.evaluate_system_one(payload).to_dict()
            if verb == "POST" and clean_path == "/v1/calibrate":
                body = payload if isinstance(payload, dict) else {}
                return 200, dict(SECURITY_HEADERS), self.service.calibrate(body).to_dict()
            return 404, dict(SECURITY_HEADERS), _err("not_found", f"Route {verb} {clean_path} not found.")
        except DecisionModelError as exc:
            return exc.status_code, dict(SECURITY_HEADERS), _err(exc.error_code, str(exc))
        except Exception as exc:  # pragma: no cover - defensive boundary
            self._logger.error("Unhandled decision model HTTP error", extra={"context": {"err": str(exc)}})
            return 500, dict(SECURITY_HEADERS), _err("internal_error", "Internal System-One failure.")


def create_app(
    config: Config | None = None,
    service: SystemOneService | None = None,
) -> Any:
    """Create production FastAPI ASGI application for tess-ai-decision-model."""
    dispatcher = DecisionModelApiDispatcher(config=config, service=service)
    fastapi_mod = importlib.import_module("fastapi")
    responses_mod = importlib.import_module("fastapi.responses")
    cors_mod = importlib.import_module("fastapi.middleware.cors")

    app = fastapi_mod.FastAPI(
        title="Tess System-One Clinical Router & Conformal Abstention Service",
        version="0.1.0",
        docs_url="/docs",
        redoc_url=None,
    )
    _attach_cors(app, cors_mod.CORSMiddleware, dispatcher.config)
    _register_routes(app, dispatcher, responses_mod.JSONResponse)
    return app


def _attach_cors(app: Any, cors_cls: Any, config: Config) -> None:
    if not config.allowed_origins:
        return
    app.add_middleware(
        cors_cls,
        allow_origins=list(config.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )


def _register_routes(
    app: Any, dispatcher: DecisionModelApiDispatcher, json_resp_cls: Any
) -> None:
    @app.get("/healthz")
    async def healthz() -> Any:
        code, headers, body = dispatcher.handle_http("GET", "/healthz")
        return json_resp_cls(content=body, status_code=code, headers=headers)

    @app.get("/v1/model/info")
    async def model_info() -> Any:
        code, headers, body = dispatcher.handle_http("GET", "/v1/model/info")
        return json_resp_cls(content=body, status_code=code, headers=headers)

    @app.post("/v1/systemone")
    async def systemone(request: Any) -> Any:
        return await _handle_post_json(request, dispatcher, "/v1/systemone", json_resp_cls)

    @app.post("/v1/calibrate")
    async def calibrate(request: Any) -> Any:
        return await _handle_post_json(request, dispatcher, "/v1/calibrate", json_resp_cls, allow_empty=True)


async def _handle_post_json(
    request: Any,
    dispatcher: DecisionModelApiDispatcher,
    route: str,
    json_resp_cls: Any,
    allow_empty: bool = False,
) -> Any:
    raw = await request.body()
    if not raw and allow_empty:
        code, headers, body = dispatcher.handle_http("POST", route, {})
        return json_resp_cls(content=body, status_code=code, headers=headers)
    try:
        payload = await request.json()
    except Exception:
        return json_resp_cls(
            content=_err("invalid_json", "Malformed JSON request body."),
            status_code=400,
            headers=dict(SECURITY_HEADERS),
        )
    code, headers, body = dispatcher.handle_http("POST", route, payload)
    return json_resp_cls(content=body, status_code=code, headers=headers)
