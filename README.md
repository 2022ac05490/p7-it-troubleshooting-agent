# Group 94 - P7: IT Troubleshooting Dialogue Agent

BITS Pilani M.Tech Conversational AI — Assignment 1 (Project P7) - Group 94

An IT Troubleshooting Dialogue Agent built using Python, FastAPI, SQLite and an OpenAI-compatible LLM.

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