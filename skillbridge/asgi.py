
import os

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "skillbridge.settings"
)

from django.core.asgi import get_asgi_application

django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter
from channels.sessions import SessionMiddlewareStack

from core.middleware import StudentSessionMiddleware
from core.routing import websocket_urlpatterns


application = ProtocolTypeRouter({
    "http": django_asgi_app,

    "websocket": SessionMiddlewareStack(
        StudentSessionMiddleware(
            URLRouter(websocket_urlpatterns)
        )
    ),
})
