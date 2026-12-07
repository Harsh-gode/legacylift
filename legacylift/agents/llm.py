"""LLM access through LangChain (Groq by default).

    export GROQ_API_KEY=gsk_...
    export GROQ_MODEL=openai/gpt-oss-120b   # optional

Without a key every agent still runs in deterministic mode, so the pipeline never breaks.
"""

from __future__ import annotations

import os

DEFAULT_MODEL = "openai/gpt-oss-120b"


def llm_config() -> dict:
    return {"provider": "groq", "model": os.getenv("GROQ_MODEL", DEFAULT_MODEL),
            "configured": bool(os.getenv("GROQ_API_KEY"))}


def get_llm(temperature: float = 0.0):
    if not os.getenv("GROQ_API_KEY"):
        return None
    from langchain_groq import ChatGroq

    return ChatGroq(model=os.getenv("GROQ_MODEL", DEFAULT_MODEL), temperature=temperature, max_retries=2,
                    timeout=120)


def content(msg) -> str:
    c = msg.content
    return c if isinstance(c, str) else "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in c)


def extract_code(text: str) -> str:
    """Python code from an LLM reply (fenced block if present)."""
    import re

    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.S)
    return max(blocks, key=len) if blocks else text
