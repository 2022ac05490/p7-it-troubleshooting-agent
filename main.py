"""FastAPI entry point for P7 IT Troubleshooting Dialogue Agent - Group 94."""

from fastapi import FastAPI


app = FastAPI(
    title="P7 IT Troubleshooting Dialogue Agent - Group 94"
)

@app.get("/health")
def health_check() -> dict[str, str]:
    """Verify health of the application."""
    return {
        "status": "ok",
    }
