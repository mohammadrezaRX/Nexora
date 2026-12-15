import unittest

from src.security.admin_protocol import (
    AdminCommandRegistry,
    format_admin_command,
    parse_admin_command,
)


class AdminProtocolTests(unittest.TestCase):
    def test_round_trip_owner_open_command(self):
        code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        message = format_admin_command("ADMIN", "OPEN", code)
        self.assertEqual(message, f"[[[NX|1|ADMIN|OPEN|{code}]]]")
        parsed = parse_admin_command(message)
        self.assertIsNotNone(parsed)
        self.assertEqual((parsed.version, parsed.namespace, parsed.action, parsed.payload),
                         (1, "ADMIN", "OPEN", code))

    def test_only_complete_supported_envelopes_are_parsed(self):
        code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        self.assertIsNone(parse_admin_command("hello " + format_admin_command("ADMIN", "OPEN", code)))
        self.assertIsNone(parse_admin_command(format_admin_command("ADMIN", "OPEN", code, version=2)))
        self.assertIsNone(parse_admin_command("[[[NX|1|ADMIN|OPEN|not valid]]]"))
        self.assertIsNone(parse_admin_command("x" * 513))

    def test_command_registry_supports_future_namespaced_actions(self):
        registry = AdminCommandRegistry()
        handler = lambda: None
        registry.register("ADMIN", "TRANSFER", handler)
        command = parse_admin_command(format_admin_command("ADMIN", "TRANSFER", "target_user_123"))
        self.assertIs(registry.resolve(command), handler)
        with self.assertRaises(ValueError):
            registry.register("ADMIN", "TRANSFER", handler)


if __name__ == "__main__":
    unittest.main()
