from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.chrome_launcher import ensure_chrome_running
from app.cdp.connection import CDPConnection
from app.cdp.adapter import LanguageModelAdapter
from app.routes import chat


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_chrome_running()
    connection = CDPConnection()
    adapter = LanguageModelAdapter(connection)
    adapter.probe()
    chat.set_adapter(adapter)
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(chat.router)

_static = Path(__file__).parent / "static"
app.mount("/", StaticFiles(directory=_static, html=True), name="static")
