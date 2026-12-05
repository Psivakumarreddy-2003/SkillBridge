from django.contrib.sites import requests

from .models import SavedSkill
from django.views import View
from django.views.generic import (
    TemplateView,
    ListView,
    DetailView,
    CreateView,
    UpdateView,
    DeleteView,
)
from .consumers import send_realtime_notification
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse, reverse_lazy
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model

from django.db.models import (
    Q,
    Avg,
    Count,
    Case,
    When,
    Value,
    IntegerField,
    FloatField,
)

from django.db.models.functions import Coalesce, Trim

from .models import (
    StudentProfile,
    Skill,
    MentorshipRequest,
    LearningGoal,
    Notification,
    SkillReview,
    ChatMessage,
)

from .forms import (
    RegisterForm,
    ProfileForm,
    SkillForm,
    MentorshipRequestForm,
    LearningGoalForm,
    SkillReviewForm,
)


User = get_user_model()

# Admin username
ADMIN_USERNAME = "Siva2003"


# --------------------------------------------------
# SESSION USER HELPER
# --------------------------------------------------

def get_session_user(request):

    student_id = request.session.get("student_id")

    if not student_id:
        return None

    return User.objects.filter(
        pk=student_id,
        is_active=True
    ).first()


# --------------------------------------------------
# SESSION LOGIN REQUIRED
# --------------------------------------------------

class SessionStudentRequiredMixin:

    def dispatch(self, request, *args, **kwargs):

        student = get_session_user(request)

        if student is None:
            messages.error(
                request,
                "Please log in to continue."
            )
            return redirect("login")

        request.user = student

        return super().dispatch(request, *args, **kwargs)


# --------------------------------------------------
# ADMIN ONLY
# --------------------------------------------------

class AdminOnlyMixin:

    def dispatch(self, request, *args, **kwargs):

        if not request.user.is_authenticated:
            return redirect("login")

        if request.user.username != ADMIN_USERNAME:
            messages.error(
                request,
                "You do not have permission to access this page."
            )
            return redirect("explore_skills")

        return super().dispatch(request, *args, **kwargs)


# --------------------------------------------------
# HOME
# --------------------------------------------------

class HomeView(TemplateView):

    template_name = "home.html"


# --------------------------------------------------
# REGISTER
# --------------------------------------------------

class RegisterView(View):

    def get(self, request):

        if request.session.get("student_id"):
            return redirect("dashboard")

        return render(
            request,
            "registration/register.html",
            {"form": RegisterForm()}
        )

    def post(self, request):

        form = RegisterForm(request.POST)

        if form.is_valid():

            user = form.save()

            StudentProfile.objects.get_or_create(
                user=user
            )

            request.session["student_id"] = user.pk
            request.session["student_name"] = (
                user.first_name or user.username
            )

            request.session.cycle_key()

            messages.success(
                request,
                "Welcome to SkillBridge!"
            )

            return redirect("dashboard")

        return render(
            request,
            "registration/register.html",
            {"form": form}
        )


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

class LoginView(View):

    def get(self, request):

        if request.session.get("student_id"):
            return redirect("dashboard")

        return render(
            request,
            "registration/login.html"
        )

    def post(self, request):

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None and user.is_active:

            request.session["student_id"] = user.pk
            request.session["student_name"] = (
                user.first_name or user.username
            )

            request.session.cycle_key()

            messages.success(
                request,
                "Login successful!"
            )

            return redirect("dashboard")

        messages.error(
            request,
            "Invalid username or password."
        )

        return render(
            request,
            "registration/login.html"
        )


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

class LogoutView(View):

    def post(self, request):

        student_id = request.session.get("student_id")

        if student_id:
            from .consumers import disconnect_user_chat_connections
            disconnect_user_chat_connections(student_id)

        request.session.flush()

        return redirect("home")


# ==================================================
# DASHBOARD WITH SMART SKILL RECOMMENDATIONS
# AND SKILL MATCHING SCORE
# ==================================================

class DashboardView(SessionStudentRequiredMixin, TemplateView):

    template_name = "dashboard.html"

    def get_context_data(self, **kwargs):

        context = super().get_context_data(**kwargs)

        user = self.request.user

        is_admin = user.username == ADMIN_USERNAME

        # ==================================================
        # ADMIN DASHBOARD
        # ==================================================

        if is_admin:

            context.update({

                "is_admin": True,

                "total_students": User.objects.filter(
                    is_active=True
                ).exclude(
                    username=ADMIN_USERNAME
                ).count(),

                "total_skills": Skill.objects.count(),

                "my_skills": Skill.objects.filter(
                    owner=user
                ).count(),

                "incoming": MentorshipRequest.objects.filter(
                    mentor=user
                ).count(),

                "pending": MentorshipRequest.objects.filter(
                    mentor=user,
                    status="Pending"
                ).count(),

                "accepted": MentorshipRequest.objects.filter(
                    mentor=user,
                    status="Accepted"
                ).count(),

                "recent_skills": Skill.objects.select_related(
                    "owner"
                ).order_by("-created_at")[:5],

                "recent_requests": MentorshipRequest.objects.filter(
                    mentor=user
                ).select_related(
                    "requester",
                    "skill"
                ).order_by("-created_at")[:5],

                "goals": LearningGoal.objects.none(),

                "unread_count": Notification.objects.filter(
                    recipient=user,
                    is_read=False
                ).count(),

                "recommended_skills": Skill.objects.none(),

                "learning_interests": "",

            })

        # ==================================================
        # STUDENT DASHBOARD
        # ==================================================

        else:

            profile, created = StudentProfile.objects.get_or_create(
                user=user
            )

            # ----------------------------------------------
            # GET STUDENT LEARNING INTERESTS
            # ----------------------------------------------

            learning_interests = [
                item.strip().lower()
                for item in (profile.skills_to_learn or "").split(",")
                if item.strip()
            ]

            recommended_skills = Skill.objects.none()

            # ----------------------------------------------
            # SMART SKILL RECOMMENDATION SEARCH
            # ----------------------------------------------

            if learning_interests:

                exact_title_query = Q()
                title_query = Q()
                category_query = Q()
                description_query = Q()

                for interest in learning_interests:

                    exact_title_query |= Q(
                        title__iexact=interest
                    )

                    title_query |= Q(
                        title__icontains=interest
                    )

                    category_query |= Q(
                        category__icontains=interest
                    )

                    description_query |= Q(
                        description__icontains=interest
                    )

                # Combine all matching conditions
                matching_query = (
                    exact_title_query |
                    title_query |
                    category_query |
                    description_query
                )

                # ------------------------------------------
                # RANK SKILLS AND CALCULATE MATCH PERCENTAGE
                # ------------------------------------------

                recommended_skills = (
                    Skill.objects
                    .filter(matching_query)
                    .exclude(owner=user)
                    .select_related("owner")
                    .annotate(

                        # Recommendation priority
                        recommendation_priority=Case(

                            When(
                                exact_title_query,
                                then=Value(0)
                            ),

                            When(
                                title_query,
                                then=Value(1)
                            ),

                            When(
                                category_query,
                                then=Value(2)
                            ),

                            default=Value(3),

                            output_field=IntegerField()

                        ),

                        # Skill matching percentage
                        match_percentage=Case(

                            When(
                                exact_title_query,
                                then=Value(100)
                            ),

                            When(
                                title_query,
                                then=Value(90)
                            ),

                            When(
                                category_query,
                                then=Value(75)
                            ),

                            default=Value(60),

                            output_field=IntegerField()

                        ),

                        # Average rating
                        average_rating=Coalesce(
                            Avg("reviews__rating"),
                            Value(0.0),
                            output_field=FloatField()
                        ),

                        # Total reviews
                        review_count=Count(
                            "reviews",
                            distinct=True
                        )

                    )

                    # Order recommendations
                    .order_by(
                        "recommendation_priority",
                        "-average_rating",
                        "-review_count",
                        "-created_at"
                    )[:6]
                )

            # ----------------------------------------------
            # STUDENT DASHBOARD DATA
            # ----------------------------------------------

            context.update({

                "is_admin": False,

                "available_skills": Skill.objects.count(),

                "my_skills": Skill.objects.filter(
                    owner=user
                ).count(),

                "incoming": MentorshipRequest.objects.filter(
                    requester=user
                ).count(),

                "pending": MentorshipRequest.objects.filter(
                    requester=user,
                    status="Pending"
                ).count(),

                "accepted": MentorshipRequest.objects.filter(
                    requester=user,
                    status="Accepted"
                ).count(),

                "recent_skills": Skill.objects.select_related(
                    "owner"
                ).order_by("-created_at")[:5],

                "goals": LearningGoal.objects.filter(
                    student=user
                ).order_by("-created_at")[:5],

                "unread_count": Notification.objects.filter(
                    recipient=user,
                    is_read=False
                ).count(),

                "recommended_skills": recommended_skills,

                "learning_interests": profile.skills_to_learn,

            })

        return context


# --------------------------------------------------
# ADMIN STUDENT MANAGEMENT
# --------------------------------------------------

class AdminStudentsView(
    SessionStudentRequiredMixin,
    AdminOnlyMixin,
    ListView
):

    model = StudentProfile
    template_name = "admin/student.html"
    context_object_name = "students"

    def get_queryset(self):

        queryset = StudentProfile.objects.select_related(
            "user"
        ).exclude(
            user__username=ADMIN_USERNAME
        ).order_by("user__username")

        query = self.request.GET.get("q", "").strip()

        if query:

            queryset = queryset.filter(
                Q(user__username__icontains=query) |
                Q(user__first_name__icontains=query) |
                Q(user__last_name__icontains=query) |
                Q(user__email__icontains=query) |
                Q(department__icontains=query)
            )

        return queryset

    def get_context_data(self, **kwargs):

        context = super().get_context_data(**kwargs)

        context["search_query"] = self.request.GET.get("q", "")
        context["total_students"] = self.get_queryset().count()

        return context



# --------------------------------------------------
# ADMIN VIEW STUDENT PROFILE AND ACTIVITY
# --------------------------------------------------

class AdminStudentDetailView(
    SessionStudentRequiredMixin,
    AdminOnlyMixin,
    DetailView
):
    model = StudentProfile
    template_name = "admin/student_detail.html"
    context_object_name = "student"

    def get_queryset(self):
        return StudentProfile.objects.select_related(
            "user"
        ).exclude(
            user__username=ADMIN_USERNAME
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        student_user = self.object.user

        # ------------------------------------------
        # STUDENT SKILLS
        # ------------------------------------------
        skills = Skill.objects.filter(
            owner=student_user
        ).order_by("-created_at")

        context["student_skills"] = skills
        context["student_skills_count"] = skills.count()

        # ------------------------------------------
        # MENTORSHIP REQUESTS
        # ------------------------------------------
        requests = MentorshipRequest.objects.filter(
            requester=student_user
        ).select_related(
            "mentor",
            "skill"
        ).order_by("-created_at")

        context["student_requests"] = requests

        context["total_requests_count"] = requests.count()

        context["accepted_requests_count"] = requests.filter(
            status__iexact="Accepted"
        ).count()

        context["pending_requests_count"] = requests.filter(
            status__iexact="Pending"
        ).count()

        context["rejected_requests_count"] = requests.filter(
            status__iexact="Rejected"
        ).count()

        # ------------------------------------------
        # LEARNING GOALS
        # ------------------------------------------
        goals = LearningGoal.objects.filter(
            student=student_user
        ).order_by("-created_at")

        context["student_goals"] = goals
        context["total_goals_count"] = goals.count()

        context["completed_goals_count"] = goals.filter(
            status__iexact="Completed"
        ).count()

        # ------------------------------------------
        # DEBUG OUTPUT
        # ------------------------------------------
        print("\n========== STUDENT DETAIL DEBUG ==========")
        print("STUDENT:", student_user.username)
        print("SKILLS:", context["student_skills_count"])
        print("TOTAL REQUESTS:", context["total_requests_count"])
        print("ACCEPTED:", context["accepted_requests_count"])
        print("PENDING:", context["pending_requests_count"])
        print("REJECTED:", context["rejected_requests_count"])
        print("TOTAL GOALS:", context["total_goals_count"])
        print("COMPLETED GOALS:", context["completed_goals_count"])
        print("==========================================\n")

        return context

# --------------------------------------------------
# PROFILE
# --------------------------------------------------

class ProfileView(
    SessionStudentRequiredMixin,
    View
):

    def get(self, request):

        profile, created = StudentProfile.objects.get_or_create(
            user=request.user
        )

        form = ProfileForm(
            instance=profile
        )

        return render(
            request,
            "profile.html",
            {
                "form": form,
                "profile": profile
            }
        )

    def post(self, request):

        profile, created = StudentProfile.objects.get_or_create(
            user=request.user
        )

        form = ProfileForm(
            request.POST,
            request.FILES,
            instance=profile
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "Profile updated successfully!"
            )

            return redirect("profile")

        return render(
            request,
            "profile.html",
            {
                "form": form,
                "profile": profile
            }
        )


# --------------------------------------------------
# EXPLORE SKILLS
# Search, filters, pagination and rating analytics
# --------------------------------------------------

class ExploreSkillsView(SessionStudentRequiredMixin, ListView):

    model = Skill
    template_name = "skills/explore.html"
    context_object_name = "skills"
    paginate_by = 6

    def get_queryset(self):

        queryset = Skill.objects.annotate(
            clean_title=Trim("title"),
            average_rating=Avg("reviews__rating"),
            review_count=Count("reviews", distinct=True)
        ).exclude(clean_title="")

        # Search by skill name or description
        search_query = self.request.GET.get("q", "").strip()

        if search_query:

            queryset = queryset.filter(
                Q(title__icontains=search_query) |
                Q(description__icontains=search_query)
            )

        # Filter by category
        category = self.request.GET.get("category", "").strip()

        if category:

            queryset = queryset.filter(
                category=category
            )

        # Filter by difficulty level
        level = self.request.GET.get("level", "").strip()

        valid_levels = [
            "Beginner",
            "Intermediate",
            "Advanced"
        ]

        if level in valid_levels:

            queryset = queryset.filter(
                skill_level=level
            )

        # Sort skills
        sort_by = self.request.GET.get("sort", "newest")

        if sort_by == "oldest":

            queryset = queryset.order_by("created_at")

        elif sort_by == "name":

            queryset = queryset.order_by("title")

        else:

            sort_by = "newest"
            queryset = queryset.order_by("-created_at")

        return queryset.select_related("owner")

    def get_context_data(self, **kwargs):

        context = super().get_context_data(**kwargs)

        context["search_query"] = self.request.GET.get(
            "q",
            ""
        ).strip()

        context["categories"] = (
            Skill.objects
            .exclude(category__isnull=True)
            .exclude(category__exact="")
            .values_list("category", flat=True)
            .distinct()
            .order_by("category")
        )

        context["selected_category"] = self.request.GET.get(
            "category",
            ""
        )

        context["selected_level"] = self.request.GET.get(
            "level",
            ""
        )

        context["selected_sort"] = self.request.GET.get(
            "sort",
            "newest"
        )

        return context


# --------------------------------------------------
# SKILL LIST
# --------------------------------------------------

class SkillListView(
    SessionStudentRequiredMixin,
    ListView
):

    model = Skill
    template_name = "skills/skill_list.html"
    context_object_name = "skills"

    def get_queryset(self):

        queryset = Skill.objects.select_related(
            "owner"
        ).order_by("-created_at")

        query = self.request.GET.get("q", "")
        category = self.request.GET.get("category", "")

        if query:

            queryset = queryset.filter(
                Q(title__icontains=query) |
                Q(description__icontains=query) |
                Q(category__icontains=query)
            )

        if category:

            queryset = queryset.filter(
                category__iexact=category
            )

        return queryset


# --------------------------------------------------
# MY SKILLS
# Only Admin can manage skill listings.
# --------------------------------------------------

class MySkillListView(
    SessionStudentRequiredMixin,
    ListView
):

    model = Skill
    template_name = "skills/my_skills.html"
    context_object_name = "skills"

    def get_queryset(self):

        if self.request.user.username == ADMIN_USERNAME:

            return Skill.objects.filter(
                owner=self.request.user
            ).order_by("-created_at")

        return Skill.objects.none()


# --------------------------------------------------
# SKILL DETAILS WITH RATING ANALYTICS
# --------------------------------------------------

class SkillDetailView(
    SessionStudentRequiredMixin,
    DetailView
):

    model = Skill
    template_name = "skills/skill_detail.html"
    context_object_name = "skill"

    def get_context_data(self, **kwargs):

        context = super().get_context_data(**kwargs)

        skill = self.object
        user = self.request.user

        reviews = skill.reviews.select_related(
            "reviewer"
        ).order_by("-created_at")

        stats = reviews.aggregate(
            average=Avg("rating"),
            total=Count("id")
        )

        average_rating = stats["average"] or 0
        total_reviews = stats["total"]

        rating_data = reviews.values(
            "rating"
        ).annotate(
            count=Count("id")
        )

        rating_lookup = {
            item["rating"]: item["count"]
            for item in rating_data
        }

        rating_distribution = []

        for rating in range(5, 0, -1):

            count = rating_lookup.get(rating, 0)

            percentage = (
                round((count / total_reviews) * 100)
                if total_reviews > 0 else 0
            )

            rating_distribution.append({
                "rating": rating,
                "count": count,
                "percentage": percentage,
            })

        rounded_rating = round(average_rating)

        context["reviews"] = reviews
        context["average_rating"] = average_rating
        context["total_reviews"] = total_reviews
        context["filled_stars"] = "★" * rounded_rating
        context["empty_stars"] = "☆" * (5 - rounded_rating)
        context["rating_distribution"] = rating_distribution

        has_accepted_request = MentorshipRequest.objects.filter(
            requester=user,
            skill=skill,
            status="Accepted"
        ).exists()

        already_reviewed = SkillReview.objects.filter(
            reviewer=user,
            skill=skill
        ).exists()

        context["can_review"] = (
            has_accepted_request
            and not already_reviewed
            and skill.owner_id != user.pk
        )
        # Check whether the current student saved this skill
        context["is_saved"] = SavedSkill.objects.filter(
            student=user,
            skill=skill
        ).exists()
        return context


# --------------------------------------------------
# ADD SKILL - ADMIN ONLY
# --------------------------------------------------

class SkillCreateView(
    SessionStudentRequiredMixin,
    AdminOnlyMixin,
    CreateView
):

    model = Skill
    form_class = SkillForm
    template_name = "form.html"
    success_url = reverse_lazy("my_skills")

    def form_valid(self, form):

        form.instance.owner = self.request.user

        messages.success(
            self.request,
            "Skill added successfully!"
        )

        return super().form_valid(form)


# --------------------------------------------------
# EDIT SKILL - ADMIN ONLY
# --------------------------------------------------

class SkillUpdateView(
    SessionStudentRequiredMixin,
    AdminOnlyMixin,
    UpdateView
):

    model = Skill
    form_class = SkillForm
    template_name = "form.html"
    success_url = reverse_lazy("my_skills")

    def get_queryset(self):

        return Skill.objects.filter(
            owner=self.request.user
        )

    def form_valid(self, form):

        messages.success(
            self.request,
            "Skill updated successfully!"
        )

        return super().form_valid(form)


# --------------------------------------------------
# DELETE SKILL - ADMIN ONLY
# --------------------------------------------------

class SkillDeleteView(
    SessionStudentRequiredMixin,
    AdminOnlyMixin,
    DeleteView
):

    model = Skill
    template_name = "confirm_delete.html"
    success_url = reverse_lazy("my_skills")

    def get_queryset(self):

        return Skill.objects.filter(
            owner=self.request.user
        )

    def form_valid(self, form):

        messages.success(
            self.request,
            "Skill deleted successfully!"
        )

        return super().form_valid(form)


# --------------------------------------------------
# MENTORSHIP REQUEST
# Students can request skills from Explore Skills.
# --------------------------------------------------

class MentorshipCreateView(
    SessionStudentRequiredMixin,
    CreateView
):

    model = MentorshipRequest
    form_class = MentorshipRequestForm
    template_name = "form.html"

    def dispatch(self, request, *args, **kwargs):

        student = get_session_user(request)

        if student is None:

            messages.error(
                request,
                "Please log in before sending a mentorship request."
            )

            return redirect("login")

        request.user = student

        self.skill = get_object_or_404(
            Skill,
            pk=kwargs["skill_id"]
        )

        # Prevent requesting your own skill.
        if self.skill.owner_id == student.pk:

            messages.error(
                request,
                "You cannot request your own skill."
            )

            return redirect(
                "skill_detail",
                pk=self.skill.pk
            )

        # Prevent duplicate active requests.
        existing = MentorshipRequest.objects.filter(
            requester=student,
            skill=self.skill,
            status__in=["Pending", "Accepted"]
        ).exists()

        if existing:

            messages.info(
                request,
                "You already have an active request for this skill."
            )

            return redirect("requests")

        return super().dispatch(
            request,
            *args,
            **kwargs
        )

    def form_valid(self, form):

        form.instance.requester = self.request.user
        form.instance.mentor = self.skill.owner
        form.instance.skill = self.skill

        response = super().form_valid(form)

        notification = Notification.objects.create(
            recipient=self.skill.owner,
            message=(
                f"{self.request.user.username} requested "
                f"mentorship for {self.skill.title}."
            )
        )
        send_realtime_notification(notification)

        messages.success(
            self.request,
            "Mentorship request sent successfully!"
        )

        return response

    def get_success_url(self):

        return reverse_lazy("requests")


# --------------------------------------------------
# REQUEST LIST
# Admin sees incoming requests.
# Students see their outgoing requests.
# --------------------------------------------------

class RequestListView(
    SessionStudentRequiredMixin,
    TemplateView
):

    template_name = "requests.html"

    def get_context_data(self, **kwargs):

        context = super().get_context_data(**kwargs)

        user = self.request.user

        context["incoming_requests"] = (
            MentorshipRequest.objects.filter(
                mentor=user
            ).select_related(
                "requester",
                "skill"
            ).order_by("-created_at")
        )

        context["outgoing_requests"] = (
            MentorshipRequest.objects.filter(
                requester=user
            ).select_related(
                "mentor",
                "skill"
            ).order_by("-created_at")
        )

        return context


# --------------------------------------------------
# ACCEPT / REJECT / CANCEL REQUEST
# --------------------------------------------------

class RequestActionView(
    SessionStudentRequiredMixin,
    View
):

    def post(self, request, pk, action):

        obj = get_object_or_404(
            MentorshipRequest,
            pk=pk
        )

        allowed = (

            action in ["accept", "reject"]
            and obj.mentor_id == request.user.pk

        ) or (

            action == "cancel"
            and obj.requester_id == request.user.pk

        )

        if allowed and obj.status == "Pending":

            obj.status = {
                "accept": "Accepted",
                "reject": "Rejected",
                "cancel": "Cancelled"
            }[action]

            obj.save(
                update_fields=["status"]
            )

            target = (
                obj.requester
                if request.user.pk == obj.mentor_id
                else obj.mentor
            )

            notification = Notification.objects.create(
                recipient=target,
                message=(
                    f"Your request for {obj.skill.title} "
                    f"was {obj.status.lower()}."
                )
            )
            send_realtime_notification(notification)

            messages.success(
                request,
                f"Request {obj.status.lower()}."
            )

        else:

            messages.error(
                request,
                "You are not allowed to perform this action."
            )

        return redirect("requests")


# --------------------------------------------------
# LEARNING GOALS
# --------------------------------------------------

class LearningGoalListView(
    SessionStudentRequiredMixin,
    ListView
):

    model = LearningGoal
    template_name = "learning/goals.html"
    context_object_name = "goals"

    def get_queryset(self):

        return LearningGoal.objects.filter(
            student=self.request.user
        ).order_by("-created_at")


# --------------------------------------------------
# ADD LEARNING GOAL
# --------------------------------------------------

class LearningGoalCreateView(
    SessionStudentRequiredMixin,
    CreateView
):

    model = LearningGoal
    form_class = LearningGoalForm
    template_name = "form.html"
    success_url = reverse_lazy("goals")

    def form_valid(self, form):

        form.instance.student = self.request.user

        messages.success(
            self.request,
            "Learning goal added successfully!"
        )

        return super().form_valid(form)


# --------------------------------------------------
# EDIT LEARNING GOAL
# --------------------------------------------------

class LearningGoalUpdateView(
    SessionStudentRequiredMixin,
    UpdateView
):

    model = LearningGoal
    form_class = LearningGoalForm
    template_name = "form.html"
    success_url = reverse_lazy("goals")

    def get_queryset(self):

        return LearningGoal.objects.filter(
            student=self.request.user
        )


# --------------------------------------------------
# NOTIFICATIONS
# --------------------------------------------------

class NotificationListView(
    SessionStudentRequiredMixin,
    ListView
):

    model = Notification
    template_name = "notifications.html"
    context_object_name = "notifications"

    def get_queryset(self):

        return Notification.objects.filter(
            recipient=self.request.user
        ).order_by("-created_at")

    def post(self, request, *args, **kwargs):

        Notification.objects.filter(
            recipient=request.user
        ).update(
            is_read=True
        )

        return redirect("notifications")


# --------------------------------------------------
# REVIEWS
# --------------------------------------------------

class ReviewCreateView(
    SessionStudentRequiredMixin,
    CreateView
):

    model = SkillReview
    form_class = SkillReviewForm
    template_name = "reviews/review_form.html"

    def get_skill(self):

        return get_object_or_404(
            Skill,
            pk=self.kwargs["skill_id"]
        )

    # Check whether the student is allowed to review
    def check_review_permission(self):

        self.skill = self.get_skill()

        has_accepted_request = MentorshipRequest.objects.filter(
            requester=self.request.user,
            skill=self.skill,
            status="Accepted"
        ).exists()

        already_reviewed = SkillReview.objects.filter(
            reviewer=self.request.user,
            skill=self.skill
        ).exists()

        is_own_skill = (
            self.skill.owner_id == self.request.user.pk
        )

        if (
            not has_accepted_request
            or already_reviewed
            or is_own_skill
        ):

            messages.error(
                self.request,
                "You cannot submit a review for this skill."
            )

            return False

        return True

    # Display review form
    def get(self, request, *args, **kwargs):

        if not self.check_review_permission():

            return redirect(
                "skill_detail",
                pk=self.skill.pk
            )

        return super().get(request, *args, **kwargs)

    # Process submitted review
    def post(self, request, *args, **kwargs):

        if not self.check_review_permission():

            return redirect(
                "skill_detail",
                pk=self.skill.pk
            )

        return super().post(request, *args, **kwargs)

    # Send skill information to template
    def get_context_data(self, **kwargs):

        context = super().get_context_data(**kwargs)

        context["skill"] = self.skill

        return context

    # Save review
    def form_valid(self, form):

        form.instance.reviewer = self.request.user
        form.instance.skill = self.skill

        messages.success(
            self.request,
            "Your review was submitted successfully!"
        )

        return super().form_valid(form)

    # Redirect after successful review
    def get_success_url(self):

        return reverse(
            "skill_detail",
            kwargs={"pk": self.object.skill_id}
        )

class SaveSkillView(SessionStudentRequiredMixin, View):

    def post(self, request, skill_id):
        skill = get_object_or_404(Skill, pk=skill_id)

        saved_skill = SavedSkill.objects.filter(
            student=request.user,
            skill=skill
        )

        if saved_skill.exists():
            saved_skill.delete()
            messages.success(request, "Skill removed from saved skills.")
        else:
            SavedSkill.objects.create(
                student=request.user,
                skill=skill
            )
            messages.success(request, "Skill saved successfully!")

        return redirect("skill_detail", pk=skill.pk)


class SavedSkillsView(SessionStudentRequiredMixin, ListView):

    model = SavedSkill
    template_name = "skills/saved_skills.html"
    context_object_name = "saved_skills"

    def get_queryset(self):
        return SavedSkill.objects.filter(
            student=self.request.user
        ).select_related(
            "skill",
            "skill__owner"
        )
# --------------------------------------------------
# MARK INDIVIDUAL NOTIFICATION AS READ
# --------------------------------------------------

class NotificationMarkReadView(
    SessionStudentRequiredMixin,
    View
):

    def post(self, request, pk):

        notification = get_object_or_404(
            Notification,
            pk=pk,
            recipient=request.user
        )

        notification.is_read = True
        notification.save(update_fields=["is_read"])

        messages.success(
            request,
            "Notification marked as read."
        )

        return redirect("notifications")
    
# ==================================================
# SKILLBRIDGE CHAT SYSTEM
# ==================================================


class ChatInboxView(SessionStudentRequiredMixin, TemplateView):
    template_name = "chat/inbox.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        if self.request.user.username == ADMIN_USERNAME:
            context["is_admin"] = True

            students = User.objects.filter(
                is_active=True,
                is_staff=False,
                is_superuser=False
            ).exclude(
                username=ADMIN_USERNAME
            ).order_by("username")

            for student in students:
                student.unread_count = ChatMessage.objects.filter(
                    sender=student,
                    receiver=self.request.user,
                    is_read=False
                ).count()

                student.last_message = ChatMessage.objects.filter(
                    Q(sender=student, receiver=self.request.user) |
                    Q(sender=self.request.user, receiver=student)
                ).order_by("-created_at").first()

            context["students"] = students

        else:
            context["is_admin"] = False

            admin_user = User.objects.filter(
                username=ADMIN_USERNAME,
                is_active=True
            ).first()

            context["admin_user"] = admin_user

            if admin_user:
                context["admin_unread_count"] = ChatMessage.objects.filter(
                    sender=admin_user,
                    receiver=self.request.user,
                    is_read=False
                ).count()

                context["admin_last_message"] = ChatMessage.objects.filter(
                    Q(sender=admin_user, receiver=self.request.user) |
                    Q(sender=self.request.user, receiver=admin_user)
                ).order_by("-created_at").first()
            else:
                context["admin_unread_count"] = 0
                context["admin_last_message"] = None

        return context



class ChatRoomView(SessionStudentRequiredMixin, View):

    template_name = "chat/room.html"

    def get_chat_user(self, request, user_id):

        if request.user.username == ADMIN_USERNAME:

            return get_object_or_404(
                User,
                pk=user_id,
                is_active=True
            )

        admin_user = get_object_or_404(
            User,
            username=ADMIN_USERNAME,
            is_active=True
        )

        if user_id != admin_user.pk:
            return None

        return admin_user

    def get(self, request, user_id):

        chat_user = self.get_chat_user(request, user_id)

        if chat_user is None:
            messages.error(
                request,
                "You cannot access this conversation."
            )
            return redirect("chat_inbox")

        conversation = ChatMessage.objects.filter(
            Q(sender=request.user, receiver=chat_user) |
            Q(sender=chat_user, receiver=request.user)
        ).select_related(
            "sender",
            "receiver"
        ).order_by("created_at")

        # Find unread messages sent to the current user
        unread_messages = ChatMessage.objects.filter(
            sender=chat_user,
            receiver=request.user,
            is_read=False
        )

        # Store message IDs before updating
        read_message_ids = list(
            unread_messages.values_list("id", flat=True)
        )

        # Mark messages as read
        unread_messages.update(is_read=True)

        # Send real-time read receipt to sender
        if read_message_ids:

            from .consumers import send_realtime_read_receipt

            send_realtime_read_receipt(
                reader_id=request.user.id,
                sender_id=chat_user.id,
                message_ids=read_message_ids
            )

        return render(
            request,
            self.template_name,
            {
                "chat_user": chat_user,
                "chat_messages": conversation,
            }
        )

    def post(self, request, user_id):

        chat_user = self.get_chat_user(request, user_id)

        if chat_user is None:
            messages.error(
                request,
                "You cannot access this conversation."
            )
            return redirect("chat_inbox")

        message_text = request.POST.get(
            "message",
            ""
        ).strip()

        if not message_text:
            messages.error(request, "Please enter a message.")

        elif len(message_text) > 5000:
            messages.error(
                request,
                "Message cannot exceed 5000 characters."
            )

        else:

            chat_message = ChatMessage.objects.create(
                sender=request.user,
                receiver=chat_user,
                message=message_text
            )

            from .consumers import send_realtime_chat_message

            send_realtime_chat_message(chat_message)

        return redirect(
            "chat_room",
            user_id=chat_user.pk
        )
