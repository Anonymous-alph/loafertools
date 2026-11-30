from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.task_model import Task
from app.models.user_model import User
from app.schemas.task_schemas import TaskCreate, TaskResponse


router = APIRouter(prefix = "/tasks", tags = ["tasks"])

@router.post("", response_model = TaskResponse, status_code = status.HTTP_201_CREATED)
async def create_task(
    data: TaskCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    
    task = Task(user_id = user.id, **data.model_dump())
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return task
