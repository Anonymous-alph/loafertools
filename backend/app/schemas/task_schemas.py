from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator

class TaskCreate(BaseModel):
    title: str = Field(min_length = 1, max_length = 255)
    description: str | None = None
    priority: int = Field(default = 1, ge = 1, le = 5)
    
    
class TaskResponse(TaskCreate):
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    is_completed: bool
    
class TaskUpdate(BaseModel):
    title: str | None = Field(default = None, min_length = 1, max_length = 255)
    description: str | None = None 
    priority: int | None = Field(default = None, ge = 1, le = 5)
    
    @field_validator("title", "priority")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("Omit this field to keep its current value")
        return value
        
class TaskCompletionUpdate(BaseModel):
    is_completed: bool