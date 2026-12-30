import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from activity import ConversationCreate, ConversationResponse, HistoryMessage, log_activity
from auth import get_current_user
from database import get_db
from graph import get_history
from models import Conversation, User

router = APIRouter(prefix="/conversations", tags=["conversations"])


def get_owned_conversation(db: Session, conversation_id: str, user_id: int) -> Conversation:
    try:
        canonical_id = str(uuid.UUID(conversation_id))
    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found"
        )

    conversation = db.get(Conversation, canonical_id)
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found"
        )
    if conversation.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not your conversation"
        )
    return conversation


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Conversation:
    conversation = Conversation(
        id=str(uuid.uuid4()),
        title=payload.title if payload and payload.title else "New conversation",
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
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get("", response_model=list[ConversationResponse])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Conversation]:
    return list(
        db.scalars(
            select(Conversation)
            .where(Conversation.user_id == current_user.id)
            .order_by(Conversation.created_at.desc())
        ).all()
    )


@router.get("/{conversation_id}/history", response_model=list[HistoryMessage])
def conversation_history(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, str]]:
    conversation = get_owned_conversation(db, conversation_id, current_user.id)
    return get_history(conversation.id)
