"""FastAPI entry point for P7 IT Troubleshooting Dialogue Agent - Group 94."""

import asyncio
import json
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from dotenv import load_dotenv

from src.log_stream import install_log_stream_handler, log_hub
from src.memory import create_session, get_session_turns, list_sessions, session_exists
from src.orchestrator import process_user_message
from src.schemas import ChatRequest, ChatResponse

load_dotenv()

# Show INFO logs from our own modules (e.g. tool calls) in the server console as runtime evidence.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
install_log_stream_handler()

app = FastAPI(
    title="P7 IT Troubleshooting Dialogue Agent - Group 94"
)

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def serve_ui() -> FileResponse:
    """Serve the Web Chat UI."""
    return FileResponse("static/index.html")

@app.get("/health")
def health_check() -> dict[str, str]:
    """Verify health of the application."""
    return {
        "status": "ok",
    }

@app.post("/chat")
def chat(request: ChatRequest) -> ChatResponse:
    """Process an incoming troubleshooting chat turn."""
    return process_user_message(request.message, request.session_id)


@app.get("/sessions")
def get_sessions() -> dict[str, list[dict]]:
    """List existing troubleshooting sessions, newest first."""
    return {"sessions": list_sessions()}


@app.post("/sessions", status_code=201)
def new_session() -> dict[str, str]:
    """Create a new empty troubleshooting session."""
    return {"session_id": create_session()}


@app.get("/sessions/{session_id}")
def get_session(session_id: str) -> dict:
    """Load all turns for an existing troubleshooting session."""
    if not session_exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return {"session_id": session_id, "turns": get_session_turns(session_id)}


@app.get("/logs/stream")
async def stream_logs(request: Request) -> StreamingResponse:
    """Stream in-memory application logs over Server-Sent Events."""
    loop = asyncio.get_running_loop()
    queue = log_hub.subscribe(loop)

    async def event_generator():
        last_sent_id = 0
        try:
            history = log_hub.history()
            if history:
                for entry in history:
                    last_sent_id = max(last_sent_id, entry["id"])
                    yield f"id: {entry['id']}\ndata: {json.dumps(entry)}\n\n"
            else:
                # Flush headers/initial bytes immediately so reverse proxies (e.g. Cloudflare) don't stall on an empty stream.
                yield ": connected\n\n"

            while not await request.is_disconnected():
                try:
                    entry = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue

                if entry["id"] <= last_sent_id:
                    continue
                last_sent_id = entry["id"]
                yield f"id: {entry['id']}\ndata: {json.dumps(entry)}\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            log_hub.unsubscribe(loop, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )