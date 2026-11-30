from collections.abc import AsyncGenerator
from uuid import UUID

from fastapi import Depends, HTTPException
from fastapi.security import  HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.jwt import decode_access_token
from app.db.neondb import AsyncSessionLocal
from app.models import User

auth_scheme = HTTPBearer()

async def get_db() -> AsyncGenerator [AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
        
async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(auth_scheme),
    db: AsyncSession = Depends(get_db),
) -> User: 
    auth_error = HTTPException(
        status_code=401, 
        detail="Invalid access token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    payload = decode_access_token(credentials.credentials)
    subject = payload.get("sub") if payload else None
    
    if not isinstance(subject, str):
        raise auth_error
    
    try:
        user_id = UUID(subject)
    except ValueError:
        raise auth_error from None
    
    user = await db.get(User, user_id)
    if user is None:
        raise auth_error
    
    return user