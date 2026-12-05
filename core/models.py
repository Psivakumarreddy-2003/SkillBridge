from django.conf import settings
from django.db import models
from django.utils import timezone

class StudentProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="student_profile")
    profile_image = models.ImageField(upload_to="profiles/", blank=True, null=True)
    department = models.CharField(max_length=120, blank=True)
    year_of_study = models.CharField(max_length=30, blank=True)
    bio = models.TextField(blank=True)
    location = models.CharField(max_length=120, blank=True)
    skills_to_teach = models.CharField(max_length=500, blank=True, help_text="Separate skills with commas")
    skills_to_learn = models.CharField(max_length=500, blank=True, help_text="Separate skills with commas")

    def __str__(self):
        return f"{self.user.username}'s profile"

class Skill(models.Model):
    LEVELS = [("Beginner", "Beginner"), ("Intermediate", "Intermediate"), ("Advanced", "Advanced")]
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="skills")
    title = models.CharField(max_length=120)
    description = models.TextField()
    category = models.CharField(max_length=80)
    skill_level = models.CharField(max_length=20, choices=LEVELS, default="Beginner")
    thumbnail = models.ImageField(upload_to="skills/", blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

class MentorshipRequest(models.Model):
    STATUSES = [("Pending", "Pending"), ("Accepted", "Accepted"), ("Rejected", "Rejected"), ("Cancelled", "Cancelled")]
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_requests")
    mentor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="received_requests")
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="mentorship_requests")
    requested_date = models.DateTimeField()
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default="Pending")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.requester} → {self.mentor}: {self.skill}"

class LearningGoal(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="learning_goals")
    skill_name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    progress_percentage = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=30, default="In progress")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.skill_name

class Notification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    message = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

class SkillReview(models.Model):
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="written_reviews")
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField()
    feedback = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("reviewer", "skill")

class SavedSkill(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_skills"
    )

    skill = models.ForeignKey(
        Skill,
        on_delete=models.CASCADE,
        related_name="saved_by"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("student", "skill")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.student.username} saved {self.skill.title}"

class ChatMessage(models.Model):

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_chat_messages"
    )

    receiver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_chat_messages"
    )

    message = models.TextField()
    
    is_delivered = models.BooleanField(default=False)

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.sender.username} → {self.receiver.username}"
