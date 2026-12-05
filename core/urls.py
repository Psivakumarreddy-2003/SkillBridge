
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static

from . import views
from .views import (
    SaveSkillView,
    SavedSkillsView,
    NotificationMarkReadView,
)

urlpatterns = [

    # Home
    path("", views.HomeView.as_view(), name="home"),

    # Authentication
    path("register/", views.RegisterView.as_view(), name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),

    # Dashboard and Profile
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("profile/", views.ProfileView.as_view(), name="profile"),

    # Explore Skills
    path("skills/", views.ExploreSkillsView.as_view(), name="skills"),
    path("explore-skills/", views.ExploreSkillsView.as_view(), name="explore_skills"),

    # My Skills
    path("my-skills/", views.MySkillListView.as_view(), name="my_skills"),
    path("skills/add/", views.SkillCreateView.as_view(), name="skill_add"),

    # Skill Details
    path("skills/<int:pk>/", views.SkillDetailView.as_view(), name="skill_detail"),
    path("skills/<int:pk>/edit/", views.SkillUpdateView.as_view(), name="skill_edit"),
    path("skills/<int:pk>/delete/", views.SkillDeleteView.as_view(), name="skill_delete"),

    # Mentorship and Reviews
    path("skills/<int:skill_id>/request/", views.MentorshipCreateView.as_view(), name="request_add"),
    path("skills/<int:skill_id>/review/", views.ReviewCreateView.as_view(), name="review_add"),

    # Requests
    path("requests/", views.RequestListView.as_view(), name="requests"),
    path("requests/<int:pk>/<str:action>/", views.RequestActionView.as_view(), name="request_action"),

    # Learning Goals
    path("learning/", views.LearningGoalListView.as_view(), name="goals"),
    path("learning/add/", views.LearningGoalCreateView.as_view(), name="goal_add"),
    path("learning/<int:pk>/edit/", views.LearningGoalUpdateView.as_view(), name="goal_edit"),

    # Notifications
    path("notifications/", views.NotificationListView.as_view(), name="notifications"),
    path("notifications/<int:pk>/read/", NotificationMarkReadView.as_view(), name="notification_mark_read"),

    # Admin Student Management
    path("manage-students/", views.AdminStudentsView.as_view(), name="admin_students"),
    path("manage-students/<int:pk>/", views.AdminStudentDetailView.as_view(), name="admin_student_detail"),

    # Save / Unsave Skills
    path("skills/<int:skill_id>/save/", SaveSkillView.as_view(), name="save_skill"),
    path("saved-skills/", SavedSkillsView.as_view(), name="saved_skills"),

    # Chat
    path("chat/", views.ChatInboxView.as_view(), name="chat_inbox"),
    path("chat/<int:user_id>/", views.ChatRoomView.as_view(), name="chat_room"),
]

# Serve static and media files during development
if settings.DEBUG:
    urlpatterns += static(
        settings.STATIC_URL,
        document_root=settings.BASE_DIR / "static"
    )

    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
