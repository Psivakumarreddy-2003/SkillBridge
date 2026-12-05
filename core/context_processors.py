from django.contrib.auth import get_user_model
from .models import Notification


def unread_notification_count(request):

    student_id = request.session.get("student_id")

    if not student_id:
        return {"unread_notification_count": 0}

    User = get_user_model()

    student = User.objects.filter(
        pk=student_id,
        is_active=True
    ).first()

    if student is None:
        return {"unread_notification_count": 0}

    count = Notification.objects.filter(
        recipient=student,
        is_read=False
    ).count()

    return {
        "unread_notification_count": count
    }