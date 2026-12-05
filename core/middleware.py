
from channels.db import database_sync_to_async
from django.contrib.auth import get_user_model


@database_sync_to_async
def get_student_from_session(session):
    student_id = session.get("student_id")

    if not student_id:
        return None

    User = get_user_model()

    return User.objects.filter(
        id=student_id,
        is_active=True
    ).first()


class StudentSessionMiddleware:

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        scope = dict(scope)

        session = scope.get("session")

        if session is not None:
            student = await get_student_from_session(session)
            scope["user"] = student

        return await self.app(scope, receive, send)
