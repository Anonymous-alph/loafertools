from fastapi import APIRouter, Depends, status, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from uuid import UUID 

from app.api.deps import get_current_user, get_db
from app.models.task_model import Task
from app.models.user_model import User
from app.schemas.task_schemas import TaskCreate, TaskResponse, TaskCompletionUpdate, TaskUpdate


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

@router.get("", response_model = list[TaskResponse])
async def list_tasks(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Task)
        .where(Task.user_id == user.id)
        .order_by(Task.created_at.desc())
    )
    return result.scalars().all()


@router.patch("/{task_id}/completion", response_model = TaskResponse)
async def update_task_completion(
    task_id: UUID,
    data: TaskCompletionUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Task).where(Task.id == task_id, Task.user_id  == user.id)
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code = 404, detail = "Task not Found")
    
    task.is_completed = data.is_completed
    await db.commit()
    await db.refresh(task)
    return task 
    
    
@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    result = await db.execute(
        select(Task).where(Task.id == task_id, Task.user_id == user.id)
    )
    task = result.scalar_one_or_none()

    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    await db.delete(task)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{task_id}", response_model = TaskResponse)
async def update_task(
    task_id: UUID,
    data: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    
):
    result = await db.execute(
        select(Task).where(Task.id == task_id, Task.user_id == user.id)
    )
    task = result.scalar_one_or_none()
    
    if task is None:
        raise HTTPException(status_code = 404, detail = "Task not found")
    
    for field, value in data.model_dump(exclude_unset = True).items():
        setattr(task, field, value)
        
    await db.commit()
    await db.refresh(task)
    return task
