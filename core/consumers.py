
import json

from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.layers import get_channel_layer
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth import get_user_model

from .models import ChatMessage


ADMIN_USERNAME = "Siva2003"

# Single-process development connection tracking
ACTIVE_USER_CONNECTIONS = {}


# ==================================================
# DATABASE HELPERS
# ==================================================

@database_sync_to_async
def can_access_chat(user, user_id):
    User = get_user_model()

    other_user = User.objects.filter(
        pk=user_id,
        is_active=True
    ).first()

    if not other_user or other_user.pk == user.pk:
        return False

    if user.username == ADMIN_USERNAME:
        return other_user.username != ADMIN_USERNAME

    return other_user.username == ADMIN_USERNAME


@database_sync_to_async
def mark_message_delivered(message_id, receiver_id):
    return ChatMessage.objects.filter(
        pk=message_id,
        receiver_id=receiver_id,
        is_delivered=False
    ).update(is_delivered=True)


def get_unread_count_sync(viewer_id, other_user_id):
    return ChatMessage.objects.filter(
        sender_id=other_user_id,
        receiver_id=viewer_id,
        is_read=False
    ).count()


@database_sync_to_async
def get_unread_count(viewer_id, other_user_id):
    return get_unread_count_sync(viewer_id, other_user_id)


# ==================================================
# ONLINE STATUS HELPER
# ==================================================

async def broadcast_presence(channel_layer, user_id, online):
    await channel_layer.group_send(
        "online_users",
        {
            "type": "presence_status",
            "user_id": user_id,
            "online": online
        }
    )


# ==================================================
# NOTIFICATION CONSUMER
# ==================================================

class NotificationConsumer(AsyncWebsocketConsumer):

    async def connect(self):

        user = self.scope.get("user")

        if not user or not user.is_authenticated:
            await self.close()
            return

        self.user_id = user.id
        self.group_name = f"notifications_{self.user_id}"
        self.presence_group = "online_users"

        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )

        await self.channel_layer.group_add(
            self.presence_group,
            self.channel_name
        )

        await self.accept()

        # Track active connections
        previous_count = ACTIVE_USER_CONNECTIONS.get(
            self.user_id, 0
        )

        ACTIVE_USER_CONNECTIONS[self.user_id] = previous_count + 1

        # Send current online users
        await self.send(text_data=json.dumps({
            "event": "online_users",
            "user_ids": list(ACTIVE_USER_CONNECTIONS.keys())
        }))

        # Broadcast when user becomes online
        if previous_count == 0:
            await broadcast_presence(
                self.channel_layer,
                self.user_id,
                True
            )

        print(
            f"Notification connected: {self.user_id}"
        )

    async def disconnect(self, close_code):

        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(
                self.group_name,
                self.channel_name
            )

        if hasattr(self, "presence_group"):
            await self.channel_layer.group_discard(
                self.presence_group,
                self.channel_name
            )

        if hasattr(self, "user_id"):

            count = ACTIVE_USER_CONNECTIONS.get(
                self.user_id, 0
            )

            if count <= 1:

                ACTIVE_USER_CONNECTIONS.pop(
                    self.user_id, None
                )

                await broadcast_presence(
                    self.channel_layer,
                    self.user_id,
                    False
                )

            else:
                ACTIVE_USER_CONNECTIONS[self.user_id] = count - 1

    # Normal notifications
    async def send_notification(self, event):

        await self.send(text_data=json.dumps({
            "event": "notification",
            "message": event.get("message", ""),
            "notification_id": event.get("notification_id")
        }))

    # New chat message notification
    async def send_chat_notification(self, event):

        await self.send(text_data=json.dumps({
            "event": "new_chat_message",
            "message": event["message"],
            "message_id": event["message_id"],
            "sender_id": event["sender_id"],
            "sender_username": event["sender_username"],
            "receiver_id": self.user_id,
            "created_at": event["created_at"]
        }))

        # Mark message as delivered
        await mark_message_delivered(
            event["message_id"],
            self.user_id
        )

        # Calculate unread messages from this sender
        unread_count = await get_unread_count(
            self.user_id,
            event["sender_id"]
        )

        # Update recipient's inbox live
        await self.channel_layer.group_send(
            self.group_name,
            {
                "type": "unread_count_update",
                "user_id": event["sender_id"],
                "unread_count": unread_count
            }
        )

        # Notify sender about delivery
        first_id = min(
            event["sender_id"],
            self.user_id
        )

        second_id = max(
            event["sender_id"],
            self.user_id
        )

        await self.channel_layer.group_send(
            f"chat_{first_id}_{second_id}",
            {
                "type": "delivery_update",
                "message_id": event["message_id"],
                "receiver_id": self.user_id
            }
        )

    # Online/offline status
    async def presence_status(self, event):

        await self.send(text_data=json.dumps({
            "event": "presence",
            "user_id": event["user_id"],
            "online": event["online"]
        }))

    # Live unread count update
    async def unread_count_update(self, event):

        await self.send(text_data=json.dumps({
            "event": "unread_count_update",
            "user_id": event["user_id"],
            "unread_count": event["unread_count"]
        }))


# ==================================================
# CHAT CONSUMER
# ==================================================

class ChatConsumer(AsyncWebsocketConsumer):

    async def connect(self):

        user = self.scope.get("user")

        if not user or not user.is_authenticated:
            await self.close()
            return

        try:
            self.other_user_id = int(
                self.scope["url_route"]["kwargs"]["user_id"]
            )
        except (ValueError, TypeError, KeyError):
            await self.close()
            return

        allowed = await can_access_chat(
            user,
            self.other_user_id
        )

        if not allowed:
            await self.close()
            return

        self.user_id = user.id
        self.username = user.username

        first_id = min(
            self.user_id,
            self.other_user_id
        )

        second_id = max(
            self.user_id,
            self.other_user_id
        )

        self.group_name = f"chat_{first_id}_{second_id}"
        self.user_group = f"user_connections_{self.user_id}"

        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )

        await self.channel_layer.group_add(
            self.user_group,
            self.channel_name
        )

        await self.accept()

        # Track active connections
        previous_count = ACTIVE_USER_CONNECTIONS.get(
            self.user_id, 0
        )

        ACTIVE_USER_CONNECTIONS[self.user_id] = previous_count + 1

        if previous_count == 0:
            await broadcast_presence(
                self.channel_layer,
                self.user_id,
                True
            )

        # Check other user's online status
        other_online = (
            ACTIVE_USER_CONNECTIONS.get(
                self.other_user_id, 0
            ) > 0
        )

        await self.send(text_data=json.dumps({
            "event": "presence",
            "user_id": self.other_user_id,
            "online": other_online
        }))

        # Update presence in conversation
        await self.channel_layer.group_send(
            self.group_name,
            {
                "type": "presence_update",
                "user_id": self.user_id,
                "online": True
            }
        )

        print(
            f"Chat connected: {self.user_id} -> "
            f"{self.other_user_id}"
        )

    async def disconnect(self, close_code):

        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(
                self.group_name,
                self.channel_name
            )

        if hasattr(self, "user_group"):
            await self.channel_layer.group_discard(
                self.user_group,
                self.channel_name
            )

        if hasattr(self, "user_id"):

            count = ACTIVE_USER_CONNECTIONS.get(
                self.user_id, 0
            )

            if count <= 1:

                ACTIVE_USER_CONNECTIONS.pop(
                    self.user_id, None
                )

                await broadcast_presence(
                    self.channel_layer,
                    self.user_id,
                    False
                )

                if hasattr(self, "group_name"):
                    await self.channel_layer.group_send(
                        self.group_name,
                        {
                            "type": "presence_update",
                            "user_id": self.user_id,
                            "online": False
                        }
                    )

            else:
                ACTIVE_USER_CONNECTIONS[self.user_id] = count - 1

    # Receive typing events
    async def receive(self, text_data=None, bytes_data=None):

        if not text_data:
            return

        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return

        if data.get("event") == "typing":

            await self.channel_layer.group_send(
                self.group_name,
                {
                    "type": "typing_update",
                    "user_id": self.user_id,
                    "username": self.username,
                    "is_typing": bool(
                        data.get("is_typing", False)
                    )
                }
            )

    # Force logout
    async def force_logout(self, event):

        await self.close(code=4001)

    # New message received by an open chat
    async def chat_message(self, event):

        await self.send(text_data=json.dumps({
            "event": "message",
            "message_id": event["message_id"],
            "message": event["message"],
            "sender_id": event["sender_id"],
            "sender_username": event["sender_username"],
            "receiver_id": event["receiver_id"],
            "created_at": event["created_at"]
        }))

        # Mark delivered on receiver's connection
        if self.user_id == event["receiver_id"]:

            await mark_message_delivered(
                event["message_id"],
                self.user_id
            )

            await self.channel_layer.group_send(
                self.group_name,
                {
                    "type": "delivery_update",
                    "message_id": event["message_id"],
                    "receiver_id": self.user_id
                }
            )

    # Chat presence update
    async def presence_update(self, event):

        await self.send(text_data=json.dumps({
            "event": "presence",
            "user_id": event["user_id"],
            "online": event["online"]
        }))

    # Typing update
    async def typing_update(self, event):

        await self.send(text_data=json.dumps({
            "event": "typing",
            "user_id": event["user_id"],
            "username": event["username"],
            "is_typing": event["is_typing"]
        }))

    # Delivered receipt
    async def delivery_update(self, event):

        await self.send(text_data=json.dumps({
            "event": "delivery",
            "message_id": event["message_id"],
            "receiver_id": event["receiver_id"]
        }))

    # Read receipt
    async def read_update(self, event):

        await self.send(text_data=json.dumps({
            "event": "read",
            "reader_id": event["reader_id"],
            "message_ids": event["message_ids"]
        }))


# ==================================================
# SEND NORMAL NOTIFICATION
# ==================================================

def send_realtime_notification(notification):

    channel_layer = get_channel_layer()

    async_to_sync(channel_layer.group_send)(
        f"notifications_{notification.recipient_id}",
        {
            "type": "send_notification",
            "message": notification.message,
            "notification_id": notification.id
        }
    )


# ==================================================
# SEND CHAT MESSAGE
# ==================================================

def send_realtime_chat_message(chat_message):

    channel_layer = get_channel_layer()

    first_id = min(
        chat_message.sender_id,
        chat_message.receiver_id
    )

    second_id = max(
        chat_message.sender_id,
        chat_message.receiver_id
    )

    message_data = {
        "message_id": chat_message.id,
        "message": chat_message.message,
        "sender_id": chat_message.sender_id,
        "sender_username": chat_message.sender.username,
        "receiver_id": chat_message.receiver_id,
        "created_at": chat_message.created_at.strftime(
            "%d %b, %I:%M %p"
        )
    }

    # Send to users with conversation open
    async_to_sync(channel_layer.group_send)(
        f"chat_{first_id}_{second_id}",
        {
            "type": "chat_message",
            **message_data
        }
    )

    # Notify recipient on any SkillBridge page
    async_to_sync(channel_layer.group_send)(
        f"notifications_{chat_message.receiver_id}",
        {
            "type": "send_chat_notification",
            "message_id": chat_message.id,
            "message": chat_message.message,
            "sender_id": chat_message.sender_id,
            "sender_username": chat_message.sender.username,
            "created_at": message_data["created_at"]
        }
    )


# ==================================================
# SEND READ RECEIPT AND UPDATE UNREAD COUNT
# ==================================================

def send_realtime_read_receipt(
    reader_id,
    sender_id,
    message_ids
):

    if not message_ids:
        return

    channel_layer = get_channel_layer()

    first_id = min(reader_id, sender_id)
    second_id = max(reader_id, sender_id)

    # Existing read receipt
    async_to_sync(channel_layer.group_send)(
        f"chat_{first_id}_{second_id}",
        {
            "type": "read_update",
            "reader_id": reader_id,
            "message_ids": message_ids
        }
    )

    # Calculate remaining unread messages
    unread_count = get_unread_count_sync(
        reader_id,
        sender_id
    )

    # Update reader's inbox without refreshing
    async_to_sync(channel_layer.group_send)(
        f"notifications_{reader_id}",
        {
            "type": "unread_count_update",
            "user_id": sender_id,
            "unread_count": unread_count
        }
    )


# ==================================================
# FORCE USER CHAT CONNECTIONS TO LOG OUT
# ==================================================

def disconnect_user_chat_connections(user_id):

    channel_layer = get_channel_layer()

    async_to_sync(channel_layer.group_send)(
        f"user_connections_{user_id}",
        {
            "type": "force_logout"
        }
    )
