from django import forms
from django.contrib.auth.models import User
from .models import StudentProfile, Skill, MentorshipRequest, LearningGoal, SkillReview

class RegisterForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput, min_length=8)
    confirm_password = forms.CharField(widget=forms.PasswordInput)
    class Meta:
        model = User
        fields = ["first_name", "last_name", "username", "email", "password", "confirm_password"]
    def clean(self):
        data = super().clean()
        if data.get("password") != data.get("confirm_password"):
            self.add_error("confirm_password", "Passwords do not match.")
        return data
    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit: user.save()
        return user

class ProfileForm(forms.ModelForm):
    class Meta:
        model = StudentProfile
        exclude = ["user"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 3})}

class SkillForm(forms.ModelForm):
    class Meta:
        model = Skill
        exclude = ["owner", "created_at"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

class MentorshipRequestForm(forms.ModelForm):
    requested_date = forms.DateTimeField(
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"})
    )
    class Meta:
        model = MentorshipRequest
        fields = ["requested_date", "message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 3})}

class LearningGoalForm(forms.ModelForm):
    class Meta:
        model = LearningGoal
        fields = ["skill_name", "description", "progress_percentage", "status"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}), "progress_percentage": forms.NumberInput(attrs={"min": 0, "max": 100})}

class SkillReviewForm(forms.ModelForm):

    class Meta:
        model = SkillReview
        fields = ["rating", "feedback"]

        widgets = {
            "rating": forms.Select(
                choices=[
                    (1, "⭐ 1 Star"),
                    (2, "⭐⭐ 2 Stars"),
                    (3, "⭐⭐⭐ 3 Stars"),
                    (4, "⭐⭐⭐⭐ 4 Stars"),
                    (5, "⭐⭐⭐⭐⭐ 5 Stars"),
                ],
                attrs={"class": "form-select"}
            ),
            "feedback": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "Share your learning experience..."
                }
            ),
        }

    def clean_rating(self):
        rating = self.cleaned_data.get("rating")

        if rating not in range(1, 6):
            raise forms.ValidationError(
                "Please select a rating between 1 and 5 stars."
            )

        return rating

    def clean_feedback(self):
        feedback = self.cleaned_data.get("feedback", "")

        if len(feedback) > 1000:
            raise forms.ValidationError(
                "Feedback cannot exceed 1000 characters."
            )

        return feedback