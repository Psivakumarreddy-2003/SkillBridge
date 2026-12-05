
from django.urls import path

from .consumers import (
    NotificationConsumer,
    ChatConsumer,
)

websocket_urlpatterns = [

    # Real-time Notifications
    path(
        "ws/notifications/",
        NotificationConsumer.as_asgi()
    ),

    # Real-time Chat
    path(
        "ws/chat/<int:user_id>/",
        ChatConsumer.as_asgi()
    ),
]
