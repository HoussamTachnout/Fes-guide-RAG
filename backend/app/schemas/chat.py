from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.place import Category


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    conversation_id: Optional[int] = None
    quartier: Optional[str] = None
    category: Optional[Category] = None


class SourceOut(BaseModel):
    place_id: int
    place_name: str
    quartier: str
    category: str


class AskResponse(BaseModel):
    conversation_id: int
    answer: str
    sources: List[SourceOut] = []


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime


class MessageOut(BaseModel):
    id: int
    sender: str  # "USER" | "BOT"
    content: str
    sources: List[SourceOut] = []
    created_at: datetime


class HistoryResponse(BaseModel):
    conversation_id: int
    title: str
    messages: List[MessageOut]
