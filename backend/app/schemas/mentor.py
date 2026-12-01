from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class DocumentWrite(Input):
    title: str = Field(min_length=1, max_length=200)
    origin: str = Field(min_length=1, max_length=2048)
    content: str = Field(min_length=1, max_length=100000)
    document_type: Literal['text', 'markdown', 'html'] = 'text'
    is_active: bool = False


class ConversationWrite(Input):
    title: str = Field(default='Learning conversation', min_length=1, max_length=200)


class MessageWrite(Input):
    content: str = Field(min_length=1, max_length=4000)
    # Reply language; voice input/output language is handled by the browser.
    # None uses the learner's preferred language from their profile (English when unset).
    language: Literal['en', 'hi', 'hinglish'] | None = None


class Read(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    updated_at: datetime


class DocumentRead(Read, DocumentWrite):
    version: int
    embedding_model: str


class ConversationRead(Read):
    title: str


class MessageRead(Read):
    role: str
    content: str
    citations: list[dict]
    student_context: dict
