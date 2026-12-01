import os
from pathlib import Path
import ssl
import unittest
from unittest.mock import patch

from app.core.config import BACKEND_DIR, Settings
from app.db.connection import connection_options, create_database_engine
from sqlalchemy.pool import NullPool


class ConnectionTests(unittest.TestCase):
    def test_tls_and_query_parsing(self):
        url, args = connection_options(
            'postgresql://user:p%40ss@ep-test.neon.tech/db?sslmode=require&application_name=loafertools'
        )
        self.assertEqual(url.drivername, 'postgresql+asyncpg')
        self.assertEqual(url.password, 'p@ss')
        self.assertEqual(dict(url.query), {'application_name': 'loafertools'})
        self.assertIsInstance(args['ssl'], ssl.SSLContext)
        self.assertTrue(args['ssl'].check_hostname)
        self.assertEqual(args['ssl'].verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(args['timeout'], 30)

    def test_neon_defaults_to_verified_tls(self):
        _, args = connection_options('postgresql+asyncpg://user:pw@ep-test.neon.tech/db')
        self.assertTrue(args['ssl'].check_hostname)

    def test_neon_rejects_insecure_tls(self):
        with self.assertRaisesRegex(ValueError, 'verified TLS'):
            connection_options('postgresql://user:pw@ep-test.neon.tech/db?sslmode=disable')

    def test_explicit_local_database_without_tls(self):
        _, args = connection_options('postgresql://user:pw@localhost/db?sslmode=disable')
        self.assertIs(args['ssl'], False)

    def test_conflicting_tls_options_rejected(self):
        with self.assertRaisesRegex(ValueError, 'either sslmode or ssl'):
            connection_options('postgresql://user:pw@localhost/db?sslmode=require&ssl=require')

    def test_settings_load_same_env_outside_backend(self):
        original = Path.cwd()
        try:
            os.chdir(BACKEND_DIR.parent)
            self.assertEqual(Settings().DATABASE_URL, Settings(_env_file=BACKEND_DIR / '.env').DATABASE_URL)
        finally:
            os.chdir(original)

    def test_api_and_alembic_use_same_connection_options(self):
        with patch('app.db.connection.create_async_engine') as create:
            create_database_engine()
            api = create.call_args
            create_database_engine(migrations=True)
            migrations = create.call_args
        self.assertEqual(api.args[0], migrations.args[0])
        self.assertEqual(api.kwargs['connect_args'].keys(), migrations.kwargs['connect_args'].keys())
        self.assertTrue(api.kwargs['pool_pre_ping'])
        self.assertFalse(api.kwargs['echo'])
        self.assertTrue(api.kwargs['hide_parameters'])
        self.assertIs(migrations.kwargs['poolclass'], NullPool)


if __name__ == '__main__':
    unittest.main()
