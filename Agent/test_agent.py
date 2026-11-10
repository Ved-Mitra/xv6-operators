"""
Unit Tests for Deterministic Agent (Milestone C)
Course: CSL3030 Operating Systems Lab, IIT Jodhpur
"""

import unittest

try:
    from .tools import Tools, MockBridge
    from .agent import Agent
except ImportError:
    from tools import Tools, MockBridge
    from agent import Agent


class TestDeterministicAgent(unittest.TestCase):
    def setUp(self):
        self.mock_bridge = MockBridge()
        self.tools = Tools(bridge=self.mock_bridge)
        self.agent = Agent(tools=self.tools)

    def test_list_files_success(self):
        """User request 'list' or 'list files' returns directory contents."""
        obs = self.agent.run("list")
        self.assertIn("README", obs)
        self.assertIn("report.txt", obs)

        obs2 = self.agent.run("list files in directory")
        self.assertIn("README", obs2)

    def test_read_file_success(self):
        """User request 'read <path>' returns file contents."""
        obs = self.agent.run("read /report.txt")
        self.assertIn("The server handled 100 requests.", obs)

    def test_create_and_append_file_success(self):
        """User request 'create <path> [content]' and 'append <path> <content>' succeed."""
        create_res = self.agent.run("create hello.txt FirstLine")
        self.assertIn("effect: success", create_res)

        read_res = self.agent.run("read hello.txt")
        self.assertEqual(read_res, "FirstLine")

        append_res = self.agent.run("append hello.txt SecondLine")
        self.assertIn("effect: success", append_res)

        read_res2 = self.agent.run("read hello.txt")
        self.assertEqual(read_res2, "FirstLineSecondLine")

    def test_append_nonexistent_file_fails(self):
        """Appending to a non-existent file returns failure (must create first)."""
        res = self.agent.run("append nonexistent.txt hello")
        self.assertIn("effect: failed / conflict rejected", res)

    def test_unsupported_requests(self):
        """Requests not starting with 'list' or 'read ' return 'Unsupported request'."""
        self.assertEqual(self.agent.run("delete file /important.txt"), "Unsupported request")
        self.assertEqual(self.agent.run("help me"), "Unsupported request")
        self.assertEqual(self.agent.run(""), "Unsupported request")
        self.assertEqual(self.agent.run("write something"), "Unsupported request")

    def test_path_traversal_blocked(self):
        """Path traversal attacks are caught by Layer 1 validation."""
        obs = self.agent.run("read ../secret.txt")
        self.assertTrue(obs.startswith("Validation error:"))
        self.assertIn("Path traversal detected", obs)

    def test_command_injection_blocked(self):
        """Command injection attempts in path are caught by Layer 1 validation."""
        obs = self.agent.run("read report.txt; rm -rf /")
        self.assertTrue(obs.startswith("Validation error:"))
        self.assertIn("unsafe characters", obs)


if __name__ == "__main__":
    unittest.main()

