from typing import Sequence

from langchain_core.chat_history import BaseChatMessageHistory
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.database.chat_history_db import get_session_messages

MAX_HISTORY_MESSAGES = 20


class SQLiteReadOnlySessionHistory(BaseChatMessageHistory):
    """
    Per-request snapshot of recent session messages loaded from SQLite.

    Persistence is handled explicitly by `save_chat_turn` in the API layer, so
    `add_messages` / `clear` are intentional in-memory no-ops against the DB.
    This guarantees consistent context across restarts and multiple Gunicorn
    workers with zero unbounded memory growth.
    """

    def __init__(self, session_id: str, limit: int = MAX_HISTORY_MESSAGES):
        self.session_id = session_id
        self._messages: list[BaseMessage] = []
        for msg in get_session_messages(session_id, limit=limit):
            if msg["sender"] == "user":
                self._messages.append(HumanMessage(content=msg["content"]))
            else:
                self._messages.append(AIMessage(content=msg["content"]))

    @property
    def messages(self) -> list[BaseMessage]:
        return list(self._messages)

    def add_messages(self, messages: Sequence[BaseMessage]) -> None:
        self._messages.extend(messages)

    def clear(self) -> None:
        self._messages.clear()


def get_chat_session_history(session_id: str) -> SQLiteReadOnlySessionHistory:
    """Load the recent persistent conversation history for the given session_id."""
    return SQLiteReadOnlySessionHistory(session_id=session_id)
