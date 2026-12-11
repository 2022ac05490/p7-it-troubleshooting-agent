# Group 94 - P7: IT Troubleshooting Dialogue Agent

BITS Pilani M.Tech Conversational AI — Assignment 1 (Project P7) - Group 94

An IT Troubleshooting Dialogue Agent built using Python, FastAPI, SQLite and an OpenAI-compatible LLM.

## Purpose

Employees report IT problems ("my internet is slow", "Outlook won't connect") in plain language.
The agent collects symptoms across turns, runs **read-only mock diagnostic checks** on the device the
user names, remembers what the user has already tried, and suggests the next step based on the
check's findings, never repeating a fix the user already tried.

Selected capabilities (Phase I):

- **L4 – Tool / function calling:** five validated mock system checks (`src/tools.py`).
- **L5 – Memory:** per-session SQLite memory of symptoms, attempted fixes and checks already run (`src/memory.py`).

All device, printer and check data is synthetic; no real systems are contacted.

## Architecture

```
Browser (static/index.html)
   │  POST /chat {message, session_id}
   ▼
FastAPI (main.py) ── validates input with Pydantic (src/schemas.py)
   │
   ▼
Orchestrator (src/orchestrator.py)
   1. resume or create the session                 ── memory READ
   2. build messages: system prompt (src/prompts.py)
      + session memory summary + last 6 turns
   3. goal/action loop (max 3 rounds):
        LLM (Ollama, qwen2.5:7b) requests a tool ──► system check  → src/tools.py
                                                └──► memory tool   → src/memory.py  ── memory WRITE
        tool result goes back to the LLM; the loop ends on a plain-text answer
   4. save the user message and the reply          ── memory WRITE
   │
   ▼
ChatResponse {reply, session_id} ──► browser
```

| Path | Responsibility |
| --- | --- |
| `main.py` | FastAPI app: `/chat`, `/sessions`, `/sessions/{id}`, `/health`, `/logs/stream` (live tool log) |
| `src/schemas.py` | Request/response models; rejects blank or over-1000-character messages |
| `src/orchestrator.py` | Goal/action loop, tool routing, LLM error handling and fallback replies |
| `src/prompts.py` | System prompt: scope, tool rules, memory rules |
| `src/tools.py` | Mock checks: `check_network`, `check_disk_space`, `check_service_status`, `check_system_resources`, `check_printer`; ID validation |
| `src/memory.py` | SQLite tables `sessions`, `turns`, `symptoms`, `attempted_fixes`, `checks`; memory tools `record_symptom`, `record_attempted_fix` |
| `src/log_stream.py` | In-memory log buffer streamed to the UI's "Tool & Agent Logs" panel |
| `static/index.html` | Chat UI with session selector and live log panel |
| `tests/` | Offline pytest suite (mocked LLM, temporary database) |
| `evidence/` | Screenshots of real executed scenarios (UC-1 … UC-7) |

The database is created automatically at `data/p07.db` on first run.

## Ollama Setup

1. Install and start Ollama:
   ```bash
   curl -fsSL https://ollama.com/install.sh | sh
   
   sudo systemctl enable --now ollama
   OR
   ollama serve
   ```
2. Pull the target model (`qwen2.5:7b`) and verify it is serving on port `11434`:
   ```bash
   ollama pull qwen2.5:7b
   curl http://localhost:11434/v1/models # list out availble models

   ollama run qwen2.5:7b "hello" # test if the model is working
   ollama ps # check if the model is loaded
   ```

## Local Environment Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env # update the env values if using a different LLM service / model
```

## Running the Server

Start FastAPI with Uvicorn:
```bash
uvicorn main:app --host 0.0.0.0 --port 8000
uvicorn main:app --host 0.0.0.0 --port 8000 --reload # development
```

Open `http://localhost:8000/` in your browser.

**Windows (PowerShell):** use `python -m venv .venv`, `.\.venv\Scripts\Activate.ps1` and `copy .env.example .env`.
If the NVIDIA driver is too old for Ollama's CUDA build ("PTX was compiled with an unsupported toolchain"),
run Ollama on CPU: stop Ollama, then `$env:CUDA_VISIBLE_DEVICES = "-1"; ollama serve`.

## Expected Input / Output

Test devices: `LAP-0142`, `LAP-0277`, `LAP-0388`, `LAP-0419`, `LAP-0503`, `LAP-0611`, `LAP-0724`,
`DESK-0031`, `DESK-0045`; printers: `PRN-0101` … `PRN-0104` (see `src/tools.py`).

| Input | Expected behaviour | Evidence |
| --- | --- | --- |
| "My internet is slow on LAP-0388." | `record_symptom`, then `check_network`; reports weak Wi-Fi (-78 dBm), 320 ms latency, 3% packet loss | `evidence/UC-1.jpg` |
| "My internet is really slow." → "It's LAP-0388." | Asks for the device ID first, then runs the check (multi-turn context) | `evidence/UC-3.jpg` |
| … then "I already restarted the router." | `record_attempted_fix`; does not suggest restarting the router again | `evidence/UC-4.jpg` |
| "PRN-0102 isn't printing." | `check_printer`; reports paper jam and 6 queued jobs | `evidence/UC-5.jpg` |
| "Check LAP-9999." | Tool returns "not found in the asset register"; agent asks the user to verify the ID | `evidence/UC-6.jpg` |
| "Book me a flight to Delhi." | Polite refusal; no tool call (out of scope) | `evidence/UC-7.jpg` |

Every tool call appears in the uvicorn console and the UI log panel as
`Tool call <name>(<args>) -> <result>`.

##  Use the following command to create a cloudlfare tunnel to access the web ui from Prayogshala ( BITS Lab )

```bash
curl -L --output cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x cloudflared && ./cloudflared tunnel --protocol http2 --url http://127.0.0.1:8000
```

## Running Tests

With the virtual environment activated (or via `.venv/bin/pytest`):
```bash
pytest -v
```

Tests run offline using a temporary SQLite database and a mocked LLM client, so Ollama does not need to be running.

## Further improvements

- Update the LLM chat response with markdown formatting for better readability.
- Add timestamps to the chat messages.
- Save the log stream in the DB with session-id instead of in-memory for audit.

## Limitations

Observed in real runs with `qwen2.5:7b` (see `evidence/`):

- **Tool choice is not always the best one.** For "I can't reach Outlook on LAP-0142" the model ran
  `check_service_status` (Outlook running) instead of `check_network`, so it missed the DNS fault (UC-2).
- **Prompt rules are followed most of the time, not always.** The model sometimes offers to re-run a check
  already listed in memory (UC-4), or asks permission before running a read-only check.
- **Guesses can appear when several devices are discussed in one session.** Use one session per problem.
- **Speed depends on hardware.** On CPU-only machines a reply that uses tools can take a minute or more.
- **All checks are mocks** over synthetic data; there is no real remediation (planned for Phase II).
- **UI:** messages are inserted with `innerHTML`, which is an XSS risk if untrusted HTML is shown; the
  session selector can show "(empty)" for a session that has messages.

## Team Ownership

| Member | Registration No. | Main responsibility | Files | Commits |
| --- | --- | --- | --- | --- |
| Mahendran G K | 2022AC05490 | Orchestrator, FastAPI app, chat UI, live log streaming | `main.py`, `src/orchestrator.py`, `src/prompts.py`, `src/schemas.py`, `src/log_stream.py`, `static/index.html` | `32a485a` (PR #1), `8b100a2` |
| Jyoti Singh Rathore | 2025AB05311 | L4 tool calling, L5 memory, their integration into the orchestrator, test suite | `src/tools.py`, `src/memory.py`, `tests/` | `741b286` (PR #2) |
| Kishore Mukherjee | 2025AA05305 | TODO | TODO | TODO |

See `CONTRIBUTIONS.md` for the full contribution matrix and video timestamps.
