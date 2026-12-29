# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ghanima.controller import Controller  # noqa: E402
from ghanima.server import AppServer, RequestHandler  # noqa: E402
from ghanima.store import Store  # noqa: E402
from tests.test_store import make_offer, make_scan  # noqa: E402

TOKEN = "test-token-123"


class ServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix=".tmp-server-", dir=PROJECT_ROOT / "tests")
        self.store = Store(self._tmp.name)
        self.scans = [make_scan([make_offer("1", "epic"), make_offer("2", "steam")])]
        self.opened: list[str] = []
        controller = Controller(
            self.store,
            fetcher=lambda: self.scans.pop(0) if self.scans else make_scan([]),
            opener=self._record,
            block_external=True,
            current_version="2.4.0",
            release_fetcher=lambda: {
                "tag": "v9.9.9",
                "name": "Ghanima 9.9.9",
                "url": "https://github.com/mustafa-alnafaai/ghanima/releases/tag/v9.9.9",
                "published_at": "2027-01-01T00:00:00Z",
            },
        )
        self.server = AppServer(
            ("127.0.0.1", 0),
            RequestHandler,
            controller=controller,
            static_dir=PROJECT_ROOT / "web",
            favicon_path=PROJECT_ROOT / "assets" / "icon.ico",
            token=TOKEN,
            version="test",
            idle_timeout=3600,
            first_client_timeout=3600,
        )
        self.port = int(self.server.server_address[1])
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=3)
        self.server.server_close()
        self._tmp.cleanup()

    def _record(self, url: str) -> bool:
        self.opened.append(url)
        return True

    def request(
        self,
        method: str,
        path: str,
        *,
        body=None,
        raw_body: bytes | None = None,
        token: str | None = TOKEN,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=8)
        request_headers = dict(headers or {})
        if token is not None:
            request_headers["X-App-Token"] = token
        payload = raw_body
        if payload is None and body is not None:
            payload = json.dumps(body).encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        connection.request(method, path, body=payload, headers=request_headers)
        response = connection.getresponse()
        data = response.read()
        response_headers = {key.lower(): value for key, value in response.getheaders()}
        connection.close()
        return response.status, response_headers, data

    def json_request(self, method: str, path: str, **kwargs):
        status, headers, data = self.request(method, path, **kwargs)
        return status, json.loads(data.decode("utf-8"))

    def test_index_is_injected_and_static_files_are_served(self) -> None:
        status, headers, data = self.request("GET", "/", token=None)
        self.assertEqual(status, 200)
        html = data.decode("utf-8")
        self.assertIn("Ghanima", html)
        self.assertIn('content="' + TOKEN + '"', html)
        self.assertIn("default-src 'self'", headers.get("content-security-policy", ""))
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        status, headers, data = self.request("GET", "/static/app.js", token=None)
        self.assertEqual(status, 200)
        self.assertIn("text/javascript", headers.get("content-type", ""))
        self.assertIn(b"bootApp", data)
        status, headers, data = self.request("GET", "/favicon.ico", token=None)
        self.assertEqual(status, 200)
        self.assertTrue(data.startswith(b"\x00\x00\x01\x00"))
        status, headers, data = self.request("GET", "/engine-host.html", token=None)
        self.assertEqual(status, 200)
        self.assertIn("Ghanima Engine Host", data.decode("utf-8"))
        self.assertIn("gh-bridge-token", data.decode("utf-8"))

    def test_static_path_traversal_is_blocked(self) -> None:
        for path in (
            "/static/%2e%2e%2fapp.py",
            "/static/..%5capp.py",
            "/static/%2e%2e/%2e%2e/app.py",
        ):
            status, payload = self.json_request("GET", path, token=None)
            self.assertEqual(status, 404, path)

    def test_api_requires_valid_token(self) -> None:
        status, payload = self.json_request("GET", "/api/state", token=None)
        self.assertEqual(status, 401)
        self.assertFalse(payload["ok"])
        status, payload = self.json_request("GET", "/api/state", token="wrong")
        self.assertEqual(status, 401)
        status, payload = self.json_request("POST", "/api/heartbeat", body={}, token="wrong")
        self.assertEqual(status, 401)
        status, payload = self.json_request("GET", "/api/state", body=None)
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["state"]["offers"], [])
        status, payload = self.json_request("GET", "/api/ping", body=None)
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": True, "app": "Ghanima", "version": "test"})

    def test_refresh_claim_open_settings_flow(self) -> None:
        status, payload = self.json_request("POST", "/api/refresh", body=None)
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["new_count"], 2)
        self.assertEqual(len(payload["state"]["offers"]), 2)
        self.assertIsNotNone(payload["state"]["last_scan"])

        status, payload = self.json_request("POST", "/api/claim", body={"id": "epic:1", "claimed": True})
        self.assertEqual(status, 200)
        claimed = next(item for item in payload["state"]["offers"] if item["id"] == "epic:1")
        self.assertTrue(claimed["claimed"])
        self.assertEqual(claimed["status"], "claimed")
        status, payload = self.json_request("POST", "/api/claim", body={"id": "epic:missing", "claimed": True})
        self.assertEqual(status, 404)
        status, payload = self.json_request("POST", "/api/claim", body={"id": "epic:1", "claimed": "yes"})
        self.assertEqual(status, 400)

        status, payload = self.json_request("POST", "/api/open", body={"id": "epic:1"})
        self.assertEqual(status, 200)
        opened = next(item for item in payload["state"]["offers"] if item["id"] == "epic:1")
        self.assertIsNotNone(opened["opened_at"])
        self.assertEqual(payload["opened_id"], "epic:1")

        status, payload = self.json_request("POST", "/api/open-all", body={})
        self.assertEqual(status, 200)
        self.assertEqual(payload["opened_count"], 1)
        self.assertEqual(payload["opened_ids"], ["steam:2"])
        self.assertEqual(self.opened, [])

        status, payload = self.json_request(
            "POST", "/api/settings", body={"settings": {"auto_refresh_minutes": 15, "auto_open_new": False}}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["state"]["settings"]["auto_refresh_minutes"], 15)
        status, payload = self.json_request("POST", "/api/settings", body={"settings": {"auto_refresh_minutes": 5}})
        self.assertEqual(status, 400)

        status, payload = self.json_request("POST", "/api/heartbeat", body={})
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": True})

        saved = json.loads(self.store.path.read_text(encoding="utf-8"))
        self.assertTrue(saved["library"]["epic:1"]["claimed"])
        self.assertEqual(saved["settings"]["auto_refresh_minutes"], 15)

    def test_invalid_requests_return_clean_errors(self) -> None:
        status, payload = self.json_request("POST", "/api/refresh", raw_body=b"{broken")
        self.assertEqual(status, 400)
        self.assertFalse(payload["ok"])
        status, payload = self.json_request("POST", "/api/unknown", body={})
        self.assertEqual(status, 404)
        status, payload = self.json_request("POST", "/api/claim", body={"id": "x", "claimed": True})
        self.assertEqual(status, 404)
        self.assertGreater(self.server.saw_client, 0)

    def test_capability_update_diagnostics_endpoints(self) -> None:
        status, payload = self.json_request("POST", "/api/refresh", body=None)
        self.assertEqual(status, 200)
        self.assertEqual(payload["new_count"], 2)
        status, payload = self.json_request(
            "POST",
            "/api/engine-capabilities",
            body={
                "platform": "steam",
                "links": ["https://store.steampowered.com/app/2/"],
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["count"], 1)
        offers = {item["id"]: item for item in payload["state"]["offers"]}
        self.assertTrue(offers["steam:2"]["claimable"])
        self.assertIsNone(offers["epic:1"]["claimable"])

        status, payload = self.json_request(
            "POST", "/api/engine-capabilities", body={"platform": "steam", "links": ["x" * 1001]}
        )
        self.assertEqual(status, 400)

        status, payload = self.json_request("POST", "/api/update-check", body={"force": True})
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["update_available"])
        self.assertEqual(payload["latest_version"], "9.9.9")
        self.assertEqual(payload["current_version"], "2.4.0")
        status, payload = self.json_request("POST", "/api/update-check", body={"force": "yes"})
        self.assertEqual(status, 400)

        status, payload = self.json_request("GET", "/api/diagnostics", body=None)
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        report = payload["report"]
        self.assertEqual(report["app"]["version"], "2.4.0")
        self.assertEqual(report["state"]["offers_total"], 2)
        blob = json.dumps(report, ensure_ascii=False)
        self.assertNotIn("Game 1", blob)
        self.assertNotIn("Game 2", blob)
        self.assertNotIn(str(self.store.data_dir), blob)
        self.assertNotIn(TOKEN, blob)
        status, payload = self.json_request("GET", "/api/diagnostics", token=None)
        self.assertEqual(status, 401)

    def test_background_and_session_endpoints(self) -> None:
        class FakeBackground:
            enabled = True
            keep_alive = staticmethod(lambda: True)

            def __init__(self):
                self.hidden = 0
                self.resets = 0
                self.settings = []

            def hide_ui(self):
                self.hidden += 1
                return True

            def reset_sessions_async(self):
                self.resets += 1
                return True

            def set_enabled(self, enabled):
                self.settings.append(enabled)

        fake = FakeBackground()
        self.server.background = fake
        status, payload = self.json_request("POST", "/api/background/hide", body={})
        self.assertEqual(status, 200)
        self.assertTrue(payload["hidden"])
        self.assertEqual(fake.hidden, 1)
        status, payload = self.json_request("POST", "/api/sessions/clear", body={"confirm": False})
        self.assertEqual(status, 400)
        status, payload = self.json_request("POST", "/api/sessions/clear", body={"confirm": True})
        self.assertEqual(status, 200)
        self.assertTrue(payload["scheduled"])
        self.assertEqual(fake.resets, 1)
        status, payload = self.json_request(
            "POST", "/api/settings", body={"settings": {"background_mode": False}}
        )
        self.assertEqual(status, 200)
        self.assertFalse(payload["state"]["settings"]["background_mode"])
        self.assertEqual(fake.settings, [False])


if __name__ == "__main__":
    unittest.main()
