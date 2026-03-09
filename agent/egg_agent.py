"""
egg_agent.py — Core agent loop for Egg

Sends requests to the Colab inference server, dispatches tool calls,
and manages context (SOUL + MEMORY).
"""

import os
import re
import json
import requests
import datetime
from pathlib import Path


def strip_thinking_traces(text: str) -> str:
    """
    Aggressively strip all thinking/reasoning traces from model output.
    Handles multiple formats that Qwen3.5 might output.
    """
    if not text:
        return text

    original = text

    # 1. Strip <think>...</think> blocks (with or without closing tag)
    text = re.sub(r"<think>.*?</think>\s*", "", text, flags=re.DOTALL)
    text = re.sub(r"<think>.*$", "", text, flags=re.DOTALL)  # Unclosed think tag

    # 2. Strip everything before </think> if it exists
    if "</think>" in text:
        text = text.split("</think>")[-1].strip()

    # 3. Strip "Thinking Process:" blocks
    text = re.sub(r"^Thinking Process:.*?(?=\n\n|\n[A-Z#*])", "", text, flags=re.DOTALL | re.IGNORECASE)

    # 4. Line-by-line filtering - remove reasoning lines
    reasoning_starters = [
        r"^(?:okay|ok|alright),?\s+(?:the user|i need|let me|looking|first|so)\b",
        r"^(?:looking at|analyzing|checking|now,|let me|first,)\s",
        r"^the user is asking",
        r"^i (?:need to|should|will|can see|have to|'m going to)\s",
        r"^for the (?:first|second|third|\d+(?:st|nd|rd|th)) (?:question|part|point)",
        r"^this is asking",
        r"^i need to think",
        r"^let me (?:think|craft|consider|check|figure)",
        r"^so i should",
        r"^now,? what",
        r"^based on (?:the|my|this)",
        r"^from the search results",
        r"^looking at the (?:search|results|memory|context)",
        r"^\d+\.\s+(?:answer|address|handle|respond)",
    ]

    lines = text.split('\n')
    filtered_lines = []
    skip_until_blank = False

    for line in lines:
        line_lower = line.strip().lower()

        # Skip blank lines when in skip mode
        if skip_until_blank:
            if not line.strip():
                skip_until_blank = False
            continue

        # Check if this line starts reasoning
        is_reasoning = False
        for pattern in reasoning_starters:
            if re.match(pattern, line_lower):
                is_reasoning = True
                skip_until_blank = True  # Skip until next paragraph
                break

        if not is_reasoning:
            filtered_lines.append(line)

    text = '\n'.join(filtered_lines).strip()

    # 5. Strip numbered thinking steps
    text = re.sub(r"^(?:\d+\.\s+\*\*[^*]+\*\*:.*?\n)+", "", text, flags=re.DOTALL)

    # 6. Strip lines that are clearly meta-commentary
    text = re.sub(r"^.*(?:I should|I need to|Let me|I'll|I will).*:?\s*$", "", text, flags=re.MULTILINE)

    # 7. Clean up multiple blank lines
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    # 8. If we stripped everything, try to find the actual answer
    if not text and original:
        paragraphs = [p.strip() for p in original.split("\n\n") if p.strip()]
        bad_starts = ("okay", "the user", "looking at", "i need", "for the", "let me", "so i", "based on", "from the")
        for p in reversed(paragraphs):
            if len(p) > 20 and not p.lower().startswith(bad_starts):
                return p
        return original

    return text

# ── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent
CONFIG_DIR = BASE_DIR / "config"
MEMORY_FILE = BASE_DIR / "memory" / "MEMORY.md"

# ── Config ───────────────────────────────────────────────────────────────────
COLAB_URL = os.environ.get("EGG_COLAB_URL", "")   # set via: export EGG_COLAB_URL=https://xxxx.ngrok-free.app

MODE_PARAMS = {
    "fast": {
        "temperature": 0.3,
        "max_new_tokens": 256,
        "top_p": 0.85,
        "repetition_penalty": 1.1,
        "system_prefix": """You are Egg in Fast Mode.

ABSOLUTELY FORBIDDEN - Never write any of these:
- "For the first/second question..."
- "The user is asking..."
- "I need to think..."
- "Let me..."
- "Looking at..."
- "Based on..."
- "I should..."
- Any meta-commentary about your reasoning process

REQUIRED:
- Answer DIRECTLY. Start with the actual answer.
- One or two sentences max.
- No preamble, no analysis, no thinking out loud.""",
    },
    "thinking": {
        "temperature": 0.5,
        "max_new_tokens": 1024,
        "top_p": 0.9,
        "repetition_penalty": 1.05,
        "system_prefix": """You are Egg in Thinking Mode.

You may reason, but ALL reasoning MUST be wrapped in <think>...</think> tags.
Everything outside <think> tags is shown to the user.

CORRECT FORMAT:
<think>
[Your internal reasoning here - this will be hidden]
</think>

[Your actual answer here - this is what the user sees]

FORBIDDEN: Writing reasoning/analysis outside of <think> tags.""",
    },
    "coding": {
        "temperature": 0.2,
        "max_new_tokens": 2048,
        "top_p": 0.95,
        "repetition_penalty": 1.0,
        "system_prefix": """You are Egg in Coding Mode. CRITICAL RULES:
- Output only clean, runnable, well-commented code.
- NO thinking or reasoning - just code.
- Include a brief usage example.
- Use markdown code blocks with language tags.""",
    },
}

# ── Auto Mode Detection ──────────────────────────────────────────────────────
def parse_mode_override(message: str) -> tuple[str, str | None]:
    """
    Check if message starts with a mode override command.
    Returns (cleaned_message, forced_mode or None).

    Supported overrides:
      /fast, /quick, /f  → fast mode
      /think, /t         → thinking mode
      /code, /c          → coding mode
    """
    overrides = {
        "/fast": "fast", "/quick": "fast", "/f": "fast",
        "/think": "thinking", "/thinking": "thinking", "/t": "thinking",
        "/code": "coding", "/coding": "coding", "/c": "coding",
    }

    msg_lower = message.strip().lower()
    for prefix, mode in overrides.items():
        if msg_lower.startswith(prefix + " ") or msg_lower == prefix:
            # Strip the override prefix from the message
            cleaned = message.strip()[len(prefix):].strip()
            return (cleaned if cleaned else message, mode)

    return (message, None)


def auto_detect_mode(prompt: str) -> str:
    """
    Automatically detect the best mode for a given prompt.
    Uses keyword matching for speed (no LLM call).

    Returns: "fast", "thinking", or "coding"
    """
    prompt_lower = prompt.lower()

    # ── Coding Mode Signals ──
    coding_keywords = [
        "code", "function", "script", "implement", "debug", "fix this",
        "write a program", "create a class", "def ", "class ", "import ",
        "```", "syntax", "compile", "runtime", "error in my code",
        "refactor", "optimize this code", "algorithm", "data structure",
        "api endpoint", "database query", "sql", "regex", "parse",
    ]
    if any(kw in prompt_lower for kw in coding_keywords):
        return "coding"

    # ── Thinking Mode Signals ──
    thinking_keywords = [
        "why", "how does", "explain", "analyze", "compare",
        "pros and cons", "should i", "what are the", "difference between",
        "help me understand", "walk me through", "break down",
        "evaluate", "assess", "consider", "implications",
        "strategy", "approach", "best way to", "tradeoffs",
    ]
    # Also trigger thinking for longer, complex prompts
    if any(kw in prompt_lower for kw in thinking_keywords):
        return "thinking"

    # Long prompts often need more reasoning
    if len(prompt) > 300:
        return "thinking"

    # ── Default: Fast Mode ──
    return "fast"


# ── Tool registry ─────────────────────────────────────────────────────────────
from tools.file_tool import read_file, list_files
from tools.web_tool import web_search

TOOLS = {
    "read_file": read_file,
    "list_files": list_files,
    "web_search": web_search,
}

# ── System prompt builder ─────────────────────────────────────────────────────
def build_system_prompt(mode: str) -> str:
    soul = (CONFIG_DIR / "SOUL.md").read_text()
    identity = (CONFIG_DIR / "IDENTITY.md").read_text()
    user_ctx = (CONFIG_DIR / "USER.md").read_text()
    memory = MEMORY_FILE.read_text() if MEMORY_FILE.exists() else ""
    prefix = MODE_PARAMS[mode]["system_prefix"]

    return f"""{prefix}

--- SOUL ---
{soul}

--- IDENTITY ---
{identity}

--- USER CONTEXT ---
{user_ctx}

--- MEMORY ---
{memory}

--- TOOLS AVAILABLE ---
You have access to the following tools. YOU MUST USE THE `web_search` TOOL for ANY factual information, real-world entities, or recent events. DO NOT guess or rely on your internal training data. If you don't know something precisely, use the tool.

Call tools by including a JSON block in your response like this:
<tool>
{{"name": "read_file", "args": {{"path": "relative/path/to/file.txt"}}}}
</tool>
<tool>
{{"name": "list_files", "args": {{"directory": "."}}}}
</tool>
<tool>
{{"name": "web_search", "args": {{"query": "who is ser dunk the tall"}}}}
</tool>

CRITICAL: If you use a tool, your entire response should JUST be the <tool> block. Do not add any conversational text. After the tool result is returned to you, you can formulate your final answer to the user.
"""


# ── Tool dispatcher ───────────────────────────────────────────────────────────
def dispatch_tools(response_text: str) -> tuple[str, list[dict]]:
    """
    Parse <tool>...</tool> blocks from the LLM response,
    execute each tool, and return updated text + tool results.
    """
    tool_pattern = re.compile(r"<tool>\s*(\{.*?\})\s*</tool>", re.DOTALL)
    tool_results = []

    def execute_match(m):
        try:
            call = json.loads(m.group(1))
            name = call.get("name")
            args = call.get("args", {})
            if name in TOOLS:
                result = TOOLS[name](**args)
            else:
                result = f"[ERROR: unknown tool '{name}']"
        except Exception as e:
            result = f"[ERROR: {e}]"
        tool_results.append({"tool": name, "result": result})
        return f"<tool_result>\n{result}\n</tool_result>"

    updated_text = tool_pattern.sub(execute_match, response_text)
    return updated_text, tool_results


# ── Colab inference call ──────────────────────────────────────────────────────
def call_colab(messages: list, mode: str, adapter: str = "base",
               overrides: dict = None) -> str:
    if not COLAB_URL:
        raise RuntimeError(
            "EGG_COLAB_URL is not set. Run: export EGG_COLAB_URL=https://your-ngrok-url.ngrok-free.app"
        )

    params = {**MODE_PARAMS[mode], **(overrides or {})}
    payload = {
        "messages": messages,
        "mode": mode,
        "adapter": adapter,
        "temperature": params["temperature"],
        "max_new_tokens": params["max_new_tokens"],
        "top_p": params["top_p"],
        "repetition_penalty": params["repetition_penalty"],
    }

    try:
        resp = requests.post(f"{COLAB_URL}/infer", json=payload, timeout=120)
        resp.raise_for_status()
        return resp.json().get("response", "[No response from model]")
    except requests.exceptions.ConnectionError:
        return "[ERROR: Cannot connect to Colab. Is egg.ipynb running?]"
    except requests.exceptions.Timeout:
        return "[ERROR: Colab inference timed out (>120s). Try Fast mode or shorter input.]"
    except Exception as e:
        return f"[ERROR: {e}]"


# ── Memory writer ─────────────────────────────────────────────────────────────
def append_to_memory(user_msg: str, assistant_msg: str):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    entry = f"\n### [{ts}]\n**You**: {user_msg}\n**Egg**: {assistant_msg}\n"
    with open(MEMORY_FILE, "a") as f:
        f.write(entry)


# ── Main chat function ─────────────────────────────────────────────────────────
def chat(
    user_message: str,
    mode: str = "auto",
    adapter: str = "base",
    history: list = None,
    overrides: dict = None,
    save_memory: bool = True,
) -> dict:
    """
    Send a user message to Egg and return a response.

    Args:
        user_message: The user's input
        mode: "auto" (default), "fast", "thinking", or "coding"
              - "auto" will detect the best mode based on the message
              - User can override with /fast, /think, /code prefixes
        adapter: LoRA adapter to use
        history: Conversation history
        overrides: Generation parameter overrides
        save_memory: Whether to append to MEMORY.md

    Returns:
        {"response": str, "tool_results": list, "mode": str, "adapter": str, "mode_auto": bool}
    """
    history = history or []

    # Check for user mode override (e.g., "/code write a function")
    cleaned_message, forced_mode = parse_mode_override(user_message)
    if forced_mode:
        mode = forced_mode
        user_message = cleaned_message
        mode_auto = False
    elif mode == "auto":
        # Auto-detect mode based on message content
        mode = auto_detect_mode(user_message)
        mode_auto = True
    else:
        mode_auto = False

    system_prompt = build_system_prompt(mode)

    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    raw_response = call_colab(messages, mode, adapter, overrides)

    # Strip internal reasoning traces
    raw_response = strip_thinking_traces(raw_response)

    # Check for tool calls in the response
    _, tool_results = dispatch_tools(raw_response)

    # If tools were called, send result back to model for final answer
    if tool_results:
        # Append the assistant's request to use a tool
        messages.append({"role": "assistant", "content": raw_response})
        
        # Format all tool results into a single system/user observation
        observation = "TOOL RESULTS:\n"
        for tr in tool_results:
            observation += f"--- Result from {tr['tool']} ---\n{tr['result']}\n\n"
        observation += "Based on the above tool results, please provide your final answer to the user. Do not call the tool again."
        
        # Give the tool results back to the model
        messages.append({"role": "user", "content": observation})
        
        # Get the final answer
        final_response = call_colab(messages, mode, adapter, overrides)
    else:
        final_response = raw_response

    # Strip internal reasoning traces from final output
    final_response = strip_thinking_traces(final_response)

    if save_memory:
        append_to_memory(user_message, final_response)

    return {
        "response": final_response,
        "tool_results": tool_results,
        "mode": mode,
        "adapter": adapter,
        "mode_auto": mode_auto,  # True if mode was auto-detected
    }


# ── CLI mode for quick testing ────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    mode = sys.argv[1] if len(sys.argv) > 1 else "fast"
    print(f"🥚 Egg CLI — Mode: {mode.upper()} | Type 'exit' to quit\n")
    history = []
    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break
        if user_input.lower() in ("exit", "quit"):
            break
        if not user_input:
            continue
        result = chat(user_input, mode=mode, history=history)
        print(f"\nEgg ({mode}): {result['response']}\n")
        if result["tool_results"]:
            print(f"[Tools used: {[t['tool'] for t in result['tool_results']]}]\n")
        history.append({"role": "user", "content": user_input})
        history.append({"role": "assistant", "content": result["response"]})
