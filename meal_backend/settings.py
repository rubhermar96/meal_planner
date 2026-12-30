"""
Django settings for meal_backend project.

La configuración sensible o dependiente del entorno se lee de variables de
entorno (fichero .env en local, variables del sistema en el servidor).
Ver .env.example para la lista completa.
"""

from datetime import timedelta
from pathlib import Path
import os
import sys

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


# --- Helpers para leer variables de entorno ---

def env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ('true', '1', 'yes')


def env_list(name, default=''):
    return [item.strip() for item in os.environ.get(name, default).split(',') if item.strip()]


DEBUG = env_bool('DEBUG', False)

# En producción NO hay clave por defecto: preferimos que la app no arranque
# antes que servir con una clave conocida (permitiría falsificar tokens JWT).
SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "Falta la variable de entorno SECRET_KEY. Genera una con:\n"
            "  python -c \"import secrets; print(secrets.token_urlsafe(64))\""
        )
    SECRET_KEY = 'django-insecure-clave-solo-para-desarrollo-local'

# Una clave de ejemplo es tan mala como ninguna: la que genera Django al crear el
# proyecto acabó publicada en el primer commit, y con ella se puede firmar una
# sesión de cualquier usuario.
if not DEBUG and (SECRET_KEY.startswith('django-insecure') or len(SECRET_KEY) < 50):
    raise ImproperlyConfigured(
        "SECRET_KEY es una clave de ejemplo o demasiado corta. Genera una nueva con:\n"
        "  python -c \"import secrets; print(secrets.token_urlsafe(64))\""
    )

ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', 'localhost,127.0.0.1')


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # -- Libraries
    'rest_framework',
    'corsheaders',

    # -- Apps
    'planner',
    'users',
    'recipes',
    'precios',

    'django_cleanup.apps.CleanupConfig', # Should be placed last
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'meal_backend.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'meal_backend.wsgi.application'


# Database
# Por defecto SQLite (desarrollo). Para PostgreSQL en el servidor propio:
# DB_ENGINE=postgresql + DB_NAME/DB_USER/DB_PASSWORD/DB_HOST/DB_PORT
# (requiere añadir "psycopg[binary]" a requirements.txt)

DB_ENGINE = os.environ.get('DB_ENGINE', 'sqlite3')

if DB_ENGINE in ('sqlite', 'sqlite3'):
    # Ojo: la ruta de SQLite tiene su propia variable a propósito. Si se
    # reutilizara DB_NAME, un valor heredado de una configuración anterior de
    # PostgreSQL haría que Django creara una base de datos vacía con ese nombre
    # en lugar de abrir db.sqlite3.
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': os.environ.get('SQLITE_PATH') or BASE_DIR / 'db.sqlite3',
            'OPTIONS': {
                # Cada transacción pide el turno de escribir al empezar. Si empezase
                # leyendo y otra se le adelantara, fallaría con "database is locked"
                # en vez de esperar: pasaba al tachar dos personas a la vez.
                'transaction_mode': 'IMMEDIATE',
                'timeout': 20,
            },
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': f'django.db.backends.{DB_ENGINE}',
            'NAME': os.environ.get('DB_NAME'),
            'USER': os.environ.get('DB_USER'),
            'PASSWORD': os.environ.get('DB_PASSWORD'),
            'HOST': os.environ.get('DB_HOST', 'localhost'),
            'PORT': os.environ.get('DB_PORT', ''),
            'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', 60)),
        }
    }

# Password validation
# https://docs.djangoproject.com/en/6.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.0/topics/i18n/

LANGUAGE_CODE = 'es'

TIME_ZONE = 'Europe/Madrid'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.0/howto/static-files/

STATIC_URL = 'static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
# Con el nombre de cada fichero según su contenido, el navegador puede guardarlo
# para siempre. En desarrollo no: habría que ejecutar collectstatic a cada cambio.
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage' if DEBUG
        else 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

# Media files (Images)
MEDIA_URL = '/media/'
MEDIA_ROOT = os.environ.get('MEDIA_ROOT') or os.path.join(BASE_DIR, 'media')


# CORS: el frontend vive en otro dominio, así que se declara por entorno.
CORS_ALLOWED_ORIGINS = env_list(
    'CORS_ALLOWED_ORIGINS',
    # 4173 es `npm run preview`, la versión compilada.
    'http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173',
)
CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS')

# Dirección del frontend: se usa para construir el enlace de restablecer
# contraseña que se manda por correo.
FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:5173')


# --- Correo ---
# En desarrollo los correos salen por la consola, así que se puede probar el
# restablecimiento de contraseña sin configurar ningún servidor SMTP.
EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND',
    'django.core.mail.backends.console.EmailBackend' if DEBUG
    else 'django.core.mail.backends.smtp.EmailBackend',
)
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', 587))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', True)
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'MealPlanner <no-reply@localhost>')


# --- Seguridad de transporte ---
# Detrás de nginx/Traefik hace falta confiar en la cabecera del proxy para que
# Django sepa que la petición original venía por HTTPS.
if env_bool('USE_X_FORWARDED_PROTO', not DEBUG):
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Se pueden desactivar durante el alta del servidor (antes de tener certificado)
# poniendo SECURE_SSL_REDIRECT=False / SECURE_HSTS_SECONDS=0 en el entorno.
SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', not DEBUG)
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', 0 if DEBUG else 31536000))
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
SECURE_HSTS_PRELOAD = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'


REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    # Esto protege TODA la API por defecto.
    # Solo se podrá acceder si estás logueado, salvo que digamos lo contrario.
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    # Sin paginación, /api/meals/ devolvía la biblioteca entera (con todos los
    # ingredientes anidados) en una sola respuesta. El tamaño de página es
    # holgado para que las pantallas actuales sigan funcionando de una tacada.
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 100,
    # Freno a la fuerza bruta contra el login y a los correos masivos de
    # restablecimiento. Sin esto se podían probar contraseñas sin límite.
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.ScopedRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'login': os.environ.get('THROTTLE_LOGIN', '10/min'),
        'password_reset': os.environ.get('THROTTLE_PASSWORD_RESET', '5/hour'),
        'register': os.environ.get('THROTTLE_REGISTER', '10/hour'),
    },
}

# --- Sesiones ---
# El token de acceso dura poco y la interfaz lo renueva sola con el otro. Cada
# renovación alarga la sesión: solo caduca si pasan dos meses sin entrar.
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=1),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=60),
    'ROTATE_REFRESH_TOKENS': True,
    # Cambiar la contraseña cierra las sesiones que hubiera en otros sitios.
    'CHECK_REVOKE_TOKEN': True,
}


# Las contraseñas se cifran lento a propósito, y las pruebas crean cientos de
# usuarios: así tardan segundos en vez de minutos.
if len(sys.argv) > 1 and sys.argv[1] == 'test':
    PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
