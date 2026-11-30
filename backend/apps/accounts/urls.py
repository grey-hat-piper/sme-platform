from django.urls import path

from . import health, views

urlpatterns = [path("auth/login/", views.login), path("health/", health.health)]
