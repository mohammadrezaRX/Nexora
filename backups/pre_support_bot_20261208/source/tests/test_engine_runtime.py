import asyncio
import unittest

from src.engine.models import BotDefinition, Edge, Node
from src.engine.runtime import BotEngine


class FakeSender:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str, str]] = []

    async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
        self.messages.append((bot_id, chat_id, text))
        return f"message-{len(self.messages)}"


def condition_graph(operator: str, value: str, variable: str = "message_text") -> BotDefinition:
    return BotDefinition(
        bot_id="bot-1",
        version=1,
        entry_node_id="start",
        nodes=(
            Node("start", "trigger.message"),
            Node("check", "logic.condition", {
                "variable": variable,
                "operator": operator,
                "value": value,
            }),
            Node("yes", "message.send_text", {"text": "yes"}),
            Node("no", "message.send_text", {"text": "no"}),
            Node("end", "flow.end"),
        ),
        edges=(
            Edge("start", "next", "check"),
            Edge("check", "true", "yes"),
            Edge("check", "false", "no"),
            Edge("yes", "next", "end"),
            Edge("no", "next", "end"),
        ),
    )


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_variable_substitution_and_message(self) -> None:
        sender = FakeSender()
        engine = BotEngine(sender)
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("set", "data.set_variable", {"name": "greeting", "value": "سلام"}),
                Node("reply", "message.send_text", {"text": "{{greeting}} {{message_text}} / {{sender_id}}"}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "set"),
                Edge("set", "next", "reply"),
                Edge("reply", "next", "end"),
            ),
        )

        result = await engine.execute(
            definition,
            chat_id="chat-1",
            message_text="دنیا",
            sender_id="user-1",
        )

        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages, [("bot-1", "chat-1", "سلام دنیا / user-1")])
        self.assertEqual(result.steps, 4)
        self.assertEqual(len(result.trace), 4)
        self.assertEqual(result.trace[-1].node_kind, "flow.end")
        self.assertIsNotNone(result.execution_id)

    async def test_condition_selects_true_branch(self) -> None:
        sender = FakeSender()
        result = await BotEngine(sender).execute(
            condition_graph("eq", "hello"),
            chat_id="chat-1",
            message_text="hello",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[0][2], "yes")

    async def test_string_condition_operators(self) -> None:
        cases = [
            ("starts_with", "hel", "hello", "yes"),
            ("ends_with", "llo", "hello", "yes"),
            ("contains", "ell", "hello", "yes"),
            ("not_contains", "xyz", "hello", "yes"),
            ("is_empty", "", "   ", "yes"),
            ("not_empty", "", "hello", "yes"),
        ]
        for operator, value, message, expected in cases:
            with self.subTest(operator=operator):
                sender = FakeSender()
                result = await BotEngine(sender).execute(
                    condition_graph(operator, value),
                    chat_id="chat-1",
                    message_text=message,
                )
                self.assertEqual(result.status, "succeeded")
                self.assertEqual(sender.messages[0][2], expected)

    async def test_numeric_condition_uses_decimal_comparison(self) -> None:
        sender = FakeSender()
        result = await BotEngine(sender).execute(
            condition_graph("gte", "10.1", "message_text"),
            chat_id="chat-1",
            message_text="10.10",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[0][2], "yes")

    async def test_numeric_condition_rejects_non_numeric_input_safely(self) -> None:
        sender = FakeSender()
        result = await BotEngine(sender).execute(
            condition_graph("gt", "3", "message_text"),
            chat_id="chat-1",
            message_text="three",
        )
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_code, "BLOCK_EXECUTION_FAILED")
        self.assertEqual(result.failed_node_id, "check")

    async def test_delay_block_runs_and_is_included_in_trace(self) -> None:
        sender = FakeSender()
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("wait", "flow.delay", {"seconds": 0.001}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "wait"),
                Edge("wait", "next", "end"),
            ),
        )
        result = await BotEngine(sender).execute(
            definition,
            chat_id="chat-1",
            message_text="hello",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual([step.node_kind for step in result.trace], [
            "trigger.message", "flow.delay", "flow.end"
        ])

    async def test_execution_timeout_is_a_controlled_limited_result(self) -> None:
        sender = FakeSender()
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("wait", "flow.delay", {"seconds": 0.2}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "wait"),
                Edge("wait", "next", "end"),
            ),
        )
        result = await BotEngine(sender, max_execution_seconds=0.02).execute(
            definition,
            chat_id="chat-1",
            message_text="hello",
        )
        self.assertEqual(result.status, "limited")
        self.assertEqual(result.error_code, "EXECUTION_TIMEOUT")
        self.assertEqual(result.failed_node_id, "wait")
        self.assertEqual(result.trace[-1].status, "limited")

    async def test_sender_timeout_is_a_controlled_block_failure(self) -> None:
        class SlowSender:
            async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
                await asyncio.sleep(0.2)
                return "late"

        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("reply", "message.send_text", {"text": "hello"}),
            ),
            edges=(Edge("start", "next", "reply"),),
        )
        result = await BotEngine(SlowSender(), send_timeout_seconds=0.01).execute(
            definition,
            chat_id="chat-1",
            message_text="hi",
        )
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_code, "BLOCK_TIMEOUT")
        self.assertEqual(result.failed_node_id, "reply")

    async def test_sender_failure_is_contained_without_leaking_exception(self) -> None:
        class BrokenSender:
            async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
                raise RuntimeError("private transport detail")

        engine = BotEngine(BrokenSender())
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("reply", "message.send_text", {"text": "hello"}),
            ),
            edges=(Edge("start", "next", "reply"),),
        )

        result = await engine.execute(
            definition,
            chat_id="chat-1",
            message_text="hi",
        )

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_code, "BLOCK_EXECUTION_FAILED")
        self.assertEqual(result.failed_node_id, "reply")


    async def test_empty_rendered_message_is_not_sent(self) -> None:
        sender = FakeSender()
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("reply", "message.send_text", {"text": "  {{missing_value}}  "}),
            ),
            edges=(Edge("start", "next", "reply"),),
        )
        result = await BotEngine(sender).execute(
            definition, chat_id="chat-1", message_text="hello"
        )
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_code, "BLOCK_EXECUTION_FAILED")
        self.assertEqual(sender.messages, [])

    async def test_cancelled_execution_is_recorded_before_cancellation_propagates(self) -> None:
        class Recorder:
            def __init__(self):
                self.started = []
                self.finished = []

            def start_execution(self, *args):
                self.started.append(args)

            def finish_execution(self, *args):
                self.finished.append(args)

        recorder = Recorder()
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("wait", "flow.delay", {"seconds": 2}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "wait"),
                Edge("wait", "next", "end"),
            ),
        )
        task = asyncio.create_task(
            BotEngine(FakeSender(), recorder=recorder).execute(
                definition, chat_id="chat-1", message_text="hello"
            )
        )
        await asyncio.sleep(0.02)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(len(recorder.started), 1)
        self.assertEqual(len(recorder.finished), 1)
        self.assertEqual(recorder.finished[0][1], "failed")
        self.assertEqual(recorder.finished[0][2], "EXECUTION_CANCELLED")

    async def test_message_normalization_preserves_newlines(self) -> None:
        self.assertEqual(
            BotEngine._normalize_message_text("first\r\nsecond\rthird"),
            "first\nsecond\nthird",
        )

if __name__ == "__main__":
    unittest.main()
