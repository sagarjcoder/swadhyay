"""The proxy credential supplements, never replaces, learner authentication."""

import os
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main


class ProxyAuthTest(TestCase):
    def test_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(main.proxy_credential())
            os.environ["SECURE_COOKIE"] = "true"
            with self.assertRaises(RuntimeError):
                main.proxy_credential()
            for bad in ("", "weak", "x" * 64):
                os.environ["API_SHARED_SECRET"] = bad
                with self.assertRaises(RuntimeError):
                    main.proxy_credential()
            os.environ["API_SHARED_SECRET"] = "a" * 64
            self.assertEqual(main.proxy_credential(), b"Bearer " + b"a" * 64)

    def setUp(self):
        self.auth = "Bearer " + "b" * 64
        credential = patch.object(main, "PROXY_CREDENTIAL", self.auth.encode())
        credential.start()
        self.addCleanup(credential.stop)
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)

    def test_missing_wrong_and_duplicate_headers(self):
        for values in ([], ["Bearer invalid"], [self.auth, self.auth], ["b" * 64]):
            with self.subTest(count=len(values)):
                response = self.client.get(
                    "/v1/health", headers=[("Authorization", v) for v in values]
                )
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertNotIn(self.auth, response.text)

    def test_only_proxy_can_reach_routes(self):
        endpoint = "/v1/lessons/forces/prediction"
        data = {"language": "en", "answer": "bike"}
        self.assertEqual(self.client.post(endpoint, json=data).status_code, 401)
        self.assertEqual(self.client.get("/docs").status_code, 401)
        self.client.headers["Authorization"] = self.auth
        self.assertEqual(self.client.post(endpoint, json=data).status_code, 200)
        self.assertEqual(self.client.post("/v1/signup", json={}).status_code, 403)
        with patch.object(main.store, "load_user", side_effect=HTTPException(401)) as load:
            self.assertEqual(self.client.get("/v1/me").status_code, 401)
            load.assert_called_once_with("")
