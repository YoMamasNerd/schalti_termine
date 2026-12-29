from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.shortcuts import redirect
from django.urls import path, reverse

from . import staff_views, views

app_name = "termine"


def _sso_aktiv() -> bool:
    return bool(
        getattr(settings, "VOIDAUTH_ENABLED", False)
        and getattr(settings, "SOCIALACCOUNT_PROVIDERS", {}).get("openid_connect")
    )


class SSOLoginView(auth_views.LoginView):
    """LoginView, der bei aktivem VoidAuth direkt in den OIDC-Flow umleitet.

    ?sso=0 zeigt das Passwort-Formular — nötig nach Logout (sonst loggt die
    aktive VoidAuth-Session sofort wieder ein) und bei VoidAuth-Ausfall.
    """

    def get(self, request, *args, **kwargs):
        if not request.user.is_authenticated and _sso_aktiv() and request.GET.get("sso") != "0":
            login_url = reverse("openid_connect_login", kwargs={"provider_id": "voidauth"})
            next_url = request.GET.get(self.redirect_field_name)
            if next_url:
                return redirect(f"{login_url}?{urlencode({'next': next_url})}")
            return redirect(login_url)
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        client_ip = (
            forwarded.split(",")[-1].strip()
            if forwarded
            else (request.META.get("REMOTE_ADDR", "") or "unknown")
        )
        username = request.POST.get("username", "").strip().lower()
        ip_key = f"login_ip:{client_ip}"
        fail_key = f"login_fail:{client_ip}:{username}"
        ip_attempts = cache.get(ip_key, 0)
        user_failures = cache.get(fail_key, 0)

        if ip_attempts >= 20 or user_failures >= 5:
            form = self.get_form()
            form.add_error(None, "Zu viele Anmeldeversuche. Bitte in 5 Minuten erneut versuchen.")
            return self.render_to_response(self.get_context_data(form=form), status=429)

        cache.set(ip_key, ip_attempts + 1, timeout=300)
        response = super().post(request, *args, **kwargs)
        if request.user.is_authenticated:
            cache.delete(fail_key)
        else:
            cache.set(fail_key, user_failures + 1, timeout=300)
        return response


class SSOLogoutView(auth_views.LogoutView):
    """Logout mit ?sso=0 am Ziel — sonst wäre der Logout nur ein Reload,

    weil die Login-Seite sofort zurück in den (noch aktiven) OIDC-Flow leitet.
    """

    def get_success_url(self):
        return f"{reverse('termine:login')}?sso=0"

urlpatterns = [
    # --- Öffentliche Buchung ---
    path("", views.startseite, name="start"),
    path("fahrlehrer/<slug:slug>/", views.startseite, name="fahrlehrer"),
    path("buchen/<int:termin_id>/", views.buchen, name="buchen"),
    path("bestaetigen/<str:token>/", views.bestaetigen, name="bestaetigen"),
    path("termin/<str:token>/", views.buchung_ansicht, name="buchung"),
    path("termin/<str:token>/stornieren/", views.buchung_stornieren, name="buchung_stornieren"),
    path("termin/<str:token>/loeschen/", views.buchung_loeschen, name="buchung_loeschen"),
    path("kalender/<str:token>.ics", views.ics_feed, name="ics_feed"),
    path("impressum/", views.impressum, name="impressum"),
    path("datenschutz/", views.datenschutz, name="datenschutz"),
    # Ohne Schrägstrich am Ende: Der Container fragt diese Adresse alle paar
    # Sekunden ab, eine Umleitung wäre dabei nur unnötiger Verkehr.
    path("healthz", views.healthz, name="healthz"),
    # --- Interner Bereich ---
    path(
        "intern/anmelden/",
        SSOLoginView.as_view(template_name="staff/anmelden.html"),
        name="login",
    ),
    path("intern/abmelden/", SSOLogoutView.as_view(), name="logout"),
    path("intern/", staff_views.dashboard, name="dashboard"),
    path("intern/planung/", staff_views.tagesplanung, name="tagesplanung"),
    path("intern/planung/anlegen/", staff_views.termine_anlegen, name="termine_anlegen"),
    path("intern/planung/sperrzeit/", staff_views.sperrzeit_anlegen, name="sperrzeit_anlegen"),
    path("intern/planung/generieren/", staff_views.generieren, name="generieren"),
    path("intern/planung/fsm-sync/", staff_views.fsm_sync_jetzt, name="fsm_sync_jetzt"),
    path("intern/planung/fsm-sync/lazy/", staff_views.fsm_lazy_sync, name="fsm_lazy_sync"),
    path(
        "intern/kollisionen/anlegen/",
        staff_views.kollision_anlegen,
        name="kollision_anlegen",
    ),
    path(
        "intern/kollisionen/ignorieren/",
        staff_views.kollision_ignorieren,
        name="kollision_ignorieren",
    ),
    path(
        "intern/kollisionen/ignorieren/<int:pk>/rueckgangig/",
        staff_views.kollision_ignorier_rueckgangig,
        name="kollision_ignorier_rueckgangig",
    ),
    path("intern/termin/<int:pk>/loeschen/", staff_views.termin_loeschen, name="termin_loeschen"),
    path("intern/buchungen/", staff_views.buchungsliste, name="buchungen"),
    path("intern/historie/", staff_views.historie, name="historie"),
    path("intern/buchungen/<int:pk>/", staff_views.buchung_detail, name="buchung_detail"),
    path(
        "intern/buchungen/<int:pk>/verschieben/",
        staff_views.buchung_verschieben,
        name="buchung_verschieben",
    ),
    path(
        "intern/buchungen/<int:pk>/fahrlehrer-wechseln/",
        staff_views.buchung_fahrlehrer_wechseln,
        name="buchung_fahrlehrer_wechseln",
    ),
    path(
        "intern/buchungen/<int:pk>/wechsel-live-check/",
        staff_views.wechsel_live_check,
        name="wechsel_live_check",
    ),
    path(
        "intern/buchungen/<int:pk>/wieder-einbuchen/",
        staff_views.buchung_wieder_einbuchen,
        name="buchung_wieder_einbuchen",
    ),
    path(
        "intern/buchungen/<int:pk>/stornieren/",
        staff_views.buchung_absagen,
        name="buchung_absagen",
    ),
    path("intern/regeln/", staff_views.regelliste, name="regeln"),
    path("intern/regeln/neu/", staff_views.regel_bearbeiten, name="regel_neu"),
    path("intern/regeln/vorschau/", staff_views.regel_vorschau, name="regel_vorschau"),
    path("intern/regeln/<int:pk>/", staff_views.regel_bearbeiten, name="regel_bearbeiten"),
    path("intern/regeln/<int:pk>/toggle/", staff_views.regel_toggle_aktiv, name="regel_toggle_aktiv"),
    path("intern/regeln/<int:pk>/loeschen/", staff_views.regel_loeschen, name="regel_loeschen"),
    path("intern/terminarten/", staff_views.terminartenliste, name="terminarten"),
    path("intern/terminarten/neu/", staff_views.terminart_bearbeiten, name="terminart_neu"),
    path(
        "intern/terminarten/<int:pk>/",
        staff_views.terminart_bearbeiten,
        name="terminart_bearbeiten",
    ),
    path(
        "intern/terminarten/<int:pk>/loeschen/",
        staff_views.terminart_loeschen,
        name="terminart_loeschen",
    ),
    path("intern/klassen/", staff_views.klassenliste, name="klassen"),
    path("intern/klassen/neu/", staff_views.klasse_bearbeiten, name="klasse_neu"),
    path("intern/klassen/<int:pk>/", staff_views.klasse_bearbeiten, name="klasse_bearbeiten"),
    path("intern/klassen/<int:pk>/loeschen/", staff_views.klasse_loeschen, name="klasse_loeschen"),
    path("intern/einstellungen/", staff_views.einstellungen, name="einstellungen"),
    path(
        "intern/einstellungen/disconnect-sso/",
        staff_views.disconnect_sso,
        name="disconnect_sso",
    ),
    path(
        "intern/einstellungen/kalender-abo/",
        staff_views.feed_token_neu,
        name="feed_token_neu",
    ),
    path(
        "intern/einstellungen/sperrzeit/<int:pk>/loeschen/",
        staff_views.sperrzeit_loeschen,
        name="sperrzeit_loeschen",
    ),
    path("intern/einstellungen/fahrlehrer/neu/", staff_views.fahrlehrer_neu, name="fahrlehrer_neu"),
    path("intern/einstellungen/smtp-test/", staff_views.smtp_test_ajax, name="smtp_test"),
    path("intern/einstellungen/fsm/", staff_views.fsm_einstellungen, name="fsm_einstellungen"),
    path("intern/einstellungen/logs/", staff_views.system_logs, name="system_logs"),
    path("intern/einstellungen/logs/bereinigen/", staff_views.cleanup_logs_action, name="cleanup_logs"),
]

