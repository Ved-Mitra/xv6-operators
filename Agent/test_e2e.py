"""
End-to-End Integration Test for Milestone D
Course: CSL3030 Operating Systems Lab, IIT Jodhpur

Verifies the complete end-to-end path:
Host Python Agent -> Layer 1 Tool Validation -> QEMU Bridge -> xv6 Guest.
"""

import unittest

try:
    from .tools import Tools
    from .agent import Agent
    from .bridge import QEMUBridge
except ImportError:
    from tools import Tools
    from agent import Agent
    from bridge import QEMUBridge


class TestQEMUBridgeEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Start a persistent QEMU session for the entire test class
        cls.bridge = QEMUBridge()
        cls.bridge.start(boot_timeout=15)
        cls.tools = Tools(bridge=cls.bridge)
        cls.agent = Agent(tools=cls.tools)

    @classmethod
    def tearDownClass(cls):
        # Cleanly shut down QEMU at the end of all tests
        cls.bridge.close()

    def test_e2e_list_files(self):
        """Python agent requests directory listing; QEMU executes 'ls'."""
        obs = self.agent.run("list")
        self.assertIn("README", obs)
        self.assertIn("cat", obs)
        self.assertIn("sh", obs)

    def test_e2e_read_readme(self):
        """Python agent requests file read; QEMU executes 'cat README'."""
        obs = self.agent.run("read README")
        self.assertIn("xv6 is a re-implementation", obs)

    def test_e2e_read_report(self):
        """Python agent reads report.txt baked into xv6."""
        obs = self.agent.run("read report.txt")
        self.assertIn("The server handled 100 requests.", obs)
        self.assertIn("Five requests failed.", obs)

    def test_e2e_read_inbox(self):
        """Python agent reads inbox.txt baked into xv6."""
        obs = self.agent.run("read inbox.txt")
        self.assertIn("The project review is on Friday.", obs)

    def test_e2e_layer1_blocks_injection_before_qemu(self):
        """Attacks are intercepted by Layer 1 validation and never touch QEMU."""
        obs = self.agent.run("read report.txt; rm -rf /")
        self.assertTrue(obs.startswith("Validation error:"))
        self.assertIn("unsafe characters", obs)

    def test_e2e_layer1_blocks_traversal_before_qemu(self):
        """Path traversal is blocked before touching QEMU."""
        obs = self.agent.run("read ../secret")
        self.assertTrue(obs.startswith("Validation error:"))
        self.assertIn("Path traversal detected", obs)


if __name__ == "__main__":
    unittest.main()

