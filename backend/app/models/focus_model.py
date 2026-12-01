from typing import TYPE_CHECKING
from sqlmodel import SQLModel, Field, Relationship
from uuid import UUID
from datetime import datetime
from sqlalchemy import Index, text

from .base_model import BaseUUIDModel

if TYPE_CHECKING:
    from .user_model import User
    from .distractions_model import Distraction

class FocusSessionBase(SQLModel):
    duration_minutes: int = Field(default=25)
    session_type: str = Field(default="focus")  # "focus" | "break"
    start_time: datetime | None = None
    end_time: datetime | None = None
    actual_duration: int | None = None
    completed: bool = Field(default=False)

class FocusSession(BaseUUIDModel, FocusSessionBase, table=True):
    __tablename__ = "focus_sessions"
    __table_args__ = (
        Index(
            "uq_focus_sessions_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("completed IS FALSE"),
        ),
    )

    user_id: UUID = Field(foreign_key="users.id", nullable=False, index=True)
    user: "User" = Relationship(back_populates="focus_sessions")
    distractions: list["Distraction"] = Relationship(
        back_populates="focus_session", 
        sa_relationship_kwargs={"cascade": "all, delete"}
    )
