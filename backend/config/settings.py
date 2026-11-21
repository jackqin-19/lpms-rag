"""Local deployment defaults. Production identity and network settings are explicit."""
import os
from pathlib import Path
from urllib.parse import urlparse, unquote

BASE_DIR = Path(__file__).resolve().parents[2]
envfile = BASE_DIR / '.env'
if envfile.exists():
    for line in envfile.read_text(encoding='utf-8').splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            os.environ.setdefault(key.strip(), value.strip())
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '')
if not SECRET_KEY or SECRET_KEY.startswith('REPLACE_'):
    raise RuntimeError('请先在本地.env中设置独立随机DJANGO_SECRET_KEY')
DEBUG = False
ALLOWED_HOSTS = ['127.0.0.1', 'localhost', '[::1]', 'testserver']
INSTALLED_APPS = ['django.contrib.auth', 'django.contrib.contenttypes', 'django.contrib.sessions',
                  'django.contrib.staticfiles', 'rest_framework', 'backend.knowledge']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware', 'whitenoise.middleware.WhiteNoiseMiddleware',
              'django.contrib.sessions.middleware.SessionMiddleware', 'django.middleware.common.CommonMiddleware',
              'django.middleware.csrf.CsrfViewMiddleware', 'django.contrib.auth.middleware.AuthenticationMiddleware',
              'django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF = 'backend.config.urls'
ASGI_APPLICATION = 'backend.config.asgi.application'
database = urlparse(os.environ.get('DATABASE_URL', ''))
if database.scheme not in ('postgres', 'postgresql'):
    raise RuntimeError('DATABASE_URL必须指向PostgreSQL；不会自动回退到SQLite')
DATABASES = {'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': database.path.lstrip('/'),
    'USER': unquote(database.username or ''), 'PASSWORD': unquote(database.password or ''),
    'HOST': database.hostname or '127.0.0.1', 'PORT': database.port or 55432, 'CONN_MAX_AGE': 0}}
LANGUAGE_CODE = 'zh-hans'
TIME_ZONE = 'Asia/Shanghai'
USE_TZ = True
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'data' / 'static'
WHITENOISE_ROOT = BASE_DIR / 'frontend' / 'dist'
WHITENOISE_INDEX_FILE = True
WHITENOISE_AUTOREFRESH = True
KNOWLEDGE_ORIGINALS = BASE_DIR / 'data' / 'originals'
KNOWLEDGE_PAGE_PREVIEWS = BASE_DIR / 'data' / 'page_previews'
PDF_PREVIEW_RENDERER = os.environ.get('RAG_PDFTOPPM','')
DATA_UPLOAD_MAX_MEMORY_SIZE = 28_000_000
FILE_UPLOAD_MAX_MEMORY_SIZE = 1_000_000
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = 'Strict'
SESSION_COOKIE_SAMESITE = 'Strict'
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
REST_FRAMEWORK = {'DEFAULT_AUTHENTICATION_CLASSES': ['backend.knowledge.authentication.LocalAuthentication'],
    'DEFAULT_PERMISSION_CLASSES': ['backend.knowledge.authentication.LocalWorkspacePermission'],
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
    'EXCEPTION_HANDLER': 'backend.knowledge.api_errors.exception_handler',
    'UNAUTHENTICATED_USER': None}
