from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts import passcode

HASH = passcode.make_hash("test-pass-123")


@override_settings(OWNER_PASSCODE_HASH=HASH)
class PasscodeLogin(TestCase):
    def test_wrong_and_empty_passcode_rejected(self):
        c = APIClient()
        self.assertEqual(c.post("/api/auth/login/", {"passcode": "nope"}, format="json").status_code, 401)
        self.assertEqual(c.post("/api/auth/login/", {}, format="json").status_code, 401)

    def test_token_unlocks_api_and_garbage_does_not(self):
        c = APIClient()
        r = c.post("/api/auth/login/", {"passcode": "test-pass-123"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.get("/api/accounts-summary/").status_code, 401)
        c.credentials(HTTP_AUTHORIZATION="Bearer garbage")
        self.assertIn(c.get("/api/accounts-summary/").status_code, (401, 403))
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['token']}")
        self.assertEqual(c.get("/api/accounts-summary/").status_code, 200)

    @override_settings(OWNER_PASSCODE_HASH="")
    def test_unconfigured_fails_closed(self):
        self.assertEqual(APIClient().post("/api/auth/login/", {"passcode": ""}, format="json").status_code, 401)
        self.assertFalse(passcode.check_passcode("anything"))

    @override_settings(SESSION_TOKEN_HOURS=-1)
    def test_expired_token_rejected(self):
        self.assertFalse(passcode.verify_token(passcode.issue_token()))
