import asyncio
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from src.rubika.client import RubikaAPIError, RubikaClient
from src.security.secrets import load_central_bot_token, SecretConfigurationError


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self) -> bytes:
        return self.payload


class RubikaClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_me_parses_bot_identity(self) -> None:
        client = RubikaClient("unit-test-token")
        with patch("src.rubika.client.urlopen", return_value=FakeResponse({
            "status": "OK",
            "data": {"bot": {"username": "sample_bot", "bot_id": "id-1"}},
        })):
            bot = await client.get_me()

        self.assertEqual(bot["username"], "sample_bot")
        self.assertEqual(bot["bot_id"], "id-1")

    async def test_edit_chat_keypad_uses_dedicated_endpoint_and_new_type(self) -> None:
        client = RubikaClient("unit-test-token")
        keypad = {"rows": [{"buttons": [{"id": "cancel", "type": "Simple", "button_text": "لغو"}]}]}
        with patch("src.rubika.client.urlopen", return_value=FakeResponse({"status": "OK"})) as mocked:
            await client.edit_chat_keypad("chat-42", keypad)

        request = mocked.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/editChatKeypad"))
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["chat_id"], "chat-42")
        self.assertEqual(payload["chat_keypad_type"], "New")
        self.assertEqual(payload["chat_keypad"], keypad)

    async def test_http_error_does_not_expose_token(self) -> None:
        token = "do-not-leak-this-token"
        client = RubikaClient(token)
        error = HTTPError(
            f"https://example.invalid/{token}/getMe",
            401,
            "unauthorized",
            None,
            None,
        )
        with patch("src.rubika.client.urlopen", side_effect=error):
            with self.assertRaises(RubikaAPIError) as raised:
                await client.get_me()

        self.assertNotIn(token, str(raised.exception))

    async def test_invalid_api_status_is_sanitized(self) -> None:
        client = RubikaClient("unit-test-token")
        with patch("src.rubika.client.urlopen", return_value=FakeResponse({
            "status": "ERROR",
            "status_det": "sensitive server detail",
        })):
            with self.assertRaises(RubikaAPIError) as raised:
                await client.get_me()

        self.assertNotIn("sensitive server detail", str(raised.exception))


    async def test_send_message_includes_new_reply_keypad(self) -> None:
        client = RubikaClient("unit-test-token")
        keypad = {"rows": [{"buttons": [
            {"id": "nx_0_0", "type": "Simple", "button_text": "شروع"}
        ]}]}
        with patch("src.rubika.client.urlopen", return_value=FakeResponse({
            "status": "OK", "data": {"message_id": "message-7"}
        })) as mocked:
            message_id = await client.send_message(
                "chat-42", "انتخاب کن",
                chat_keypad=keypad, chat_keypad_type="New",
            )
        self.assertEqual(message_id, "message-7")
        payload = json.loads(mocked.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(payload["chat_keypad"], keypad)
        self.assertEqual(payload["chat_keypad_type"], "New")

    async def test_remove_chat_keypad_uses_remove_type(self) -> None:
        client = RubikaClient("unit-test-token")
        with patch("src.rubika.client.urlopen", return_value=FakeResponse({
            "status": "OK"
        })) as mocked:
            await client.remove_chat_keypad("chat-42")
        request = mocked.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/editChatKeypad"))
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload, {
            "chat_id": "chat-42",
            "chat_keypad_type": "Remove",
        })


class SecretFileTests(unittest.TestCase):
    def test_reads_single_line_token(self) -> None:
        from pathlib import Path
        import tempfile

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "token.bot"
            path.write_text("test-token\n", encoding="utf-8")
            self.assertEqual(load_central_bot_token(path), "test-token")

    def test_rejects_multiline_token(self) -> None:
        from pathlib import Path
        import tempfile

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "token.bot"
            path.write_text("token-one\ntoken-two", encoding="utf-8")
            with self.assertRaises(SecretConfigurationError):
                load_central_bot_token(path)


if __name__ == "__main__":
    unittest.main()
