"""İstek gövdeleri (Pydantic). Yanıtlar sözleşmedeki biçimde dict olarak üretilir."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, StrictBool


class EmailIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class VerifyIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    code: str = Field(min_length=1, max_length=16)


class DemoIn(BaseModel):
    account: Literal["admin", "teacher", "parent"]


class ConsentIn(BaseModel):
    """KVKK onayı. Eksik alan None sayılır; role göre zorunlu olanlar uç içinde denetlenir (422)."""
    version: str = Field(min_length=1, max_length=64)
    aydinlatma: StrictBool | None = None
    acik_riza: StrictBool | None = None
    taahhut: StrictBool | None = None


class AcceptIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class LabelIn(BaseModel):
    label: str = Field(min_length=1, max_length=200)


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
