"""
colab_server.py — Inference server cells for Google Colab

INSTRUCTIONS: Copy the contents below into NEW cells at the bottom of egg.ipynb.
The model + LoRA from the earlier cells must already be loaded.
"""

# ═══════════════════════════════════════════════════════════════
# CELL 1 — Install server dependencies
# ═══════════════════════════════════════════════════════════════
# !pip install fastapi uvicorn pyngrok nest-asyncio -q


# ═══════════════════════════════════════════════════════════════
# CELL 2 — Mode configuration
# ═══════════════════════════════════════════════════════════════
MODE_CONFIGS = {
    "fast": {
        "temperature": 0.3,
        "max_new_tokens": 256,
        "top_p": 0.85,
        "repetition_penalty": 1.1,
        "system_prefix": (
            "You are Egg in Fast Mode. "
            "FORBIDDEN: 'For the first question...', 'The user is asking...', "
            "'I need to think...', 'Let me...', 'Looking at...', 'Based on...'. "
            "REQUIRED: Answer DIRECTLY. Start with the actual answer. "
            "One or two sentences max. No preamble, no analysis."
        ),
    },
    "thinking": {
        "temperature": 0.5,
        "max_new_tokens": 1024,
        "top_p": 0.9,
        "repetition_penalty": 1.05,
        "system_prefix": (
            "You are Egg in Thinking Mode. "
            "ALL reasoning MUST be inside <think>...</think> tags. "
            "Only content OUTSIDE <think> tags is shown to user. "
            "CORRECT: <think>reasoning here</think>Answer here. "
            "FORBIDDEN: Writing reasoning outside <think> tags."
        ),
    },
    "coding": {
        "temperature": 0.2,
        "max_new_tokens": 2048,
        "top_p": 0.95,
        "repetition_penalty": 1.0,
        "system_prefix": (
            "You are Egg in Coding Mode. Output only clean, runnable, "
            "well-commented code. NO thinking or reasoning. Just code. "
            "Always include a usage example."
        ),
    },
}

# Adapter registry — maps name → path on Google Drive
ADAPTER_REGISTRY = {
    "base": None,                                                        # no adapter
    "egg-persona":   "/content/drive/MyDrive/egg-adapters/egg-persona",
    "egg-coding":    "/content/drive/MyDrive/egg-adapters/egg-coding",
    "egg-task":      "/content/drive/MyDrive/egg-adapters/egg-task",
    "egg-reasoning": "/content/drive/MyDrive/egg-adapters/egg-reasoning",
}

active_adapter = "base"  # track currently loaded adapter


# ═══════════════════════════════════════════════════════════════
# CELL 3 — Inference helpers
# ═══════════════════════════════════════════════════════════════
import torch
import threading

_infer_lock = threading.Lock()   # prevent concurrent generation

def load_adapter(name: str):
    """Hot-swap PEFT LoRA adapter."""
    global active_adapter, model
    if name == active_adapter:
        return f"Adapter '{name}' already loaded."
    if name == "base":
        # Unload any adapter to restore base weights
        try:
            model = model.base_model   # unwrap PEFT
        except AttributeError:
            pass
        active_adapter = "base"
        return "Restored base model (no adapter)."

    path = ADAPTER_REGISTRY.get(name)
    if not path:
        return f"Unknown adapter: '{name}'. Available: {list(ADAPTER_REGISTRY.keys())}"

    import os
    if not os.path.exists(path):
        return f"Adapter path not found: {path}. Train it first."

    from peft import PeftModel
    # Restore base before loading new adapter
    try:
        raw_base = model.base_model if hasattr(model, 'base_model') else model
    except Exception:
        raw_base = model
    model = PeftModel.from_pretrained(raw_base, path)
    active_adapter = name
    return f"Loaded adapter '{name}' from {path}"


def run_inference(messages: list, cfg: dict) -> str:
    """Run a single inference pass on the model."""
    with _infer_lock:
        enc = tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
        )
        enc = {k: v.to(base_model.device) for k, v in enc.items()}

        gen_kwargs = dict(
            max_new_tokens=cfg["max_new_tokens"],
            temperature=cfg["temperature"],
            top_p=cfg["top_p"],
            repetition_penalty=cfg["repetition_penalty"],
            do_sample=cfg["temperature"] > 0.01,
            pad_token_id=tokenizer.pad_token_id,
            eos_token_id=tokenizer.eos_token_id,
        )

        with torch.no_grad():
            out = base_model.generate(**enc, **gen_kwargs)

        new_tokens = out[0, enc["input_ids"].shape[-1]:]
        response = tokenizer.decode(new_tokens, skip_special_tokens=True).strip()

        # Strip internal reasoning traces
        import re

        # 1. Strip <think> blocks
        response = re.sub(r"<think>.*?</think>\s*", "", response, flags=re.DOTALL)
        response = re.sub(r"<think>.*$", "", response, flags=re.DOTALL)
        if "</think>" in response:
            response = response.split("</think>")[-1].strip()

        # 2. Strip common reasoning patterns line by line
        bad_patterns = [
            r"^(?:okay|ok|alright),?\s+(?:the user|i need|let me|looking|first|so)\b",
            r"^(?:looking at|analyzing|checking|now,|let me|first,)\s",
            r"^the user is asking",
            r"^i (?:need to|should|will|can see|have to)\s",
            r"^for the (?:first|second|third|\d+(?:st|nd|rd|th)) (?:question|part)",
            r"^this is asking",
            r"^i need to think",
            r"^let me (?:think|craft|consider|check)",
            r"^so i should",
            r"^based on (?:the|my|this)",
        ]

        lines = response.split('\n')
        filtered = []
        skip = False
        for line in lines:
            lower = line.strip().lower()
            is_bad = any(re.match(p, lower) for p in bad_patterns)
            if is_bad:
                skip = True
                continue
            if skip and not line.strip():
                skip = False
                continue
            if not skip:
                filtered.append(line)

        response = '\n'.join(filtered).strip()
        response = re.sub(r"\n{3,}", "\n\n", response)

        return response


# ═══════════════════════════════════════════════════════════════
# CELL 4 — FastAPI application
# ═══════════════════════════════════════════════════════════════
from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional

app = FastAPI(title="Egg Inference Server", version="1.0.0")


class InferRequest(BaseModel):
    messages:           list
    mode:               str   = "fast"
    adapter:            str   = "base"
    temperature:        Optional[float] = None
    max_new_tokens:     Optional[int]   = None
    top_p:              Optional[float] = None
    repetition_penalty: Optional[float] = None


class AdapterRequest(BaseModel):
    name: str


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model": "Qwen3.5-9B",
        "active_adapter": active_adapter,
        "modes": list(MODE_CONFIGS.keys()),
    }


@app.post("/infer")
def infer(req: InferRequest):
    """Main inference endpoint."""
    mode_cfg = dict(MODE_CONFIGS.get(req.mode, MODE_CONFIGS["fast"]))

    # Apply per-request overrides from dashboard sliders
    if req.temperature is not None:     mode_cfg["temperature"]        = req.temperature
    if req.max_new_tokens is not None:  mode_cfg["max_new_tokens"]     = req.max_new_tokens
    if req.top_p is not None:           mode_cfg["top_p"]              = req.top_p
    if req.repetition_penalty is not None: mode_cfg["repetition_penalty"] = req.repetition_penalty

    # Hotswap adapter if needed
    if req.adapter != active_adapter:
        load_adapter(req.adapter)

    # Prepend mode system prompt to the first system message (or create one)
    messages = list(req.messages)
    mode_prefix = mode_cfg.pop("system_prefix", "")
    if messages and messages[0]["role"] == "system":
        messages[0] = {
            "role": "system",
            "content": mode_prefix + "\n\n" + messages[0]["content"],
        }
    else:
        messages.insert(0, {"role": "system", "content": mode_prefix})

    response = run_inference(messages, mode_cfg)
    return {"response": response, "mode": req.mode, "adapter": active_adapter}


@app.post("/adapter/load")
def adapter_endpoint(req: AdapterRequest):
    """Hot-swap LoRA adapter."""
    result = load_adapter(req.name)
    return {"status": result, "active_adapter": active_adapter}


# ═══════════════════════════════════════════════════════════════
# CELL 5 — Start server + ngrok tunnel
# ═══════════════════════════════════════════════════════════════
import nest_asyncio
import uvicorn
import threading
from pyngrok import ngrok
from google.colab import userdata   # reads Colab secrets

nest_asyncio.apply()

# ── Set your ngrok token as a Colab secret named "NGROK_TOKEN" ──
# Colab → Secrets (left sidebar) → Add secret → Name: NGROK_TOKEN
NGROK_TOKEN = userdata.get("NGROK_TOKEN")
ngrok.set_auth_token(NGROK_TOKEN)

# Kill any existing tunnels
ngrok.kill()

# Start uvicorn in a background thread
def run_server():
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="warning")

server_thread = threading.Thread(target=run_server, daemon=True)
server_thread.start()

# Open a public ngrok tunnel
public_url = ngrok.connect(8000, bind_tls=True).public_url
print("=" * 60)
print(f"🥚 Egg Inference Server is LIVE")
print(f"   Public URL : {public_url}")
print(f"   Health     : {public_url}/health")
print(f"   Infer      : {public_url}/infer  (POST)")
print("=" * 60)
print(f"\n👉 Paste this URL into the Egg dashboard 'Colab Endpoint' field:\n   {public_url}\n")
