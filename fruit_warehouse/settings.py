"""
Django settings for fruit_warehouse project.
Đề tài: NGHIÊN CỨU ỨNG DỤNG IOT TRONG GIÁM SÁT BẢO QUẢN VÀ QUẢN LÝ KHO TRÁI CÂY TÍCH HỢP AI
CSDL: Microsoft SQL Server (FruitWarehouseDB) qua mssql-django
Theme Admin: Django Jazzmin (Bootstrap 5 AdminLTE Dashboard)
"""

from pathlib import Path
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(os.path.join(BASE_DIR, '.env'))

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "django-insecure-gz$-z*h7o@ykcnv)*i89$ip&@vf2j$%g0hrsfvh%(5v%2mmo1+")

DEBUG = True

ALLOWED_HOSTS = ['*']

CSRF_TRUSTED_ORIGINS = [
    'http://172.197.176.99',
    'https://172.197.176.99',
    'http://172.197.176.99:8000',
    'https://tiendat-fruit-iot.loca.lt',
    'http://tiendat-fruit-iot.loca.lt',
    'https://*.loca.lt',
    'http://*.loca.lt',
    'https://*.ngrok-free.app',
    'http://*.ngrok-free.app',
    'https://*.ngrok-free.dev',
    'https://*.ngrok.io',
    'https://*.trycloudflare.com',
    'http://127.0.0.1:8000',
    'http://localhost:8000',
]

# Application definition
INSTALLED_APPS = [
    "jazzmin",  # Modern Admin Dashboard theme (must be before django.contrib.admin)
    "daphne",   # ASGI server for WebSockets (must be before django.contrib.staticfiles)
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Third party apps
    "channels",
    # Local apps
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "fruit_warehouse.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.cart_processor",
            ],
        },
    },
]

WSGI_APPLICATION = "fruit_warehouse.wsgi.application"
ASGI_APPLICATION = "fruit_warehouse.asgi.application"

# Database Configuration: Microsoft SQL Server (Tự động hỗ trợ cả Windows Local & Ubuntu Linux VPS)
_DB_USER = os.environ.get("DB_USER", "").strip()
_DB_PASSWORD = os.environ.get("DB_PASSWORD", "").strip()
_DB_HOST = os.environ.get("DB_HOST", "localhost").strip()
_DB_PORT = os.environ.get("DB_PORT", "").strip()
_DB_NAME = os.environ.get("DB_NAME", "FruitWarehouseDB").strip()

if _DB_USER:
    DATABASES = {
        "default": {
            "ENGINE": "mssql",
            "NAME": _DB_NAME,
            "HOST": _DB_HOST,
            "PORT": _DB_PORT or "1433",
            "USER": _DB_USER,
            "PASSWORD": _DB_PASSWORD,
            "OPTIONS": {
                "driver": os.environ.get("DB_DRIVER", "ODBC Driver 18 for SQL Server"),
                "extra_params": "TrustServerCertificate=yes;",
            },
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "mssql",
            "NAME": _DB_NAME,
            "HOST": _DB_HOST,
            "USER": "",
            "PASSWORD": "",
            "OPTIONS": {
                "driver": os.environ.get("DB_DRIVER", "ODBC Driver 17 for SQL Server"),
                "trusted_connection": "yes",
            },
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Internationalization
LANGUAGE_CODE = "vi"
TIME_ZONE = "Asia/Ho_Chi_Minh"
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Media files (Uploaded images, QR codes, Excel files)
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ===========================================================
# CẤU HÌNH GIAO DIỆN ADMIN CHUYÊN NGHIỆP (DJANGO JAZZMIN)
# ===========================================================
JAZZMIN_SETTINGS = {
    "site_title": "FruitFresh Admin",
    "site_header": "KHO TRÁI CÂY IOT & AI",
    "site_brand": "FruitFresh Pro",
    "welcome_sign": "Hệ Thống Quản Lý Kho & Phân Phối Trái Cây Thông Minh",
    "copyright": "FruitFresh IoT & AI System",
    "search_model": ["core.Fruit", "core.Batch"],
    "topmenu_links": [
        {"name": "Trang chủ Shop", "url": "home"},
        {"name": "Thủ kho", "url": "warehouse_dashboard"},
        {"name": "KTV IoT", "url": "iot_dashboard"},
        {"name": "Bán hàng", "url": "sales_dashboard"},
    ],
    "show_sidebar": True,
    "navigation_expanded": True,
    "icons": {
        "auth": "fas fa-users-cog",
        "auth.user": "fas fa-user",
        "auth.Group": "fas fa-users",
        "core.Profile": "fas fa-id-badge",
        "core.StorageZone": "fas fa-warehouse",
        "core.Category": "fas fa-tags",
        "core.Fruit": "fas fa-apple-alt",
        "core.Sensor": "fas fa-microchip",
        "core.Threshold": "fas fa-sliders-h",
        "core.SensorData": "fas fa-chart-line",
        "core.Batch": "fas fa-qrcode",
        "core.Order": "fas fa-shopping-cart",
        "core.OrderDetail": "fas fa-receipt",
        "core.ChatHistory": "fas fa-robot",
        "core.CartItem": "fas fa-cart-plus",
        "core.AlertLog": "fas fa-bell",
        "core.ActivityLog": "fas fa-history",
    },
    "default_icon_parents": "fas fa-chevron-circle-right",
    "default_icon_children": "fas fa-circle",
    "order_with_respect_to": ["core", "core.Fruit", "core.Batch", "core.Order", "core.StorageZone", "core.Sensor", "auth"],
}

JAZZMIN_UI_TWEAKS = {
    "navbar_small_text": False,
    "footer_small_text": False,
    "body_small_text": False,
    "brand_small_text": False,
    "brand_colour": "navbar-success",
    "accent": "accent-success",
    "navbar": "navbar-dark navbar-success",
    "no_navbar_border": False,
    "navbar_fixed": True,
    "layout_boxed": False,
    "footer_fixed": False,
    "sidebar_fixed": True,
    "sidebar": "sidebar-dark-success",
    "sidebar_nav_small_text": False,
    "sidebar_disable_expand": False,
    "sidebar_nav_child_indent": True,
    "sidebar_nav_compact_style": False,
    "sidebar_nav_legacy_style": False,
    "sidebar_nav_flat_style": False,
    "theme": "flatly",
    "default_theme_mode": "auto",
    "button_classes": {
        "primary": "btn-outline-primary",
        "secondary": "btn-outline-secondary",
        "info": "btn-info",
        "warning": "btn-warning",
        "danger": "btn-danger",
        "success": "btn-success"
    }
}

# ===========================================================
# CẤU HÌNH CỔNG THANH TOÁN VNPAY SANDBOX
# ===========================================================
VNPAY = {
    'TMN_CODE': os.environ.get('VNPAY_TMN_CODE', 'FHXISUCD'),
    'HASH_SECRET': os.environ.get('VNPAY_HASH_SECRET', 'MSYNDNHTWMWQNKFQIOYEKSTQBFSWRFIH'),
    'URL': 'https://sandbox.vnpayment.vn/paymentv2/vpcpay.html',
    'RETURN_URL': os.environ.get('VNPAY_RETURN_URL', 'http://127.0.0.1:8000/payment/vnpay-return/'),
    'IPN_URL': os.environ.get('VNPAY_IPN_URL', 'http://127.0.0.1:8000/payment/vnpay-ipn/'),
}

# ===========================================================
# CẤU HÌNH CẢNH BÁO TELEGRAM BOT (IOT KHO LẠNH)
# ===========================================================
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "7891234567:AAExampleTokenForDemo")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "-1001234567890")

# ===========================================================
# CẤU HÌNH TRỢ LÝ TRÍ TUỆ NHÂN TẠO GOOGLE GEMINI FLASH
# ===========================================================
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = "gemini-2.5-flash"

# ===========================================================
# CẤU HÌNH KHÓA BẢO MẬT API TELEMETRY IOT
# ===========================================================
IOT_SECRET_KEY = os.environ.get("IOT_SECRET_KEY", "fruitfresh-iot-secret-2026")

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'home'
LOGOUT_REDIRECT_URL = 'login'



