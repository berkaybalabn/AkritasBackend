from django.urls import path

from . import views

urlpatterns = [
    path("", views.MatchCreateView.as_view(), name="match-create"),
    path("<str:room_code>/join/", views.MatchJoinView.as_view(), name="match-join"),
    path("<uuid:match_id>/state/", views.MatchStateView.as_view(), name="match-state"),
    path("<uuid:match_id>/leave/", views.MatchLeaveView.as_view(), name="match-leave"),
    path("<uuid:match_id>/turns/start/", views.TurnStartView.as_view(), name="turn-start"),
    path("<uuid:match_id>/turns/<uuid:turn_id>/answer/", views.TurnAnswerView.as_view(), name="turn-answer"),
    path("<uuid:match_id>/joker/", views.JokerView.as_view(), name="joker"),
    path("<uuid:match_id>/abilities/activate/", views.AbilityActivateView.as_view(), name="ability-activate"),
    path("<uuid:match_id>/districts/claim/", views.DistrictClaimView.as_view(), name="district-claim"),
    path("<uuid:match_id>/districts/forfeit/", views.DistrictForfeitView.as_view(), name="district-forfeit"),
]
