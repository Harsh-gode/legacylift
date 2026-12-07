import sys
from pathlib import Path

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from legacylift.cobol.parser import parse  # noqa: E402

SAMPLES = {p.stem: p.read_text() for p in sorted((ROOT / "samples").glob("*.cbl"))}
FIXTURES = ROOT / "tests" / "fixtures"


class ScriptedLLM(BaseChatModel):
    """Stands in for Groq: returns pre-written replies in order and records the prompts."""

    responses: list
    seen: list = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(messages)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(self.responses.pop(0)))])


@pytest.fixture(scope="session")
def programs():
    return {name: parse(src) for name, src in SAMPLES.items()}


@pytest.fixture(scope="session")
def kb(programs):
    from legacylift.rag import KnowledgeBase

    return KnowledgeBase(programs)
