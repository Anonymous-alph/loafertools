import unittest
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.api.v1.routers.focus_session import start_session
from app.schemas.focus_session_schemas import FocusSessionStart


class ConcurrentTimerTests(unittest.IsolatedAsyncioTestCase):
    async def call_with_commit_error(self, error):
        db = Mock()
        db.commit = AsyncMock(side_effect=error)
        db.rollback = AsyncMock()
        db.refresh = AsyncMock()
        user = Mock(id=uuid4())
        with patch('app.api.v1.routers.focus_session.get_active_session', new=AsyncMock(return_value=None)):
            try:
                await start_session(FocusSessionStart(), db=db, user=user)
            finally:
                db.rollback.assert_awaited_once()
                db.refresh.assert_not_awaited()

    async def test_concurrent_unique_violation_returns_conflict(self):
        error = IntegrityError(None, None, Exception('duplicate key: uq_focus_sessions_one_active_per_user'))
        with self.assertRaises(HTTPException) as caught:
            await self.call_with_commit_error(error)
        self.assertEqual(caught.exception.status_code, 409)

    async def test_unrelated_integrity_failure_is_not_hidden(self):
        error = IntegrityError(None, None, Exception('unrelated foreign key failure'))
        with self.assertRaises(IntegrityError) as caught:
            await self.call_with_commit_error(error)
        self.assertIs(caught.exception, error)
