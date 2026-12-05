from django.urls import path
from django.views.generic.base import RedirectView
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static



urlpatterns = [
    path(
        "favicon.ico",
        RedirectView.as_view(
            url="/static/images/favicon.png",
            permanent=False
        ),
        name="favicon"
    ),

    # Admin
    path('admin/', admin.site.urls),

    # Core application
    path('', include('core.urls')),

]

# Media files (development only)
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
