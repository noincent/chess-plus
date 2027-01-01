"""Local workbench. A real-data process has one operator-selected profile."""

import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .catalog import CatalogError
from .conversation import Reports, SessionExpired
from .lexicon import translate
from .presentation import Language, workspace_info
from .types import Clarify

STATIC = Path(__file__).with_name("static")


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    workspace: str = Field(min_length=1, max_length=100)
    question: str = Field(min_length=1, max_length=500)
    session: str | None = Field(default=None, min_length=1, max_length=64)


class TemplateQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    workspace: str = Field(min_length=1, max_length=100)
    template: dict


def make_app(reports: Reports):
    app = FastAPI(title="CHESS+ local reporting", docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def local_requests(req: Request, call_next):
        if req.method == "POST":
            origin = req.headers.get("origin")
            if origin and origin != f"http://{req.headers.get('host')}":
                return JSONResponse({"detail": "Use the local workbench."}, status_code=403)
            if req.headers.get("content-type", "").split(";")[0].strip() != "application/json":
                return JSONResponse({"detail": "Send JSON."}, status_code=415)
        response = await call_next(req)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
                "Referrer-Policy": "no-referrer",
            }
        )
        return response

    @app.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    @app.get("/app.js")
    def script():
        return FileResponse(STATIC / "app.js", media_type="text/javascript")

    @app.get("/i18n.js")
    def translations():
        return FileResponse(STATIC / "i18n.js", media_type="text/javascript")

    @app.get("/styles.css")
    def css():
        return FileResponse(STATIC / "styles.css")

    @app.get("/api/workspaces")
    def catalog(lang: Language = "en"):
        return {
            "demo": reports.demo,
            "planner": reports.planner_name,
            "workspaces": [workspace_info(w, lang, reports.demo) for w in reports.spaces.values()],
        }

    @app.post("/api/query")
    def query(body: Query, lang: Language = "en"):
        return dispatch(body, lang)

    @app.post("/api/run")
    def run_template(body: TemplateQuery, lang: Language = "en"):
        return dispatch(body, lang)

    def dispatch(body, lang):
        if body.workspace not in reports.spaces:
            raise HTTPException(404, translate("Unknown workspace.", lang))
        try:
            if isinstance(body, TemplateQuery):
                return reports.apply_template(body.workspace, body.template, lang)
            return reports.ask(body.workspace, body.question, body.session, lang)
        except Clarify as exc:
            raise HTTPException(422, translate(str(exc), lang)) from None
        except SessionExpired as exc:
            raise HTTPException(409, translate(str(exc), lang)) from None
        except (sqlite3.Error, CatalogError, ArithmeticError):
            raise HTTPException(
                503, translate("Query unavailable. Check the database and reporting profile.", lang)
            ) from None

    return app
