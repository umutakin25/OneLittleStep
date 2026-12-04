"""İstek gövdeleri (Pydantic). Yanıtlar sözleşmedeki biçimde dict olarak üretilir."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SessionIn(BaseModel):
    role: Literal["teacher", "parent"]
    access_code: str = Field(min_length=1, max_length=64)


class RegisterIn(BaseModel):
    invite_code: str = Field(min_length=1, max_length=64)
    parent_name: str = Field(min_length=1, max_length=80)


class AnswerIn(BaseModel):
    question_id: str = Field(max_length=64)
    value: str = Field(max_length=64)


class OnboardingIn(BaseModel):
    consent: bool
    answers: list[AnswerIn] = Field(max_length=50)


class PlanIn(BaseModel):
    analysis_id: str | None = Field(default=None, max_length=128)
    material_ids: list[str] = Field(min_length=1, max_length=3)
    confirmed: bool
    exclude_method_id: str | None = Field(default=None, max_length=64)


class AttemptIn(BaseModel):
    plan_id: str = Field(min_length=1, max_length=128)
    outcome: Literal["independent", "assisted", "not_done"] | None = None
    note: str | None = Field(default=None, max_length=4000)


class NoteIn(BaseModel):
    student_id: str = Field(min_length=1, max_length=64)
    text: str = Field(max_length=2000)
