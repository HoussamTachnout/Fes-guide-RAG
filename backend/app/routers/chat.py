import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models import Conversation, Message, User
from app.schemas.chat import (
    AskRequest,
    AskResponse,
    ConversationOut,
    HistoryResponse,
    MessageOut,
    SourceOut,
)
from app.services.gemini_client import GeminiError, get_gemini_client
from app.services.rag_service import (
    AIServiceError,
    ConversationNotFoundError,
    RAGService,
    get_collection,
)

router = APIRouter(prefix="/api/chat", tags=["Chat RAG"])


def get_rag_service() -> RAGService:
    """Dépendance injectable (surchargeable dans les tests avec un faux service)."""
    try:
        gemini = get_gemini_client()
    except GeminiError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc))
    return RAGService(gemini=gemini, collection=get_collection())


def _to_message_out(msg: Message) -> MessageOut:
    sources: List[SourceOut] = []
    if msg.sources_json:
        try:
            sources = [SourceOut(**s) for s in json.loads(msg.sources_json)]
        except (ValueError, TypeError):
            sources = []
    return MessageOut(
        id=msg.id,
        sender=msg.sender.value,
        content=msg.content,
        sources=sources,
        created_at=msg.created_at,
    )


def _get_owned_conversation(db: Session, conversation_id: int, user: User) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation introuvable.")
    return conversation


@router.post("/ask", response_model=AskResponse)
def ask(
    payload: AskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    rag: RAGService = Depends(get_rag_service),
):
    try:
        return rag.ask(
            db=db,
            user=current_user,
            question=payload.question.strip(),
            conversation_id=payload.conversation_id,
            quartier=payload.quartier,
            category=payload.category,
        )
    except ConversationNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation introuvable.")
    except AIServiceError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Le service d'IA est momentanément indisponible. Réessayez dans quelques instants.",
        )


@router.get("/conversations", response_model=List[ConversationOut])
def list_conversations(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.created_at.desc(), Conversation.id.desc())
        .all()
    )


@router.get("/history/{conversation_id}", response_model=HistoryResponse)
def get_history(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversation = _get_owned_conversation(db, conversation_id, current_user)
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.created_at, Message.id)
        .all()
    )
    return HistoryResponse(
        conversation_id=conversation.id,
        title=conversation.title,
        messages=[_to_message_out(m) for m in messages],
    )
