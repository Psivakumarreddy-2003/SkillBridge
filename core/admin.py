from django.contrib import admin
from .models import StudentProfile, Skill, MentorshipRequest, LearningGoal, Notification, SkillReview

admin.site.register(StudentProfile)
admin.site.register(Skill)
admin.site.register(MentorshipRequest)
admin.site.register(LearningGoal)
admin.site.register(Notification)
admin.site.register(SkillReview)
