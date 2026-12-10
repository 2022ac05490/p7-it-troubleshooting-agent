"""FastAPI entry point for P7 IT Troubleshooting Dialogue Agent - Group 94."""

import logging

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from dotenv import load_dotenv

from src.orchestrator import process_user_message
from src.schemas import ChatRequest, ChatResponse

load_dotenv()

# Show INFO logs from our own modules (e.g. tool calls) in the server console as runtime evidence.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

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