from allauth.account.adapter import DefaultAccountAdapter


class NoPublicSignupAccountAdapter(DefaultAccountAdapter):
    """Deaktiviert lokale Selbstregistrierung – Konten entstehen nur über VoidAuth SSO."""

    def is_open_for_signup(self, request):
        if request and (
            (
                request.resolver_match
                and request.resolver_match.url_name
                and request.resolver_match.url_name.startswith("socialaccount_")
            )
            or (hasattr(request, "session") and "socialaccount_sociallogin" in request.session)
        ):
            return True
        return False
