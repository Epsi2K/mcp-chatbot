"""
FastAPI web server for the ACME Corp Assistant.
Run: uvicorn app:app --reload
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import mcp_server

app = FastAPI(title="ACME Corp Assistant")
app.mount("/static", StaticFiles(directory="static"), name="static")

_executor = ThreadPoolExecutor(max_workers=4)


class AskRequest(BaseModel):
    question: str


@app.get("/")
async def index():
    return FileResponse("templates/index.html", media_type="text/html")


@app.post("/api/ask")
async def ask_endpoint(body: AskRequest):
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        _executor, mcp_server.ask_with_pathway, body.question
    )
    return result
