from typing import Any

from langchain_core.messages import BaseMessage, SystemMessage
from langchain_groq import ChatGroq
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from config import settings

SYSTEM_PROMPT = "You are a helpful, concise chatbot assistant."

_pool: ConnectionPool | None = None
_checkpointer: PostgresSaver | None = None
_graph: Any = None


def init_graph() -> None:
    global _pool, _checkpointer, _graph
    if _graph is not None:
        return

    _pool = ConnectionPool(
        conninfo=settings.database_url,
        kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
        min_size=2,
        max_size=50,
        timeout=30.0,
        open=True,
    )
    _checkpointer = PostgresSaver(_pool)
    _checkpointer.setup()

    llm = ChatGroq(model=settings.groq_model, api_key=settings.groq_api_key)

    def call_model(state: MessagesState) -> dict:
        response = llm.invoke([SystemMessage(content=SYSTEM_PROMPT)] + state["messages"])
        return {"messages": [response]}

    builder = StateGraph(MessagesState)
    builder.add_node("chat", call_model)
    builder.add_edge(START, "chat")
    builder.add_edge("chat", END)
    _graph = builder.compile(checkpointer=_checkpointer)


def close_graph() -> None:
    global _pool, _checkpointer, _graph
    if _pool is not None:
        _pool.close()
    _pool = None
    _checkpointer = None
    _graph = None


def get_graph() -> Any:
    if _graph is None:
        init_graph()
    return _graph


def get_checkpointer() -> PostgresSaver:
    if _checkpointer is None:
        init_graph()
    return _checkpointer


def has_history(thread_id: str) -> bool:
    return (
        get_checkpointer().get_tuple({"configurable": {"thread_id": thread_id}})
        is not None
    )


def _message_content(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part.get("text", "") for part in content if isinstance(part, dict)
        )
    return str(content)


def get_history(thread_id: str) -> list[dict[str, str]]:
    checkpoint_tuple = get_checkpointer().get_tuple(
        {"configurable": {"thread_id": thread_id}}
    )
    if checkpoint_tuple is None:
        return []

    messages = checkpoint_tuple.checkpoint.get("channel_values", {}).get("messages", [])
    history: list[dict[str, str]] = []
    for message in messages:
        if message.type == "human":
            role = "user"
        elif message.type == "ai":
            role = "assistant"
        else:
            continue
        history.append({"role": role, "content": _message_content(message)})
    return history
