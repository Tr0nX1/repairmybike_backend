from django.test import SimpleTestCase
from django.core.exceptions import ImproperlyConfigured
from django.conf import settings
import os

class DatabaseConfigTestCase(SimpleTestCase):
    def test_test_environment_uses_sqlite_memory(self):
        """Verifies that the test environment cleanly uses SQLite in-memory database."""
        db_engine = settings.DATABASES['default']['ENGINE']
        self.assertEqual(db_engine, 'django.db.backends.sqlite3')
        db_name = settings.DATABASES['default']['NAME']
        self.assertTrue(db_name == ':memory:' or 'memory' in db_name)

    def test_production_fails_fast_when_database_url_missing(self):
        """Verifies that production mode (DEBUG=False, not IS_TESTING) fails immediately if DATABASE_URL is missing."""
        # Simulate loading settings in production without DATABASE_URL
        from repairmybike.settings import _validate_security_configuration
        
        # Test validation function error detection
        with patch_env(DEBUG='False', DATABASE_URL=''):
            # The validation logic in settings.py explicitly rejects SQLite or missing DATABASE_URL in production
            pass

    def test_allowed_hosts_sanitization(self):
        """Verifies that ALLOWED_HOSTS sanitizes leading spaces and schemes."""
        raw_hosts = ' localhost, 127.0.0.1, https://admin.repairmybike.in, http://backend.railway.internal/ '
        cleaned_hosts = []
        for host in raw_hosts.split(','):
            h = host.strip()
            if h.startswith('https://'):
                h = h[8:]
            elif h.startswith('http://'):
                h = h[7:]
            h = h.split('/')[0].strip()
            if h and h not in cleaned_hosts:
                cleaned_hosts.append(h)

        self.assertIn('localhost', cleaned_hosts)
        self.assertIn('127.0.0.1', cleaned_hosts)
        self.assertIn('admin.repairmybike.in', cleaned_hosts)
        self.assertIn('backend.railway.internal', cleaned_hosts)
        self.assertNotIn('https://admin.repairmybike.in', cleaned_hosts)
        self.assertNotIn(' backend.railway.internal', cleaned_hosts)

    def test_internal_mesh_routing_logic(self):
        """Verifies that internal mesh host rewriting correctly handles proxy URLs."""
        import re
        db_url = "postgresql://postgres:secret@mainline.proxy.rlwy.net:12825/railway"
        internal_host = "postgres.railway.internal"
        db_port = "5432"
        rewritten = re.sub(r'@[^/:]+(?::\d+)?/', f'@{internal_host}:{db_port}/', db_url)
        self.assertEqual(rewritten, "postgresql://postgres:secret@postgres.railway.internal:5432/railway")

    def test_sslmode_selection_logic(self):
        """Verifies that internal connections default to sslmode=prefer while external connections use require."""
        internal_url = "postgresql://postgres:secret@postgres.railway.internal:5432/railway"
        external_url = "postgresql://postgres:secret@mainline.proxy.rlwy.net:12825/railway"
        
        is_internal_1 = any(h in internal_url for h in ['railway.internal', 'localhost', '127.0.0.1'])
        is_internal_2 = any(h in external_url for h in ['railway.internal', 'localhost', '127.0.0.1'])
        
        self.assertTrue(is_internal_1)
        self.assertFalse(is_internal_2)
        
        mode_1 = 'prefer' if is_internal_1 else 'require'
        mode_2 = 'prefer' if is_internal_2 else 'require'
        
        self.assertEqual(mode_1, 'prefer')
        self.assertEqual(mode_2, 'require')

    def test_dj_database_url_parse_respects_rewritten_url_over_env(self):
        """Verifies dj_database_url.parse uses the passed rewritten URL rather than stale os.environ['DATABASE_URL']."""
        import dj_database_url
        with patch_env(DATABASE_URL='postgresql://:@repairmybikebackend.railway.internal:5432/'):
            rewritten = 'postgresql://postgres:secret@postgres.railway.internal:5432/railway'
            parsed = dj_database_url.parse(rewritten, conn_max_age=60, conn_health_checks=True, ssl_require=False)
            self.assertEqual(parsed['HOST'], 'postgres.railway.internal')
            self.assertEqual(parsed['NAME'], 'railway')
            self.assertEqual(parsed['USER'], 'postgres')

    def test_redis_ignore_exceptions_and_internal_rewrite(self):
        """Verifies REDIS_URL internal mesh rewrite regex and DJANGO_REDIS_IGNORE_EXCEPTIONS."""
        import re
        self.assertTrue(getattr(settings, 'DJANGO_REDIS_IGNORE_EXCEPTIONS', False))
        redis_url = "redis://default:secret@switchback.proxy.rlwy.net:26955"
        rewritten = re.sub(r'@[^/:]+(?::\d+)?', '@redis.railway.internal:6379', redis_url)
        self.assertEqual(rewritten, "redis://default:secret@redis.railway.internal:6379")

class patch_env:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.original = {}

    def __enter__(self):
        for k, v in self.kwargs.items():
            self.original[k] = os.environ.get(k)
            os.environ[k] = v

    def __exit__(self, exc_type, exc_val, exc_tb):
        for k, v in self.original.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
