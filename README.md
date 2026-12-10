# Group 94 - P7: IT Troubleshooting Dialogue Agent

BITS Pilani M.Tech Conversational AI — Assignment 1 (Project P7) - Group 94

An IT Troubleshooting Dialogue Agent built using Python, FastAPI, SQLite and an OpenAI-compatible LLM.

## Local Environment Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Running the Server

Start FastAPI with Uvicorn:
```bash
uvicorn main:app --host 0.0.0.0 --port 8000
uvicorn main:app --host 0.0.0.0 --port 8000 --reload # development
```

Open `http://localhost:8000/` in your browser.