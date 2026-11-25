"""Composition root HTTP: bootstrap một lần, gắn lifecycle và các router mỏng."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from insightagent.bootstrap import create_services, model_factory_from_settings
from insightagent.core.settings import llm_settings_from_env
from insightagent.domain.models import LiveError
from insightagent.mcp.client import connect
from insightagent.services.runs import RunService
from insightagent.api.routes import conversations, datasets, health, results, sources


async def live_error(request: Request, exc: LiveError) -> JSONResponse:
    """Giữ mã/status công khai; không đưa raw lỗi driver hoặc cấu hình kết nối ra HTTP."""
    status = 404 if exc.code.endswith("NOT_FOUND") else 409 if exc.code in {"SOURCE_BUSY", "RUN_BUSY", "SCHEMA_CHANGED"} else 422
    return JSONResponse(status_code=status, content={"detail": str(exc), "code": exc.code})


def create_app(data_root: Path | None = None, database_url: str | None = None, *,
               sources_config: Path | None = None, model_factory=None, client_factory=None) -> FastAPI:
    """Giữ factory public; bootstrap tường minh sở hữu migration, registry và tài nguyên.

    Có data_root thì dùng storage/catalog cô lập; chỉ cấu hình mặc định được đọc .env.
    API tạo đúng một runner, còn API/MCP dùng chung các service và policy nghiệp vụ.
    """
    bundle = create_services(data_root, database_url, sources_config=sources_config)
    # Composition dùng Groq theo INSIGHTAGENT_LLM_MODEL; RunService chỉ phụ thuộc factory/ports đã inject.
    # Key đọc ở lượt chat đầu tiên nên API không cần key để phục vụ CSV/xem dữ liệu.
    models = model_factory or model_factory_from_settings(llm_settings_from_env())
    # Pin cả storage lẫn catalog đã bootstrap; process MCP có thể chạy từ cwd khác API.
    # URL chứa credential chỉ đi qua env riêng của child, không xuất hiện trong tool/prompt.
    clients = client_factory or (lambda: connect(
        bundle.root, sources_config=bundle.sources_config,
        catalog_url=bundle.catalog.engine.url.render_as_string(hide_password=False)))
    runs = RunService(bundle.sources, model_factory=models, client_factory=clients,
                      repository=bundle.run_repository)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """Runner giữ khóa đến shutdown; luôn giải phóng task/pool kể cả startup lỗi."""
        try:
            await runs.start()
            yield
        finally:
            await runs.close()
            bundle.close()

    app = FastAPI(title="InsightAgent Dataset API", version="0.3.0", lifespan=lifespan)
    # Giữ ba thuộc tính state cũ để integration/host dùng cùng instance đã bootstrap.
    app.state.dataset_service = bundle.datasets
    app.state.source_service = bundle.sources
    app.state.run_service = runs
    app.state.evidence_store = bundle.evidence
    app.state.services = bundle
    app.add_exception_handler(LiveError, live_error)
    for router in (sources.router, conversations.router, health.router, datasets.router, results.router):
        app.include_router(router)
    return app
