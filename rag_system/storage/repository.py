"""PostgreSQL in production; SQLite only for explicit legacy migration/tests."""
import os

class Repository:
    def __new__(cls, database=None):
        if database is not None:
            from rag_system.storage.legacy_sqlite import Repository as LegacyRepository
            return LegacyRepository(database)
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.config.settings')
        import django
        from django.apps import apps
        if not apps.ready:
            django.setup()
        from rag_system.storage.postgresql import PostgreSQLRepository
        return PostgreSQLRepository()
