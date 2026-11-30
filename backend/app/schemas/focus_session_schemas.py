from pydantic import BaseModel, Field
from datetime import datetime
from uuid import UUID


# ============ FOCUS SESSION SCHEMAS ============

class FocusSessionStart(BaseModel):
    duration_minutes: int = Field(default=25, ge=1, le=180)
    session_type: str = "focus"


class FocusSessionResponse(BaseModel):
   
    id: UUID
    user_id: UUID
    duration_minutes: int
    session_type: str
    start_time: datetime | None
    end_time: datetime | None
    actual_duration: int | None
    completed: bool
    created_at: datetime
    updated_at: datetime | None 

    model_config = {"from_attributes": True}


# ============ DISTRACTION SCHEMAS ============

class DistractionCreate(BaseModel):
   name: str = Field(min_length = 1, max_length = 100)
   duration_seconds: int | None = Field(default = None, ge = 0)


class DistractionResponse(BaseModel):

    id: UUID
    focus_session_id: UUID
    name: str
    duration_seconds: int | None
    created_at: datetime
    updated_at: datetime | None 

    model_config = {"from_attributes": True}