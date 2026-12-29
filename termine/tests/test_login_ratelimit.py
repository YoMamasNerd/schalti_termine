"""Tests für das Login-Rate-Limit in SSOLoginView."""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class LoginRateLimitTest(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user(username="rl_user", password="correct-password")
        User.objects.create_user(username="other_user", password="other-password")

    def test_login_rate_limits_after_5_failures(self):
        url = reverse("termine:login")
        for _ in range(5):
            resp = self.client.post(url, {"username": "rl_user", "password": "wrong"})
            self.assertEqual(resp.status_code, 200)

        blocked = self.client.post(url, {"username": "rl_user", "password": "correct-password"})
        self.assertEqual(blocked.status_code, 429)

        other = self.client.post(url, {"username": "other_user", "password": "other-password"})
        self.assertEqual(other.status_code, 302)
