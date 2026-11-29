"""Serve the built frontend and API together, with one background collector."""

import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles

import api

SRC = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_app):
    # Mounted apps do not receive lifespan events from the ASGI server.
    async with api.lifespan(api.app):
        collector = await asyncio.create_subprocess_exec(
            sys.executable, str(SRC / "collector_service.py")
        )
        try:
            yield
        finally:
            if collector.returncode is None:
                collector.terminate()
                try:
                    await asyncio.wait_for(collector.wait(), timeout=10)
                except TimeoutError:
                    collector.kill()
                    await collector.wait()


app = Starlette(
    lifespan=lifespan,
    routes=[
        Mount("/api", app=api.app),
        Mount("/", app=StaticFiles(directory=SRC.parent / "frontend/dist", html=True)),
    ],
)
