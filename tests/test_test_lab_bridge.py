import hashlib
import json
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from src.engine.nxb_package import HEADER
from src.engine.test_lab_bridge import PreviewBridgeServer


TOKEN = "testlab-bridge-token-that-is-at-least-32-chars"


def make_nxb(document):
    payload = json.dumps(
        document, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return HEADER.pack(b"NXB1", 1, len(payload), digest) + payload


def simple_package():
    return make_nxb({
        "format": "NEXORA",
        "schemaVersion": 1,
        "engineContractVersion": 5,
        "entryNodeId": "trigger",
        "nodes": [
            {"id": "trigger", "kind": "trigger.message", "config": {}},
            {"id": "reply", "kind": "message.send_text",
             "config": {"text": "Preview response"}},
            {"id": "end", "kind": "flow.end", "config": {}},
        ],
        "edges": [
            {"from": "trigger", "output": "next", "to": "reply"},
            {"from": "reply", "output": "next", "to": "end"},
        ],
        "layout": [],
    })


def keypad_package():
    return make_nxb({
        "format": "NEXORA",
        "schemaVersion": 1,
        "engineContractVersion": 5,
        "entryNodeId": "trigger",
        "nodes": [
            {"id": "trigger", "kind": "trigger.message", "config": {}},
            {"id": "condition", "kind": "logic.condition", "config": {
                "variable": "button_id", "operator": "eq", "value": "login_action",
            }},
            {"id": "keypad", "kind": "message.send_keypad", "config": {
                "text": "انتخاب کن",
                "rows": [["ورود", "راهنما"]],
                "button_ids": [["login_action", "help_action"]],
            }},
            {"id": "login", "kind": "message.send_text",
             "config": {"text": "login route"}},
            {"id": "end", "kind": "flow.end", "config": {}},
        ],
        "edges": [
            {"from": "trigger", "output": "next", "to": "condition"},
            {"from": "condition", "output": "true", "to": "login"},
            {"from": "condition", "output": "false", "to": "keypad"},
            {"from": "keypad", "output": "next", "to": "end"},
            {"from": "login", "output": "next", "to": "end"},
        ],
        "layout": [],
    })


class PreviewBridgeTests(unittest.TestCase):
    def setUp(self):
        self.server = PreviewBridgeServer(
            token=TOKEN, host="127.0.0.1", port=0
        )
        self.server.start()
        self.base = f"http://127.0.0.1:{self.server.address[1]}"

    def tearDown(self):
        self.server.close()

    def request(self, path, *, method="GET", body=None, content_type=None, token=TOKEN):
        headers = {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if content_type:
            headers["Content-Type"] = content_type
        request = Request(
            self.base + path,
            data=body,
            headers=headers,
            method=method,
        )
        with urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))

    def test_bridge_rejects_public_ip_binding_even_with_lan_opt_in(self):
        with self.assertRaises(ValueError):
            PreviewBridgeServer(
                token=TOKEN, host="8.8.8.8", port=8765, allow_lan=True
            )

    def test_bridge_requires_explicit_permission_for_all_interface_binding(self):
        with self.assertRaises(ValueError):
            PreviewBridgeServer(
                token=TOKEN, host="0.0.0.0", port=8765, allow_lan=False
            )

    def test_bridge_rejects_short_or_non_ascii_tokens(self):
        with self.assertRaises(ValueError):
            PreviewBridgeServer(token="too-short", host="127.0.0.1")
        with self.assertRaises(ValueError):
            PreviewBridgeServer(token=("x" * 31) + "é", host="127.0.0.1")

    def test_bridge_requires_bearer_token(self):
        with self.assertRaises(HTTPError) as raised:
            self.request("/v1/health", token=None)
        self.assertEqual(raised.exception.code, 401)

        status, response = self.request("/v1/health")
        self.assertEqual(status, 200)
        self.assertEqual(response["service"], "nexora-test-lab")
        self.assertEqual(response["mode"], "offline-preview")

    def test_bridge_creates_session_executes_production_engine_and_closes(self):
        status, created = self.request(
            "/v1/sessions",
            method="POST",
            body=simple_package(),
            content_type="application/octet-stream",
        )
        self.assertEqual(status, 201)
        session_id = created["session_id"]

        status, turn = self.request(
            f"/v1/sessions/{session_id}/messages",
            method="POST",
            body=json.dumps({"text": "hello"}).encode("utf-8"),
            content_type="application/json",
        )
        self.assertEqual(status, 200)
        self.assertEqual(turn["result"]["status"], "succeeded")
        self.assertEqual(
            [event["text"] for event in turn["output_events"]],
            ["Preview response"],
        )
        self.assertEqual(
            [step["node_id"] for step in turn["result"]["trace"]],
            ["trigger", "reply", "end"],
        )

        status, closed = self.request(
            f"/v1/sessions/{session_id}", method="DELETE"
        )
        self.assertEqual(status, 200)
        self.assertTrue(closed["closed"])

        with self.assertRaises(HTTPError) as raised:
            self.request(
                f"/v1/sessions/{session_id}/messages",
                method="POST",
                body=b'{"text":"hello"}',
                content_type="application/json",
            )
        self.assertEqual(raised.exception.code, 404)

    def test_bridge_preserves_keypad_ids_and_accepts_button_click(self):
        _status, created = self.request(
            "/v1/sessions",
            method="POST",
            body=keypad_package(),
            content_type="application/octet-stream",
        )
        session_id = created["session_id"]

        _status, first_turn = self.request(
            f"/v1/sessions/{session_id}/messages",
            method="POST",
            body=json.dumps({"text": "شروع"}).encode("utf-8"),
            content_type="application/json",
        )
        keypad = first_turn["output_events"][0]
        self.assertEqual(keypad["kind"], "keypad")
        self.assertEqual(keypad["rows"], [["ورود", "راهنما"]])
        self.assertEqual(keypad["button_ids"], [["login_action", "help_action"]])

        _status, click_turn = self.request(
            f"/v1/sessions/{session_id}/messages",
            method="POST",
            body=json.dumps({"text": "", "button_id": "login_action"}).encode("utf-8"),
            content_type="application/json",
        )
        self.assertEqual(click_turn["result"]["status"], "succeeded")
        self.assertEqual(
            [event["text"] for event in click_turn["output_events"]],
            ["login route"],
        )

    def test_bridge_rejects_invalid_nxb_without_creating_a_session(self):
        with self.assertRaises(HTTPError) as raised:
            self.request(
                "/v1/sessions",
                method="POST",
                body=b"not-an-nxb",
                content_type="application/octet-stream",
            )
        self.assertEqual(raised.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
