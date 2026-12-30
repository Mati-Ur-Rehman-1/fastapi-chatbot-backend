import uuid

from fastapi import APIRouter, Depends
from langchain_core.messages import HumanMessage
from sqlalchemy.orm import Session

from activity import ChatRequest, ChatResponse, log_activity
from auth import get_current_user
from database import get_db
from graph import get_graph, has_history
from models import Conversation, User
from routers.conversations import get_owned_conversation

router = APIRouter(tags=["chat"])

NEW_CONVERSATION_TITLE = "New conversation"


def _title_from_message(message: str) -> str:
    first_line = message.strip().splitlines()[0].strip()
    return first_line[:60] + ("..." if len(first_line) > 60 else "") or NEW_CONVERSATION_TITLE


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatResponse:
    if payload.conversation_id is None:
        conversation = Conversation(
            id=str(uuid.uuid4()),
            title=NEW_CONVERSATION_TITLE,
            user_id=current_user.id,
        )
        db.add(conversation)
        db.flush()
        log_activity(
            current_user.id,
            "conversation_created",
            {"conversation_id": conversation.id},
            db=db,
        )
    else:
        conversation = get_owned_conversation(
            db, payload.conversation_id, current_user.id
        )

    is_first_message = not has_history(conversation.id)
    if is_first_message and conversation.title == NEW_CONVERSATION_TITLE:
        conversation.title = _title_from_message(payload.message)

    result = get_graph().invoke(
        {"messages": [HumanMessage(content=payload.message)]},
        config={"configurable": {"thread_id": conversation.id}},
    )
    reply = result["messages"][-1].content
    if isinstance(reply, list):
        reply = "".join(part.get("text", "") for part in reply if isinstance(part, dict))

    log_activity(
        current_user.id,
        "chat_message_sent",
        {"conversation_id": conversation.id},
        db=db,
    )
    db.commit()
    return ChatResponse(reply=str(reply), conversation_id=conversation.id)
