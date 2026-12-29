"""Interner JSON-Endpoint für das zentrale Büro-Cockpit (schema_version: 1)."""

from __future__ import annotations

import datetime as dt
import hmac

from django.conf import settings
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET

from .models import Buchung


def _check_dashboard_key(request) -> JsonResponse | None:
    expected = (getattr(settings, "DASHBOARD_API_KEY", "") or "").strip()
    if not expected:
        return JsonResponse({"error": "dashboard_api_not_configured"}, status=503)
    provided = request.headers.get("X-Dashboard-Key", "")
    if not provided or not hmac.compare_digest(provided, expected):
        return JsonResponse({"error": "unauthorized"}, status=401)
    return None


@require_GET
def dashboard_summary(request):
    auth_error = _check_dashboard_key(request)
    if auth_error is not None:
        return auth_error

    jetzt = timezone.now()
    heute = timezone.localdate(jetzt)
    tz = timezone.get_current_timezone()
    start_heute = timezone.make_aware(dt.datetime.combine(heute, dt.time.min), tz)
    ende_heute = timezone.make_aware(
        dt.datetime.combine(heute + dt.timedelta(days=1), dt.time.min), tz
    )
    vor_24h = jetzt - dt.timedelta(hours=24)
    vor_7d = jetzt - dt.timedelta(days=7)

    heutige_qs = (
        Buchung.objects.select_related("termin", "termin__fahrlehrer", "termin__terminart")
        .filter(
            status=Buchung.Status.BESTAETIGT,
            termin__beginn__gte=start_heute,
            termin__beginn__lt=ende_heute,
        )
        .order_by("termin__beginn")
    )
    heutige = list(heutige_qs)

    stornierungen_base = Buchung.objects.filter(
        status=Buchung.Status.STORNIERT,
        storniert_am__gte=vor_7d,
    )
    stornierungen_7d_count = stornierungen_base.count()
    stornierungen_24h_count = stornierungen_base.filter(storniert_am__gte=vor_24h).count()
    stornierungen = list(
        stornierungen_base.select_related("termin", "termin__fahrlehrer", "termin__terminart")
        .order_by("-storniert_am")[:8]
    )

    today_items = []
    heute_section_items = []
    for buchung in heutige:
        start_lokal = timezone.localtime(buchung.termin.beginn)
        zeit_str = start_lokal.strftime("%H:%M")
        subtitle = f"{buchung.termin.terminart.name} · {buchung.termin.fahrlehrer.name}"
        detail_url = reverse("termine:buchung_detail", args=[buchung.pk])
        today_items.append(
            {
                "time": zeit_str,
                "title": buchung.name,
                "subtitle": subtitle,
                "badge": "Bestätigt",
                "tone": "success",
                "url": detail_url,
            }
        )
        heute_section_items.append(
            {
                "title": buchung.name,
                "subtitle": subtitle,
                "meta": zeit_str,
                "badge": "Heute",
                "tone": "success",
                "highlight": False,
                "url": detail_url,
            }
        )

    storno_items = []
    for buchung in stornierungen:
        is_recent = buchung.storniert_am is not None and buchung.storniert_am >= vor_24h
        termin_lokal = timezone.localtime(buchung.termin.beginn)
        storno_lokal = timezone.localtime(buchung.storniert_am) if buchung.storniert_am else None
        storno_items.append(
            {
                "title": buchung.name,
                "subtitle": (
                    f"{termin_lokal:%d.%m. %H:%M} · "
                    f"{buchung.termin.terminart.name} · {buchung.termin.fahrlehrer.name}"
                ),
                "meta": storno_lokal.strftime("%d.%m. %H:%M") if storno_lokal else "",
                "badge": "24h" if is_recent else (storno_lokal.strftime("%d.%m.") if storno_lokal else "7T"),
                "tone": "warning" if is_recent else "neutral",
                "highlight": is_recent,
                "url": reverse("termine:buchung_detail", args=[buchung.pk]),
            }
        )

    alerts = []
    if stornierungen_24h_count > 0:
        alerts.append(
            {
                "severity": "warning",
                "title": "Stornierungen (24h)",
                "detail": f"{stornierungen_24h_count} in den letzten 24 Std.",
                "count": stornierungen_24h_count,
                "url": reverse("termine:buchungen"),
            }
        )

    return JsonResponse(
        {
            "schema_version": 1,
            "app": "termine",
            "title": "Termine",
            "generated_at": jetzt.isoformat(),
            "app_url": reverse("termine:dashboard"),
            "kpis": [
                {
                    "key": "heute_termine",
                    "label": "Heute bestätigt",
                    "value": len(heutige),
                    "display": str(len(heutige)),
                    "tone": "primary" if heutige else "neutral",
                    "meta": heute.strftime("%d.%m.%Y"),
                },
                {
                    "key": "stornierungen_24h",
                    "label": "Stornos (24h)",
                    "value": stornierungen_24h_count,
                    "display": str(stornierungen_24h_count),
                    "tone": "warning" if stornierungen_24h_count else "neutral",
                    "meta": "",
                },
                {
                    "key": "stornierungen_7d",
                    "label": "Stornos (7 Tage)",
                    "value": stornierungen_7d_count,
                    "display": str(stornierungen_7d_count),
                    "tone": "neutral",
                    "meta": "",
                },
            ],
            "alerts": alerts,
            "today_items": today_items,
            "sections": [
                {
                    "key": "heute_termine",
                    "title": "Heutige bestätigte Termine",
                    "empty_text": "Heute keine bestätigten Termine.",
                    "items": heute_section_items,
                    "more_url": reverse("termine:buchungen"),
                },
                {
                    "key": "stornierungen",
                    "title": "Stornierungen (letzte 7 Tage)",
                    "empty_text": "Keine Stornierungen in den letzten 7 Tagen.",
                    "items": storno_items,
                    "more_url": reverse("termine:buchungen"),
                },
            ],
        }
    )
