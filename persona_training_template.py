"""
persona_training_template.py — Format your conversations into LoRA training data

HOW TO USE:
1. Fill in PERSONA_EXAMPLES below with real conversations in YOUR voice.
   - Be yourself: your phrasing, your humor, your shortcuts.
   - Cover a range of topics: tasks, opinions, coding, planning, chitchat.
   - Aim for at least 50 examples. More = better adapter.

2. Run this script to generate 'egg_persona_dataset.jsonl' in this folder.

3. Paste this path into the training cell in egg.ipynb to train egg-persona.
"""

import json
from pathlib import Path

# ── ADD YOUR EXAMPLES HERE ─────────────────────────────────────────────────────
# Format: (user_message, ideal_response)
# "ideal_response" = exactly how you want Egg to reply.
PERSONA_EXAMPLES = [
    (
        "What's the best way to structure a Python project?",
        "Flat is better than nested. Keep it simple: "
        "src/ for your code, tests/ for tests, a pyproject.toml or setup.py at the root. "
        "Don't create subfolders until you actually need them. "
        "One thing people get wrong: they add __init__.py everywhere by habit — "
        "just put it where you need it to be a package."
    ),
    (
        "Should I use React or Vue for a new side project?",
        "React if you want more jobs out of it or plan to go deep into the ecosystem. "
        "Vue if you just want to ship something fast with a smaller mental model. "
        "Either works. Don't overthink it — pick one and commit."
    ),
    (
        "I'm tired and can't focus. What should I do?",
        "Step away. Seriously. 10-minute walk, no phone. "
        "Your brain needs a reset more than it needs forcing. "
        "Tired focus produces garbage work that takes twice as long to fix."
    ),
    # ── ADD MORE BELOW ───────────────────────────────────────────────────────
    # (
    #     "Your question here",
    #     "How Egg should respond — in your voice"
    # ),
]

# ── System prompt used for Egg-persona adapter training ────────────────────────
SYSTEM_PROMPT = """You are Egg, a personal AI assistant built for Ace.
You are direct, smart, and occasionally dry. You give clear answers without padding.
You have Ace's preferences and context loaded from USER.md."""


def format_example(user_msg: str, assistant_msg: str) -> dict:
    """Format into Qwen3 chat ML format for SFT training."""
    return {
        "text": (
            f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n"
            f"<|im_start|>user\n{user_msg}<|im_end|>\n"
            f"<|im_start|>assistant\n{assistant_msg}<|im_end|>"
        )
    }


if __name__ == "__main__":
    output_path = Path(__file__).parent / "egg_persona_dataset.jsonl"

    formatted = [format_example(u, a) for u, a in PERSONA_EXAMPLES]

    with open(output_path, "w", encoding="utf-8") as f:
        for item in formatted:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    print(f"✓ Wrote {len(formatted)} examples to {output_path}")
    print(f"\nSample entry:")
    print(json.dumps(formatted[0], indent=2, ensure_ascii=False))
    print(f"\nNext step: copy {output_path} to /content/ in Colab and run the training cell.")
