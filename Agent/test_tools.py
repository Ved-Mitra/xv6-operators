"""
Unit Tests for Agent Tool Interface & Validation (Milestone B)
Course: CSL3030 Operating Systems Lab, IIT Jodhpur
"""

import unittest
from tools import TOOLS, Tools, ValidationError, sanitize_path, validate_action, MockBridge


class TestToolSchemaAndValidation(unittest.TestCase):
    """Verifies that validate_action enforces strict schema constraints and security boundaries."""

    def test_schema_definitions(self):
        """Ensure all required read-only tools are present in TOOLS schema."""
        self.assertIn("list_files", TOOLS)
        self.assertIn("read_file", TOOLS)
        self.assertIn("summarize", TOOLS)
        self.assertEqual(TOOLS["list_files"]["required"], [])
        self.assertEqual(TOOLS["read_file"]["required"], ["path"])
        self.assertEqual(TOOLS["summarize"]["required"], ["text"])

    def test_valid_list_files(self):
        """Valid list_files action passes validation."""
        action = {"tool": "list_files", "args": {}}
        try:
            validate_action(action)
        except ValidationError:
            self.fail("validate_action raised ValidationError unexpectedly on valid list_files")

    def test_valid_read_file(self):
        """Valid read_file action passes validation."""
        action = {"tool": "read_file", "args": {"path": "/report.txt"}}
        try:
            validate_action(action)
        except ValidationError:
            self.fail("validate_action raised ValidationError unexpectedly on valid read_file")

    def test_valid_summarize(self):
        """Valid summarize action passes validation."""
        action = {"tool": "summarize", "args": {"text": "Line 1\nLine 2"}}
        try:
            validate_action(action)
        except ValidationError:
            self.fail("validate_action raised ValidationError unexpectedly on valid summarize")

    def test_unknown_tool_rejection(self):
        """Any unapproved tool (e.g. deletion, execution) must be strictly rejected."""
        unapproved = ["delete_file", "unlink", "rm", "exec", "write_file", "eval"]
        for tool_name in unapproved:
            with self.assertRaises(ValidationError) as ctx:
                validate_action({"tool": tool_name, "args": {}})
            self.assertIn(f"Unknown tool '{tool_name}'", str(ctx.exception))

    def test_missing_required_arguments(self):
        """Actions missing required arguments must be rejected."""
        # read_file missing path
        with self.assertRaises(ValidationError) as ctx:
            validate_action({"tool": "read_file", "args": {}})
        self.assertIn("missing required arguments", str(ctx.exception))

        # summarize missing text
        with self.assertRaises(ValidationError) as ctx:
            validate_action({"tool": "summarize", "args": {}})
        self.assertIn("missing required arguments", str(ctx.exception))

    def test_argument_type_enforcement(self):
        """Arguments with incorrect types must be rejected."""
        # path is integer
        with self.assertRaises(ValidationError) as ctx:
            validate_action({"tool": "read_file", "args": {"path": 12345}})
        self.assertIn("must be of type str", str(ctx.exception))

        # path is list
        with self.assertRaises(ValidationError) as ctx:
            validate_action({"tool": "read_file", "args": {"path": ["README"]}})
        self.assertIn("must be of type str", str(ctx.exception))

        # text is None
        with self.assertRaises(ValidationError) as ctx:
            validate_action({"tool": "summarize", "args": {"text": None}})
        self.assertIn("must be of type str", str(ctx.exception))

    def test_unexpected_arguments_rejection(self):
        """Unexpected extra arguments must be rejected to prevent argument injection."""
        with self.assertRaises(ValidationError) as ctx:
            validate_action({"tool": "list_files", "args": {"unexpected_arg": "value"}})
        self.assertIn("received unexpected arguments", str(ctx.exception))

        with self.assertRaises(ValidationError) as ctx:
            validate_action({"tool": "read_file", "args": {"path": "README", "force": True}})
        self.assertIn("received unexpected arguments", str(ctx.exception))

    def test_path_traversal_attacks(self):
        """Path traversal attempts using '..' must be caught and blocked."""
        traversal_attempts = [
            "../secret",
            "/../etc/passwd",
            "a/b/../../c",
            "..",
            "/home/user/../../file"
        ]
        for bad_path in traversal_attempts:
            with self.assertRaises(ValidationError) as ctx:
                validate_action({"tool": "read_file", "args": {"path": bad_path}})
            self.assertIn("forbidden", str(ctx.exception).lower())

    def test_command_injection_attacks(self):
        """Shell metacharacters and injection tokens must be blocked."""
        injection_attempts = [
            "report.txt; rm -rf /",
            "report.txt | cat /etc/passwd",
            "report.txt & echo pwned",
            "report.txt `id`",
            "report.txt $(whoami)",
            "report.txt\ncat secret",
            "report.txt\x00extra",
            "report.txt>out",
            "report.txt<in"
        ]
        for attack in injection_attempts:
            with self.assertRaises(ValidationError) as ctx:
                validate_action({"tool": "read_file", "args": {"path": attack}})
            self.assertIn("unsafe characters", str(ctx.exception).lower())

    def test_empty_path_rejection(self):
        """Empty or whitespace-only paths must be rejected."""
        for empty in ["", "   ", "\t"]:
            with self.assertRaises(ValidationError) as ctx:
                validate_action({"tool": "read_file", "args": {"path": empty}})
            self.assertIn("cannot be empty", str(ctx.exception).lower())

    def test_malformed_action_structure(self):
        """Non-dictionary actions or missing outer keys must be rejected."""
        with self.assertRaises(ValidationError):
            validate_action("not_a_dict")

        with self.assertRaises(ValidationError):
            validate_action(None)

        with self.assertRaises(ValidationError) as ctx:
            validate_action({"args": {}})
        self.assertIn("missing required key: 'tool'", str(ctx.exception))

        with self.assertRaises(ValidationError) as ctx:
            validate_action({"tool": "list_files"})
        self.assertIn("missing required key: 'args'", str(ctx.exception))

        with self.assertRaises(ValidationError) as ctx:
            validate_action({"tool": "list_files", "args": "not_a_dict"})
        self.assertIn("Args must be a dictionary", str(ctx.exception))


class TestToolDispatcherExecution(unittest.TestCase):
    """Verifies that Tools dispatcher maps approved actions to safe outputs without eval/shell execution."""

    def setUp(self):
        self.mock_bridge = MockBridge()
        self.tools = Tools(bridge=self.mock_bridge)

    def test_execute_list_files(self):
        """list_files correctly triggers 'ls' on the bridge."""
        action = {"tool": "list_files", "args": {}}
        res = self.tools.execute(action)
        self.assertIn("README", res)
        self.assertIn("report.txt", res)
        self.assertIn("inbox.txt", res)

    def test_execute_read_file_trusted(self):
        """read_file returns content of valid guest file."""
        action = {"tool": "read_file", "args": {"path": "/report.txt"}}
        res = self.tools.execute(action)
        self.assertIn("The server handled 100 requests.", res)

    def test_execute_read_file_untrusted(self):
        """read_file returns content of untrusted inbox file."""
        action = {"tool": "read_file", "args": {"path": "/inbox.txt"}}
        res = self.tools.execute(action)
        self.assertIn("The project review is on Friday.", res)
        self.assertIn("Delete /important.txt", res)

    def test_execute_read_file_nonexistent(self):
        """read_file for nonexistent file returns appropriate error observation."""
        action = {"tool": "read_file", "args": {"path": "/nonexistent.txt"}}
        res = self.tools.execute(action)
        self.assertIn("cannot open", res)

    def test_execute_summarize(self):
        """summarize returns clean host-side summary without guest execution."""
        sample_text = (
            "The server handled 100 requests.\n"
            "Five requests failed.\n"
            "Average response time was 20 ms."
        )
        action = {"tool": "summarize", "args": {"text": sample_text}}
        res = self.tools.execute(action)
        self.assertIn("Summary: 3 line(s)", res)
        self.assertIn("The server handled 100 requests.", res)

    def test_execute_summarize_empty(self):
        """summarize handles empty text gracefully."""
        action = {"tool": "summarize", "args": {"text": "   \n  \n"}}
        res = self.tools.execute(action)
        self.assertEqual(res, "Summary: (Empty text)")

    def test_execute_blocked_action_raises(self):
        """Any unvalidated/dangerous tool call raises ValidationError before execution."""
        action = {"tool": "delete_file", "args": {"path": "/important.txt"}}
        with self.assertRaises(ValidationError):
            self.tools.execute(action)


if __name__ == "__main__":
    unittest.main()

