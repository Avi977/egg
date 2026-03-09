"""
egg_server.py — Local FastAPI bridge server for the Egg dashboard

Runs on localhost:7860. The dashboard talks to this server,
which talks to the Colab inference server.

Usage:
    python egg_server.py
    (Set EGG_COLAB_URL in ../.env or paste it into the dashboard)
"""

import os
import sys
import json
import uvicorn

# ── Load .env from project root ───────────────────────────────────────────────
_env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
if os.path.exists(_env_path):
    with open(_env_path) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _, _v = _line.partition("=")
                _v = _v.strip().strip('"').strip("'")
                os.environ.setdefault(_k.strip(), _v)
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Add agent directory to path
sys.path.insert(0, str(Path(__file__).parent))
from egg_agent import chat, MEMORY_FILE, MODE_PARAMS
from tools.file_tool import ALLOWED_ROOT

# ── App setup ─────────────────────────────────────────────────────────────────
app = FastAPI(title="Egg Agent Server", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:7860", "http://127.0.0.1:7860"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve dashboard static files
DASHBOARD_DIR = Path(__file__).parent.parent / "dashboard"
if DASHBOARD_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(DASHBOARD_DIR)), name="static")

# ── In-memory session state ───────────────────────────────────────────────────
session = {
    "mode": "auto",  # "auto" = detect mode per message; or "fast"/"thinking"/"coding"
    "adapter": "base",
    "history": [],
    "overrides": {},   # user slider values from dashboard
    "colab_url": os.environ.get("EGG_COLAB_URL", ""),
}


# ── Request models ────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str
    mode: str = None        # if None, uses session mode
    adapter: str = None     # if None, uses session adapter
    overrides: dict = None  # slider overrides from dashboard


class ModeRequest(BaseModel):
    mode: str               # "fast" | "thinking" | "coding"


class AdapterRequest(BaseModel):
    adapter: str            # "base" | "egg-persona" | "egg-coding" | "egg-task"


class WeightRequest(BaseModel):
    temperature: float = None
    max_new_tokens: int = None
    top_p: float = None
    repetition_penalty: float = None


class ColabURLRequest(BaseModel):
    url: str


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/")
def serve_dashboard():
    """Serve the dashboard HTML."""
    index = DASHBOARD_DIR / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return {"message": "Egg server is running. Dashboard not found at " + str(DASHBOARD_DIR)}


@app.get("/status")
def status():
    """Return current agent configuration."""
    tavily_configured = bool(os.environ.get("TAVILY_API_KEY")) and os.environ.get("TAVILY_API_KEY") != "your-tavily-api-key-here"
    return {
        "mode": session["mode"],
        "adapter": session["adapter"],
        "colab_connected": bool(session["colab_url"]),
        "colab_url": session["colab_url"][:30] + "..." if session["colab_url"] else "",
        "history_length": len(session["history"]),
        "allowed_root": str(ALLOWED_ROOT),
        "overrides": session["overrides"],
        "tavily_configured": tavily_configured,
        "web_search_enabled": tavily_configured,
    }


@app.post("/chat")
def chat_endpoint(req: ChatRequest):
    """Send a message to Egg and get a response."""
    mode = req.mode or session["mode"]
    adapter = req.adapter or session["adapter"]
    overrides = {**session["overrides"], **(req.overrides or {})}

    result = chat(
        user_message=req.message,
        mode=mode,
        adapter=adapter,
        history=session["history"][-20:],   # rolling 10-turn context
        overrides=overrides if overrides else None,
        save_memory=True,
    )

    # Update history
    session["history"].append({"role": "user", "content": req.message})
    session["history"].append({"role": "assistant", "content": result["response"]})

    return result


@app.post("/mode")
def set_mode(req: ModeRequest):
    """Switch the active inference mode."""
    valid_modes = list(MODE_PARAMS.keys()) + ["auto"]
    if req.mode not in valid_modes:
        raise HTTPException(400, f"Invalid mode. Choose: {valid_modes}")
    session["mode"] = req.mode
    return {"mode": session["mode"], "params": {
        k: v for k, v in MODE_PARAMS[req.mode].items() if k != "system_prefix"
    }}


@app.post("/adapter")
def set_adapter(req: AdapterRequest):
    """Switch the active LoRA adapter (tells Colab to hot-swap)."""
    session["adapter"] = req.adapter
    # Optionally ping Colab to preload the adapter
    if session["colab_url"]:
        try:
            import requests as req_lib
            req_lib.post(
                f"{session['colab_url']}/adapter/load",
                json={"name": req.adapter},
                timeout=30,
            )
        except Exception:
            pass  # Non-fatal; adapter will be loaded on next /infer call
    return {"adapter": session["adapter"]}


@app.post("/weights")
def set_weights(req: WeightRequest):
    """Update generation parameter overrides from dashboard sliders."""
    updates = req.model_dump(exclude_none=True)
    session["overrides"].update(updates)
    return {"overrides": session["overrides"]}


@app.post("/colab-url")
def set_colab_url(req: ColabURLRequest):
    """Set the ngrok Colab URL at runtime (no restart needed)."""
    url = req.url.rstrip("/")
    session["colab_url"] = url
    os.environ["EGG_COLAB_URL"] = url
    # Patch the agent module too
    import egg_agent
    egg_agent.COLAB_URL = url
    return {"colab_url": url, "status": "updated"}


@app.get("/memory")
def get_memory():
    """Return the full MEMORY.md contents."""
    if not MEMORY_FILE.exists():
        return {"memory": ""}
    return {"memory": MEMORY_FILE.read_text(encoding="utf-8")}


@app.delete("/memory")
def clear_memory():
    """Clear the session log from MEMORY.md (keeps the long-term facts header)."""
    header = """# MEMORY.md — Egg's Working Memory

## Long-Term Facts
- User's name is Ace
- Project root: ~/Documents/Master Antigravity/Egg/
- LLM: Qwen3.5-9B running on Google Colab (H100)

## Session Log
<!-- Egg appends to this section after each conversation -->

---
*Memory is local and private. Egg never sends this data externally.*
"""
    MEMORY_FILE.write_text(header, encoding="utf-8")
    session["history"] = []
    return {"status": "memory cleared"}


@app.delete("/history")
def clear_history():
    """Clear in-memory conversation history without affecting MEMORY.md."""
    session["history"] = []
    return {"status": "history cleared", "history_length": 0}


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    tavily_key = os.environ.get("TAVILY_API_KEY", "")
    tavily_ok = tavily_key and tavily_key != "your-tavily-api-key-here"

    print("🥚 Starting Egg server on http://localhost:7860")
    print(f"   File root: {ALLOWED_ROOT}")
    print(f"   Colab URL: {session['colab_url'] or 'NOT SET (use /colab-url endpoint or set EGG_COLAB_URL)'}")
    print(f"   Web Search: {'ENABLED (Tavily)' if tavily_ok else 'DISABLED - set TAVILY_API_KEY in .env'}")
    uvicorn.run("egg_server:app", host="127.0.0.1", port=7860, reload=True)
