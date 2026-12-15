from django.contrib import admin

from .models import Match, MatchDistrict, MatchTurn

admin.site.register(Match)
admin.site.register(MatchDistrict)
admin.site.register(MatchTurn)
