from django.urls import path

from .views import GuestLoginView, MeView

urlpatterns = [
    path("guest/", GuestLoginView.as_view(), name="guest-login"),
    path("me/", MeView.as_view(), name="player-me"),
]
