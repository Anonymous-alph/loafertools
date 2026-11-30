from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

class TaskCreate(BaseModel):
    title: str = Field(min_length = 1, max_length = 255)
    description: str | None = None
    priority: int = Field(default = 1, ge = 1, le = 5)
    
    
class TaskResponse(TaskCreate):
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    is_completed: bool
    