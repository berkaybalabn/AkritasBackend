from drf_spectacular.extensions import OpenApiAuthenticationExtension


class BearerPlayerAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "apps.players.auth.BearerPlayerAuthentication"
    name = "PlayerBearer"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "description": "Guest girişinden dönen session_token"}
