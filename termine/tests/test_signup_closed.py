"""Tests, dass die lokale Selbstregistrierung deaktiviert ist."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class LocalSignupClosedTest(TestCase):
    def test_post_signup_creates_no_user(self):
        resp = self.client.post(
            reverse("account_signup"),
            {
                "email": "attacker@example.com",
                "username": "attacker",
                "password1": "Str0ng!Pass123",
                "password2": "Str0ng!Pass123",
            },
        )
        self.assertIn(resp.status_code, (200, 403))
        self.assertFalse(User.objects.filter(username="attacker").exists())
