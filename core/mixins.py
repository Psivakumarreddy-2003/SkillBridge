
from django.contrib.auth import get_user_model
from django.shortcuts import redirect
from django.contrib import messages

User = get_user_model()

ADMIN_USERNAME = "Siva2003"


class SessionStudentRequiredMixin:
    """Checks whether the student is logged in using the session."""

    def dispatch(self, request, *args, **kwargs):
        student_id = request.session.get("student_id")

        if not student_id:
            return redirect("login")

        try:
            request.user = User.objects.get(
                pk=student_id,
                is_active=True
            )
        except User.DoesNotExist:
            request.session.flush()
            messages.error(request, "Please log in again.")
            return redirect("login")

        return super().dispatch(request, *args, **kwargs)


class AdminOnlyMixin:
    """Only the Siva2003 account can manage skills."""

    def dispatch(self, request, *args, **kwargs):

        if not request.user.is_authenticated:
            return redirect("login")

        if request.user.username != ADMIN_USERNAME:
            messages.error(
                request,
                "Only Admin can add, edit or delete skills."
            )
            return redirect("explore_skills")

        return super().dispatch(request, *args, **kwargs)
