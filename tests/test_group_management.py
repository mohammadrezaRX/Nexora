from __future__ import annotations

import unittest
from unittest.mock import AsyncMock

from src.engine.models import BotDefinition, Edge, Node
from src.engine.runtime import BotEngine
from src.rubika.client import RubikaClient


class GroupSender:
    def __init__(self, *, admin: bool = False, admin_error: bool = False) -> None:
        self.admin = admin
        self.admin_error = admin_error
        self.calls: list[tuple] = []
        self.messages: list[tuple[str, str, str]] = []

    async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
        self.messages.append((bot_id, chat_id, text))
        return "message-sent"

    async def is_chat_admin(self, bot_id: str, chat_id: str, user_id: str) -> bool:
        self.calls.append(("is_admin", chat_id, user_id))
        if self.admin_error:
            raise RuntimeError("private API detail")
        return self.admin

    async def delete_message(self, bot_id: str, chat_id: str, message_id: str) -> None:
        self.calls.append(("delete", chat_id, message_id))

    async def ban_chat_member(self, bot_id: str, chat_id: str, user_id: str) -> None:
        self.calls.append(("ban", chat_id, user_id))

    async def unban_chat_member(self, bot_id: str, chat_id: str, user_id: str) -> None:
        self.calls.append(("unban", chat_id, user_id))

    async def get_chat_member(self, bot_id: str, chat_id: str, user_id: str) -> dict:
        self.calls.append(("member", chat_id, user_id))
        return {"status": "member", "user_id": user_id}

    async def get_chat_member_count(self, bot_id: str, chat_id: str) -> int:
        self.calls.append(("count", chat_id))
        return 42

    async def get_chat_administrators(self, bot_id: str, chat_id: str) -> list[dict]:
        self.calls.append(("admins", chat_id))
        return [{"user_id": "owner", "status": "creator"}]


def management_definition() -> BotDefinition:
    return BotDefinition(
        bot_id="group-manager",
        version=1,
        entry_node_id="start",
        nodes=(
            Node("start", "trigger.message"),
            Node("admin", "group.check_admin"),
            Node("delete", "group.delete_message"),
            Node("ban", "group.ban_member", {"user_id": "{{sender_id}}"}),
            Node("member", "group.get_member", {
                "user_id": "{{sender_id}}", "result_variable": "member_info",
            }),
            Node("count", "group.member_count", {"result_variable": "member_count"}),
            Node("admins", "group.get_administrators", {"result_variable": "admin_list"}),
            Node("unban", "group.unban_member", {"user_id": "previously-banned-user"}),
            Node("end", "flow.end"),
        ),
        edges=(
            Edge("start", "next", "admin"),
            Edge("admin", "true", "end"),
            Edge("admin", "false", "delete"),
            Edge("delete", "next", "ban"),
            Edge("ban", "next", "member"),
            Edge("member", "next", "count"),
            Edge("count", "next", "admins"),
            Edge("admins", "next", "unban"),
            Edge("unban", "next", "end"),
        ),
    )


class MemoryConversationStore:
    def __init__(self) -> None:
        self.users: dict[tuple[str, str], dict] = {}

    def load(self, bot_id: str, chat_id: str) -> dict:
        return {}

    def load_user(self, bot_id: str, user_id: str) -> dict:
        return dict(self.users.get((bot_id, user_id), {}))

    def set_user(self, bot_id: str, user_id: str, key: str, value, ttl_seconds=None) -> None:
        self.users.setdefault((bot_id, user_id), {})[key] = value


class GroupManagementRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_non_admin_runs_group_actions_using_current_message_and_sender(self) -> None:
        sender = GroupSender(admin=False)
        engine = BotEngine(sender)
        result = await engine.execute(
            management_definition(),
            chat_id="group-1",
            sender_id="member-7",
            message_id="message-23",
            message_text="spam link",
        )

        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.calls, [
            ("is_admin", "group-1", "member-7"),
            ("delete", "group-1", "message-23"),
            ("ban", "group-1", "member-7"),
            ("member", "group-1", "member-7"),
            ("count", "group-1"),
            ("admins", "group-1"),
            ("unban", "group-1", "previously-banned-user"),
        ])
        values = engine.last_variable_snapshot["execution"]
        self.assertEqual(values["member_count"], 42)
        self.assertIn('"status":"member"', values["member_info"])
        self.assertIn('"status":"creator"', values["admin_list"])

    async def test_slow_mode_allows_first_message_and_deletes_early_followup(self) -> None:
        sender = GroupSender(admin=False)
        store = MemoryConversationStore()
        engine = BotEngine(sender, conversation_store=store)
        graph = BotDefinition(
            bot_id="group-manager", version=1, entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("slow", "group.slow_mode", {"seconds": 30, "exempt_admins": False}),
                Node("allowed", "flow.end"),
                Node("limited", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "slow"),
                Edge("slow", "allowed", "allowed"),
                Edge("slow", "limited", "limited"),

            ),
        )
        first = await engine.execute(
            graph, chat_id="group-1", sender_id="member-7", message_id="message-1", message_text="one",
        )
        second = await engine.execute(
            graph, chat_id="group-1", sender_id="member-7", message_id="message-2", message_text="two",
        )
        self.assertEqual(first.status, "succeeded", f"{first.error_code} at {first.failed_node_id}")
        self.assertEqual(second.status, "succeeded")
        self.assertEqual(sender.calls, [("delete", "group-1", "message-2")])

    async def test_admin_check_is_fail_closed(self) -> None:
        sender = GroupSender(admin_error=True)
        graph = BotDefinition(
            bot_id="group-manager",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("check", "group.check_admin"),
                Node("denied", "message.send_text", {"text": "اجازه دسترسی نداری."}),
                Node("allowed", "message.send_text", {"text": "مدیر گروه هستی."}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "check"),
                Edge("check", "true", "allowed"),
                Edge("check", "false", "denied"),
                Edge("allowed", "next", "end"),
                Edge("denied", "next", "end"),
            ),
        )
        result = await BotEngine(sender).execute(
            graph, chat_id="group-1", sender_id="member-7", message_text="/ban"
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[0][2], "اجازه دسترسی نداری.")

    async def test_admin_check_uses_configured_user_id_when_supplied(self) -> None:
        sender = GroupSender(admin=True)
        graph = BotDefinition(
            bot_id="group-manager",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("check", "group.check_admin", {"user_id": "moderator-2"}),
                Node("end", "flow.end"),
                Node("denied", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "check"),
                Edge("check", "true", "end"),
                Edge("check", "false", "denied"),
            ),
        )
        result = await BotEngine(sender).execute(
            graph, chat_id="group-1", sender_id="member-7", message_text="hello"
        )
        self.assertEqual(result.status, "succeeded")
        self.assertIn(("is_admin", "group-1", "moderator-2"), sender.calls)


    async def test_composite_moderation_deletes_keyword_and_persists_warning(self) -> None:
        sender = GroupSender(admin=False)
        store = MemoryConversationStore()
        engine = BotEngine(sender, conversation_store=store)
        graph = BotDefinition(
            bot_id="group-manager", version=1, entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("moderate", "group.moderate_message", {
                    "link_filter": True, "keyword_filter": True, "keywords": "spam",
                    "slow_mode_seconds": 0, "duplicate_window_seconds": 0,
                    "max_repeats": 3, "warning_limit": 2, "warning_action": "warn",
                    "warning_text": "Please follow the rules.", "exempt_admins": True,
                    "log_activity": False,
                }),
                Node("end", "flow.end"),
            ),
            edges=(Edge("start", "next", "moderate"), Edge("moderate", "next", "end")),
        )
        result = await engine.execute(
            graph, chat_id="group-1", sender_id="member-7",
            message_id="message-77", message_text="This is spam",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertIn(("delete", "group-1", "message-77"), sender.calls)
        self.assertEqual(store.users[("group-manager", "member-7")]["__nx_group_warnings_group-1"], 1)

    async def test_manual_admin_commands_are_not_handled_by_group_manager(self) -> None:
        sender = GroupSender(admin=True)
        engine = BotEngine(sender, conversation_store=MemoryConversationStore())
        graph = BotDefinition(
            bot_id="group-manager", version=1, entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("moderate", "group.moderate_message", {
                    "link_filter": False, "keyword_filter": False, "keywords": "",
                    "slow_mode_seconds": 0, "flood_window_seconds": 0,
                    "flood_max_messages": 5, "duplicate_window_seconds": 0,
                    "max_repeats": 3, "warning_limit": 0, "warning_action": "warn",
                    "warning_text": "", "log_activity": False,
                }),
                Node("end", "flow.end"),
            ),
            edges=(Edge("start", "next", "moderate"), Edge("moderate", "next", "end")),
        )
        result = await engine.execute(
            graph, chat_id="group-1", sender_id="admin-1",
            message_id="message-80", message_text="/ban member-9",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.calls, [])
        self.assertEqual(sender.messages, [])

    async def test_warning_escalation_bans_only_once_at_threshold(self) -> None:
        sender = GroupSender(admin=False)
        engine = BotEngine(sender, conversation_store=MemoryConversationStore())
        graph = BotDefinition(
            bot_id="group-manager", version=1, entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("moderate", "group.moderate_message", {
                    "link_filter": False, "keyword_filter": True, "keywords": "bad",
                    "slow_mode_seconds": 0, "flood_window_seconds": 0,
                    "flood_max_messages": 5, "duplicate_window_seconds": 0,
                    "max_repeats": 3, "warning_limit": 2, "warning_action": "ban",
                    "warning_text": "Warning threshold reached.", "log_activity": False,
                }),
                Node("end", "flow.end"),
            ),
            edges=(Edge("start", "next", "moderate"), Edge("moderate", "next", "end")),
        )
        for index in range(3):
            result = await engine.execute(
                graph, chat_id="group-1", sender_id="member-7",
                message_id=f"bad-{index}", message_text="bad message",
            )
            self.assertEqual(result.status, "succeeded")
        self.assertEqual(
            sender.calls,
            [
                ("delete", "group-1", "bad-0"),
                ("delete", "group-1", "bad-1"),
                ("ban", "group-1", "member-7"),
                ("delete", "group-1", "bad-2"),
            ],
        )
        self.assertEqual(sender.messages, [("group-manager", "group-1", "Warning threshold reached.")])

    async def test_keyword_filter_normalizes_persian_arabic_variants(self) -> None:
        sender = GroupSender(admin=False)
        engine = BotEngine(sender, conversation_store=MemoryConversationStore())
        graph = BotDefinition(
            bot_id="group-manager", version=1, entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("moderate", "group.moderate_message", {
                    "link_filter": False, "keyword_filter": True, "keywords": "کلاه",
                    "slow_mode_seconds": 0, "flood_window_seconds": 0,
                    "flood_max_messages": 5, "duplicate_window_seconds": 0,
                    "max_repeats": 3, "warning_limit": 0, "warning_action": "warn",
                    "warning_text": "", "log_activity": False,
                }),
                Node("end", "flow.end"),
            ),
            edges=(Edge("start", "next", "moderate"), Edge("moderate", "next", "end")),
        )
        result = await engine.execute(
            graph, chat_id="group-1", sender_id="member-7",
            message_id="message-persian", message_text="كِلاه",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertIn(("delete", "group-1", "message-persian"), sender.calls)

    async def test_flood_detection_deletes_messages_over_sliding_window_limit(self) -> None:
        sender = GroupSender(admin=False)
        engine = BotEngine(sender, conversation_store=MemoryConversationStore())
        graph = BotDefinition(
            bot_id="group-manager", version=1, entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("moderate", "group.moderate_message", {
                    "link_filter": False, "keyword_filter": False, "keywords": "",
                    "slow_mode_seconds": 0, "flood_window_seconds": 10,
                    "flood_max_messages": 2, "duplicate_window_seconds": 0,
                    "max_repeats": 3, "warning_limit": 0, "warning_action": "warn",
                    "warning_text": "", "log_activity": False,
                }),
                Node("end", "flow.end"),
            ),
            edges=(Edge("start", "next", "moderate"), Edge("moderate", "next", "end")),
        )
        for index in range(3):
            result = await engine.execute(
                graph, chat_id="group-1", sender_id="member-7",
                message_id=f"message-{index}", message_text=f"different message {index}",
            )
            self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.calls, [("delete", "group-1", "message-2")])

    async def test_composite_moderation_does_not_query_admin_roles(self) -> None:
        sender = GroupSender(admin=True)
        engine = BotEngine(sender, conversation_store=MemoryConversationStore())
        graph = BotDefinition(
            bot_id="group-manager", version=1, entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("moderate", "group.moderate_message", {
                    "link_filter": True, "keyword_filter": False, "keywords": "",
                    "slow_mode_seconds": 0, "duplicate_window_seconds": 0,
                    "max_repeats": 3, "warning_limit": 0, "warning_action": "warn",
                    "warning_text": "", "exempt_admins": True, "log_activity": False,
                }),
                Node("end", "flow.end"),
            ),
            edges=(Edge("start", "next", "moderate"), Edge("moderate", "next", "end")),
        )
        result = await engine.execute(
            graph, chat_id="group-1", sender_id="admin-1",
            message_id="message-78", message_text="https://example.test",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertIn(("delete", "group-1", "message-78"), sender.calls)
        self.assertNotIn(("is_admin", "group-1", "admin-1"), sender.calls)


class RubikaGroupApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_member_and_admin_api_response_is_normalized(self) -> None:
        client = RubikaClient("test-token")
        client.call = AsyncMock(return_value={
            "status": "OK",
            "data": {"chat_member": {"status": "administrator", "user_id": "admin-1"}},
        })

        self.assertTrue(await client.is_chat_admin("group-1", "admin-1"))
        client.call.assert_awaited_once_with("getChatMember", {
            "chat_id": "group-1", "user_id": "admin-1",
        })

    async def test_group_action_methods_use_documented_api_names(self) -> None:
        client = RubikaClient("test-token")
        client.call = AsyncMock(return_value={"status": "OK", "data": {}})

        await client.delete_message("group-1", "message-2")
        await client.ban_chat_member("group-1", "member-3")
        await client.unban_chat_member("group-1", "member-4")

        self.assertEqual(
            [call.args for call in client.call.await_args_list],
            [
                ("deleteMessage", {"chat_id": "group-1", "message_id": "message-2"}),
                ("banChatMember", {"chat_id": "group-1", "user_id": "member-3"}),
                ("unbanChatMember", {"chat_id": "group-1", "user_id": "member-4"}),
            ],
        )


if __name__ == "__main__":
    unittest.main()
