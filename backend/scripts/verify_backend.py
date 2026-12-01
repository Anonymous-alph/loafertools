"""Check the actual Windows/uv backend without printing secrets.

Default: read-only database checks. --migrate applies existing revisions only after
checking the expected branch/database and duplicate active timers. --login starts
a temporary local server, tests a generated account, then removes that account.
"""

import argparse
import asyncio
import importlib
import json
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import traceback
from uuid import uuid4

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from dotenv import dotenv_values
from sqlalchemy import delete, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.db.connection import create_database_engine
from app.db.neondb import engine
from app.models.user_model import User

IDENTITY = text("""
SELECT current_database() AS database,
       current_setting('neon.branch_id', true) AS branch_id,
       to_regclass('public.focus_sessions')::text AS focus_sessions
""")
DUPLICATES = text("""
SELECT user_id, COUNT(*) AS active_sessions
FROM public.focus_sessions
WHERE completed IS FALSE
GROUP BY user_id HAVING COUNT(*) > 1
""")
INDEX = text("""
SELECT i.indisunique AS is_unique, i.indisvalid AS is_valid,
       pg_get_expr(i.indpred, i.indrelid) AS predicate,
       pg_get_indexdef(i.indexrelid) AS definition
FROM pg_index i
WHERE i.indexrelid = to_regclass('public.uq_focus_sessions_one_active_per_user')
""")


def report(label, value):
    print(f'{label}: {json.dumps(value, default=str)}', flush=True)


def alembic(*args):
    result = subprocess.run(
        ['uv', 'run', '--locked', 'alembic', *args], cwd=BACKEND_DIR,
        capture_output=True, text=True, timeout=120,
    )
    # Do not echo raw subprocess tracebacks: driver errors may include parameters.
    revision_lines = [line for line in result.stdout.splitlines()
                      if re.fullmatch(r'[a-f0-9]+(?: \(head\))?', line.strip())]
    report('uv run alembic ' + ' '.join(args), {
        'exit_code': result.returncode, 'revisions': revision_lines,
    })
    if result.returncode:
        categories = re.findall(r'\b\w+(?:Error|Exception)\b', result.stderr)
        report('Alembic failure types', sorted(set(categories)))
        raise RuntimeError('Alembic command failed; raw output suppressed')


async def identity(db_engine):
    async with db_engine.connect() as conn:
        return dict((await conn.execute(IDENTITY)).mappings().one())


async def login_check():
    import httpx

    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    username = 'loafertools_check_' + uuid4().hex
    password = secrets.token_urlsafe(32)
    user_id = None
    with tempfile.TemporaryFile(mode='w+b') as server_log:
        server = subprocess.Popen(
            [sys.executable, '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1',
             '--port', str(port), '--no-access-log'],
            cwd=BACKEND_DIR, stdout=server_log, stderr=server_log,
        )
        try:
            async with httpx.AsyncClient(base_url=f'http://127.0.0.1:{port}', timeout=45) as client:
                for _ in range(100):
                    if server.poll() is not None:
                        raise RuntimeError('Temporary server exited during startup')
                    try:
                        if (await client.get('/openapi.json')).status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    await asyncio.sleep(0.2)
                else:
                    raise TimeoutError('Temporary server startup timed out')
                registered = await client.post('/auth/register', json={
                    'username': username, 'email': username + '@example.com', 'password': password,
                })
                report('HTTP register test account', registered.status_code)
                assert registered.status_code == 200, 'Registration failed'
                user_id = registered.json()['id']
                logged_in = await client.post('/auth/login', json={'username': username, 'password': password})
                report('HTTP login', logged_in.status_code)
                assert logged_in.status_code == 200, 'Login failed'
                token = logged_in.json()['access_token']
                assert token, 'Missing access token'
                headers = {'Authorization': 'Bearer ' + token}
                me = await client.get('/auth/me', headers=headers)
                report('HTTP authenticated /auth/me', me.status_code)
                assert me.status_code == 200 and me.json()['id'] == user_id
                invalid = await client.post('/auth/login', json={'username': username, 'password': 'incorrect'})
                report('HTTP invalid password', invalid.status_code)
                assert invalid.status_code == 401
                # Concurrent starts exercise the partial unique index and its API error handling.
                starts = await asyncio.gather(*[
                    client.post('/focussession/focus-sessions/start', headers=headers,
                                json={'duration_minutes': 25, 'session_type': 'focus'})
                    for _ in range(2)
                ])
                codes = sorted(r.status_code for r in starts)
                report('HTTP concurrent timer starts', codes)
                assert codes in ([201, 400], [201, 409]), 'Expected one active timer'
                cancelled = await client.delete('/focussession/focus-sessions/cancel', headers=headers)
                report('HTTP cancel test timer', cancelled.status_code)
                assert cancelled.status_code == 204
                # Direct transaction test verifies the index rejects a second active timer,
                # while still allowing multiple completed sessions. All inserts roll back.
                async with engine.connect() as conn:
                    transaction = await conn.begin()
                    try:
                        insert = text("""
                            INSERT INTO public.focus_sessions
                            (id, user_id, duration_minutes, session_type, completed)
                            VALUES (:id, :user_id, 25, 'focus', :completed)
                        """)
                        for complete in (True, True, False):
                            await conn.execute(insert, {'id': uuid4(), 'user_id': user_id, 'completed': complete})
                        savepoint = await conn.begin_nested()
                        try:
                            await conn.execute(insert, {'id': uuid4(), 'user_id': user_id, 'completed': False})
                        except IntegrityError as exc:
                            assert 'uq_focus_sessions_one_active_per_user' in str(exc.orig)
                            await savepoint.rollback()
                            report('Index enforcement', 'second active timer rejected; completed timers allowed')
                        else:
                            raise AssertionError('Duplicate active timer was accepted')
                    finally:
                        await transaction.rollback()
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
            # Delete only the generated account, even if an HTTP request timed out.
            from app.models.focus_model import FocusSession
            async with engine.begin() as conn:
                generated_id = (await conn.execute(
                    text('SELECT id FROM public.users WHERE username = :username'),
                    {'username': username},
                )).scalar_one_or_none()
                if generated_id is not None:
                    await conn.execute(delete(FocusSession).where(FocusSession.user_id == generated_id))
                    await conn.execute(delete(User).where(User.id == generated_id))
            report('Temporary test account cleanup', 'complete')


async def main(args):
    report('Python', sys.executable)
    for module in ('dotenv', 'google.protobuf'):
        importlib.import_module(module)
        report('Import ' + module, 'OK')
    url = make_url(settings.DATABASE_URL)
    report('Connection target', {'hostname': url.host, 'database': url.database})
    report('Settings match backend/.env', settings.DATABASE_URL == dotenv_values(BACKEND_DIR / '.env')['DATABASE_URL'])
    migration_engine = create_database_engine(migrations=True)
    try:
        api_identity = await identity(engine)
        migration_identity = await identity(migration_engine)
        report('API identity', api_identity)
        report('Alembic engine identity', migration_identity)
        if api_identity != migration_identity:
            raise RuntimeError('API and Alembic differ')
        if api_identity['database'] != args.database or api_identity['branch_id'] != args.branch:
            raise RuntimeError('Unexpected database or branch; refusing to continue')
        if not api_identity['focus_sessions']:
            raise RuntimeError('Missing focus_sessions')
        async with engine.connect() as conn:
            duplicates = (await conn.execute(DUPLICATES)).mappings().all()
            report('Users with duplicate active sessions', len(duplicates))
        alembic('current')
        if args.migrate:
            if duplicates:
                raise RuntimeError('Duplicate active timers must be resolved before migration')
            alembic('upgrade', 'head')
            alembic('current')
        async with engine.connect() as conn:
            index = (await conn.execute(INDEX)).mappings().one_or_none()
            report('One-active-session index', dict(index) if index else None)
            if args.migrate or args.login:
                assert index and index['is_unique'] and index['is_valid'], 'Missing or invalid index'
                assert index['predicate'] == '(completed IS FALSE)', 'Unexpected index predicate'
            raw = (await conn.get_raw_connection()).driver_connection
        # Simulate a stale pooled socket, then require successful recovery on checkout.
        raw.terminate()
        report('Stale pooled connection recovery', await identity(engine))
        if args.login:
            await login_check()
    finally:
        await migration_engine.dispose()
        await engine.dispose()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--branch', required=True, help='Expected Neon branch ID')
    parser.add_argument('--database', default='neondb')
    parser.add_argument('--migrate', action='store_true')
    parser.add_argument('--login', action='store_true')
    args = parser.parse_args()
    try:
        asyncio.run(main(args))
    except Exception as exc:
        seen = set()
        while exc is not None and id(exc) not in seen:
            seen.add(id(exc))
            report('Verification failure', {
                'type': type(exc).__name__, 'winerror': getattr(exc, 'winerror', None),
                'errno': getattr(exc, 'errno', None), 'sqlstate': getattr(exc, 'sqlstate', None),
            })
            # Frame locations and error codes help diagnose failures without logging secrets.
            report('Failure frames', [f'{Path(f.filename).name}:{f.lineno} {f.name}'
                                      for f in traceback.extract_tb(exc.__traceback__)])
            exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)
        sys.exit(1)
