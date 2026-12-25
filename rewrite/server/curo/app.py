"""Builds the Curo web app: the shell plus every installed plugin, each behind its switch.

`create_app(settings, plugins)` is the one entry point (the server, tests and previews all use it). At start the shell
database is migrated, new plugins get their default switch, every enabled plugin's database is migrated and its workers
start. All plugin routers are mounted once; a guard answers 404 for a plugin that is off, so switching needs no restart.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Sequence

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel

from . import contract as plugin_mod, migrations
from .config import Settings
from .db import connect
from .log import get_logger
from .contract import Context, Plugin, PluginError
from .shell import schema as shell_schema
from .workers import Supervisor

logger = get_logger(__name__)

API = "/api/v1"


@dataclass
class Runtime:
    """What the running app knows: its settings, the installed plugins and their contexts."""
    settings: Settings
    plugins: dict[str, Plugin]
    contexts: dict[str, Context] = field(default_factory=dict)
    supervisor: Supervisor | None = None

    def shell(self):
        return connect(self.settings.shell_db)

    def enabled(self) -> set[str]:
        with self.shell() as conn:
            return plugin_mod.enabled(conn, self.plugins, self.settings.forced_plugins)

    def is_on(self, key: str) -> bool:
        return key in self.enabled()

    def migrate_plugin(self, key: str) -> list[int]:
        ctx = self.contexts[key]
        with ctx.connect() as conn:
            return migrations.run(conn, ctx.plugin.migrations, key, self.settings.backups_dir)

    def switch(self, key: str, on: bool) -> None:
        with self.shell() as conn:
            plugin_mod.switch(conn, self.plugins, key, on)
        if on:
            self.migrate_plugin(key)
        if self.supervisor:
            self.supervisor.sync(key)


def prepare(settings: Settings, installed: Sequence[Plugin]) -> Runtime:
    """Migrates the shell and the enabled plugins; safe to call on every start."""
    by_key = plugin_mod.validate(installed)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    runtime = Runtime(settings=settings, plugins=by_key)
    runtime.contexts = {k: Context(plugin=p, settings=settings) for k, p in by_key.items()}
    with runtime.shell() as conn:
        migrations.run(conn, shell_schema.SERIES, "shell", settings.backups_dir)
        plugin_mod.seed_defaults(conn, by_key)
    for key in sorted(runtime.enabled()):
        runtime.migrate_plugin(key)
    runtime.supervisor = Supervisor(lambda: runtime.contexts, runtime.is_on)
    return runtime


def _guard(key: str):
    def check(request: Request) -> None:
        if not request.app.state.curo.is_on(key):
            raise HTTPException(status_code=404)
    return check


def create_app(settings: Settings, installed: Sequence[Plugin] | None = None, start_workers: bool = True) -> FastAPI:
    installed = plugin_mod.discover() if installed is None else installed
    runtime = prepare(settings, installed)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if start_workers and runtime.supervisor:
            runtime.supervisor.start_enabled()
        try:
            yield
        finally:
            if runtime.supervisor:
                runtime.supervisor.stop_all()

    app = FastAPI(title="Curo", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=f"{API}/openapi.json")
    app.state.curo = runtime
    app.include_router(_shell_router())
    for key, ctx in runtime.contexts.items():
        for build in ctx.plugin.routers:
            app.include_router(build(ctx), dependencies=[Depends(_guard(key))])
    return app


class PluginOut(BaseModel):
    key: str
    name: str
    description: str
    colour: str
    icon: str
    needs: list[str]
    on: bool

class SwitchIn(BaseModel):
    on: bool



def _shell_router():
    from fastapi import APIRouter

    router = APIRouter(prefix=f"{API}/shell", tags=["shell"])

    def rt(request: Request) -> Runtime:
        return request.app.state.curo

    @router.get("/health")
    def health(request: Request) -> dict:
        runtime = rt(request)
        with runtime.shell() as conn:
            conn.execute("SELECT 1")
        return {"ok": True, "plugins_on": sorted(runtime.enabled())}

    @router.get("/plugins", response_model=list[PluginOut])
    def list_plugins(request: Request) -> list[PluginOut]:
        runtime = rt(request)
        on = runtime.enabled()
        return [PluginOut(key=p.key, name=p.name, description=p.description, colour=p.colour, icon=p.icon, needs=list(p.needs),
                          on=p.key in on) for p in runtime.plugins.values()]

    @router.put("/plugins/{key}", response_model=PluginOut)
    def switch(key: str, body: SwitchIn, request: Request) -> PluginOut:
        runtime = rt(request)
        try:
            runtime.switch(key, body.on)
        except PluginError as exc:
            raise HTTPException(status_code=409 if key in runtime.plugins else 404, detail=str(exc)) from exc
        p = runtime.plugins[key]
        return PluginOut(key=p.key, name=p.name, description=p.description, colour=p.colour, icon=p.icon, needs=list(p.needs),
                         on=runtime.is_on(key))

    return router


__all__ = ["create_app", "prepare", "Runtime", "API"]
