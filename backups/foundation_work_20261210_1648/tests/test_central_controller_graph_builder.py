import unittest
from src.app.central_controller import main_menu_keypad, management_keypad

class RemovedChatGraphBuilderTests(unittest.TestCase):
    def test_graph_authoring_is_not_exposed_in_central_bot_menus(self):
        main_ids = [b["id"] for row in main_menu_keypad()["rows"] for b in row["buttons"]]
        manage_ids = [b["id"] for row in management_keypad("disabled")["rows"] for b in row["buttons"]]
        self.assertNotIn("templates", main_ids)
        self.assertNotIn("build_graph", manage_ids)
        self.assertIn("import_nxb", manage_ids)

if __name__ == "__main__":
    unittest.main()
