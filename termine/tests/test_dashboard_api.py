"""Tests für den internen Cockpit-Endpoint /api/dashboard-summary/."""

from __future__ import annotations

import datetime as dt

from django.test import TestCase, override_settings
from django.utils import timezone

from termine.models import Buchung, Fahrlehrer, Termin, Terminart


class DashboardSummaryApiTest(TestCase):
    def setUp(self):
        self.fahrlehrer = Fahrlehrer.objects.create(
            name="Max Mustermann",
            email="max@example.com",
            aktiv=True,
        )
        self.terminart = Terminart.objects.create(
            name="Erstberatung",
            dauer_minuten=60,
            aktiv=True,
        )
        self.jetzt = timezone.now()
        tz = timezone.get_current_timezone()
        heute = timezone.localdate(self.jetzt)
        self.heute_10 = timezone.make_aware(dt.datetime.combine(heute, dt.time(10, 0)), tz)
        self.heute_14 = timezone.make_aware(dt.datetime.combine(heute, dt.time(14, 0)), tz)
        self.morgen_10 = self.heute_10 + dt.timedelta(days=1)

    @override_settings(DASHBOARD_API_KEY="")
    def test_returns_503_when_key_not_configured(self):
        resp = self.client.get("/api/dashboard-summary/")
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["error"], "dashboard_api_not_configured")

    @override_settings(DASHBOARD_API_KEY="secret-key")
    def test_returns_401_for_missing_or_wrong_key(self):
        self.assertEqual(self.client.get("/api/dashboard-summary/").status_code, 401)
        resp = self.client.get(
            "/api/dashboard-summary/",
            HTTP_X_DASHBOARD_KEY="wrong-key",
        )
        self.assertEqual(resp.status_code, 401)

    @override_settings(DASHBOARD_API_KEY="secret-key")
    def test_returns_today_confirmed_and_recent_cancellations(self):
        # Heute bestätigt -> muss enthalten sein
        t_heute_ok = Termin.objects.create(
            fahrlehrer=self.fahrlehrer,
            terminart=self.terminart,
            beginn=self.heute_10,
            ende=self.heute_10 + dt.timedelta(hours=1),
            status=Termin.Status.GEBUCHT,
        )
        Buchung.objects.create(
            termin=t_heute_ok,
            name="Anna Heute",
            email="anna@example.com",
            status=Buchung.Status.BESTAETIGT,
        )

        # Heute nur offen (nicht bestätigt) -> nicht in heute bestätigt
        t_heute_offen = Termin.objects.create(
            fahrlehrer=self.fahrlehrer,
            terminart=self.terminart,
            beginn=self.heute_14,
            ende=self.heute_14 + dt.timedelta(hours=1),
            status=Termin.Status.RESERVIERT,
        )
        Buchung.objects.create(
            termin=t_heute_offen,
            name="Ben Offen",
            email="ben@example.com",
            status=Buchung.Status.OFFEN,
        )

        # Morgen bestätigt -> nicht in today_items
        t_morgen = Termin.objects.create(
            fahrlehrer=self.fahrlehrer,
            terminart=self.terminart,
            beginn=self.morgen_10,
            ende=self.morgen_10 + dt.timedelta(hours=1),
            status=Termin.Status.GEBUCHT,
        )
        Buchung.objects.create(
            termin=t_morgen,
            name="Clara Morgen",
            email="clara@example.com",
            status=Buchung.Status.BESTAETIGT,
        )

        # Stornierung vor 2 Stunden (24h highlight)
        Buchung.objects.create(
            termin=t_heute_ok,
            name="Dana Kurz",
            email="dana@example.com",
            status=Buchung.Status.STORNIERT,
            storniert_am=self.jetzt - dt.timedelta(hours=2),
        )
        # Stornierung vor 3 Tagen (7d, kein highlight)
        Buchung.objects.create(
            termin=t_morgen,
            name="Emil Woche",
            email="emil@example.com",
            status=Buchung.Status.STORNIERT,
            storniert_am=self.jetzt - dt.timedelta(days=3),
        )
        # Stornierung vor 10 Tagen -> ausgeschlossen
        Buchung.objects.create(
            termin=t_morgen,
            name="Frank Alt",
            email="frank@example.com",
            status=Buchung.Status.STORNIERT,
            storniert_am=self.jetzt - dt.timedelta(days=10),
        )

        resp = self.client.get(
            "/api/dashboard-summary/",
            HTTP_X_DASHBOARD_KEY="secret-key",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["app"], "termine")
        self.assertEqual(len(data["today_items"]), 1)
        self.assertEqual(data["today_items"][0]["title"], "Anna Heute")
        self.assertEqual(data["today_items"][0]["time"], "10:00")

        kpis = {k["key"]: k["value"] for k in data["kpis"]}
        self.assertEqual(kpis["heute_termine"], 1)
        self.assertEqual(kpis["stornierungen_24h"], 1)
        self.assertEqual(kpis["stornierungen_7d"], 2)

        sections = {s["key"]: s for s in data["sections"]}
        stornos = sections["stornierungen"]["items"]
        self.assertEqual([s["title"] for s in stornos], ["Dana Kurz", "Emil Woche"])
        self.assertTrue(stornos[0]["highlight"])
        self.assertEqual(stornos[0]["badge"], "24h")
        self.assertFalse(stornos[1]["highlight"])
        self.assertEqual(len(data["alerts"]), 1)
        self.assertEqual(data["alerts"][0]["count"], 1)
