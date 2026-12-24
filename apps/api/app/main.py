from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.db import get_connection, init_database
from app.modules.diet.router import router as diet_router
from app.modules.exercises.router import router as exercises_router
from app.modules.foods.router import router as foods_router
from app.modules.imports.router import router as imports_router
from app.modules.plans.router import router as plans_router
from app.modules.system.router import router as system_router
from app.modules.tasks.router import router as tasks_router
from app.modules.workouts.router import router as workouts_router
from app.schemas.common import error_response


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    settings = custom_settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_database(settings.db_path)
        conn = get_connection(settings.db_path)
        try:
            with conn:
                conn.execute(
                    """
                    UPDATE video_imports
                    SET status = CASE WHEN video_path IS NOT NULL AND video_path != '' THEN 'analysis_failed' ELSE 'failed' END,
                        error_message = '服务重启中断了后台任务，点击「AI 重新拆解」即可继续（已提取的本地时间轴会保留）。',
                        progress_message = '后台任务因服务重启中断，可点击「AI 重新拆解」继续。',
                        updated_at = datetime('now')
                    WHERE status IN ('pending', 'downloading', 'transcribing', 'analyzing')
                    """
                )
        finally:
            conn.close()
        yield

    app = FastAPI(
        title="Fit & Flow API",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
        return JSONResponse(
            status_code=exc.status_code,
            content=error_response(code, str(exc.detail)),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ):
        first = exc.errors()[0] if exc.errors() else {}
        msg = first.get("msg", "参数校验失败")
        return JSONResponse(
            status_code=400,
            content=error_response("VALIDATION_ERROR", msg),
        )

    # Mount modular API routers
    app.include_router(system_router)
    app.include_router(diet_router)
    app.include_router(foods_router)
    app.include_router(tasks_router)
    app.include_router(exercises_router)
    app.include_router(imports_router)
    app.include_router(plans_router)
    app.include_router(workouts_router)

    # Serve built Vue 3 SPA if available (single-port self-hosted mode)
    index_html = settings.web_dist_dir / "index.html"
    if index_html.exists():
        assets_dir = settings.web_dist_dir / "assets"
        if assets_dir.exists():
            app.mount(
                "/assets",
                StaticFiles(directory=str(assets_dir)),
                name="static-assets",
            )

        @app.get("/{full_path:path}", include_in_schema=False)
        async def spa_fallback(full_path: str):
            if full_path.startswith("api/"):
                return JSONResponse(
                    status_code=404,
                    content=error_response("API_NOT_FOUND", f"接口不存在: /{full_path}"),
                )
            candidate = (settings.web_dist_dir / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and settings.web_dist_dir in candidate.parents
            ):
                return FileResponse(candidate)
            return FileResponse(index_html)

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run("app.main:app", host=cfg.host, port=cfg.port, reload=False)
