from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from config import LabConfig, load_config
from memory_store import ThreadIndex, estimate_tokens, offline_answer, recent_facts


@dataclass
class SessionState:
    messages: list[dict[str, str]] = field(default_factory=list)
    token_usage: int = 0
    prompt_tokens_processed: int = 0


class BaselineAgent:
    """Offline agent that sees only the history of the current session."""

    def __init__(self, config: LabConfig | None = None, force_offline: bool = False) -> None:
        self.config = config or load_config()
        self.force_offline = force_offline
        self.sessions: dict[str, SessionState] = {}
        self._threads = ThreadIndex()
        self.langchain_agent = None

    def reply(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        return self._reply_offline(self._threads.key(user_id, thread_id), message)

    def token_usage(self, thread_id: str) -> int:
        return sum(self.sessions[key].token_usage for key in self._threads.keys_for(thread_id))

    def prompt_token_usage(self, thread_id: str) -> int:
        return sum(self.sessions[key].prompt_tokens_processed for key in self._threads.keys_for(thread_id))

    def compaction_count(self, thread_id: str) -> int:
        return 0

    def memory_file_size(self, user_id: str) -> int:
        return 0

    def _reply_offline(self, thread_id: str, message: str) -> dict[str, Any]:
        session = self.sessions.setdefault(thread_id, SessionState())
        session.messages.append({"role": "user", "content": message})
        prompt_tokens = sum(estimate_tokens(item["content"]) for item in session.messages)
        answer = offline_answer(message, recent_facts(session.messages))
        session.messages.append({"role": "assistant", "content": answer})
        session.token_usage += estimate_tokens(message) + estimate_tokens(answer)
        session.prompt_tokens_processed += prompt_tokens
        return {"response": answer, "prompt_tokens": prompt_tokens}

    def _maybe_build_langchain_agent(self):
        return None
