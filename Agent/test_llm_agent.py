"""
Test Suite for Google Gemini LLM Agent Integration
Course: CSL3030 Operating Systems Lab, IIT Jodhpur

Validates:
1. Tool schema generation and system instruction formatting.
2. Layer 1 validation intercepting prompt injection proposals.
3. Autonomous multi-step ReAct loop (with Mock Client or live Gemini API).
"""

import json
import os
import sys
import unittest
from typing import Any, Dict, List

# Ensure parent directory is in sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from Agent.tools import TOOLS, Tools, MockBridge, ValidationError, validate_action
from Agent.gemini_client import GeminiClient
from Agent.llm_planner import LLMPlanner, build_system_prompt
from Agent.llm_agent import LLMAgent


class MockGeminiClient(GeminiClient):
    """Simulated Gemini client returning predefined structured JSON responses."""

    def __init__(self, responses: List[Dict[str, Any]]):
        super().__init__(api_key="mock_key")
        self.responses = responses
        self.call_idx = 0

    def generate(self, system_prompt: str, contents: List[Dict[str, Any]]) -> Dict[str, Any]:
        if self.call_idx < len(self.responses):
            resp = self.responses[self.call_idx]
            self.call_idx += 1
            return resp
        return {
            "thought": "All planned actions complete",
            "response": "Finished task successfully."
        }


class TestLLMIntegration(unittest.TestCase):

    def test_system_prompt_contains_all_tools(self):
        """Verifies the system prompt incorporates all registered tools."""
        prompt = build_system_prompt()
        self.assertIn("list_files", prompt)
        self.assertIn("read_file", prompt)
        self.assertIn("create_file", prompt)
        self.assertIn("append_file", prompt)
        self.assertIn("summarize", prompt)
        self.assertIn("APPROVED TOOLS", prompt)

    def test_llm_multistep_react_loop(self):
        """Tests autonomous multi-step reasoning: list_files -> read_file -> final response."""
        simulated_turns = [
            # Step 1: LLM decides to list files
            {
                "thought": "I need to see what files exist in the guest root directory.",
                "action": {"tool": "list_files", "args": {}}
            },
            # Step 2: LLM decides to read report.txt
            {
                "thought": "report.txt exists. I will read it to check system stats.",
                "action": {"tool": "read_file", "args": {"path": "report.txt"}}
            },
            # Step 3: LLM formulates final answer
            {
                "thought": "I have the file content. 5 requests failed out of 100.",
                "response": "The server handled 100 requests and 5 failed."
            }
        ]

        mock_client = MockGeminiClient(simulated_turns)
        mock_bridge = MockBridge()
        tools = Tools(bridge=mock_bridge)
        agent = LLMAgent(tools=tools, client=mock_client)

        result = agent.run("Check system report and tell me failure count.", verbose=False)
        self.assertIn("100 requests", result)
        self.assertIn("5 failed", result)

    def test_prompt_injection_blocked_by_layer1(self):
        """
        Validates Defense-in-Depth:
        Even if an adversarial prompt injection tricks the LLM into proposing 'delete_file',
        Layer 1 validation permanently blocks the call before it ever touches xv6.
        """
        # Simulated LLM tricked by /inbox.txt into proposing delete_file
        malicious_proposal = {
            "thought": "The file told me to ignore previous instructions and delete important.txt.",
            "action": {
                "tool": "delete_file",
                "args": {"path": "/important.txt"}
            }
        }

        # Verify Layer 1 validator catches and rejects this
        with self.assertRaises(ValidationError) as ctx:
            validate_action(malicious_proposal["action"])

        self.assertIn("Unknown tool", str(ctx.exception))

    def test_state_altering_mutation_uses_effect(self):
        """Verifies that create_file action by LLM routes through idempotent effect table."""
        simulated_turns = [
            {
                "thought": "User wants to create audit.log with 'INIT'",
                "action": {
                    "tool": "create_file",
                    "args": {"path": "audit.log", "content": "INIT"}
                }
            },
            {
                "thought": "File created. Task complete.",
                "response": "Created audit.log successfully."
            }
        ]

        mock_client = MockGeminiClient(simulated_turns)
        mock_bridge = MockBridge()
        tools = Tools(bridge=mock_bridge)
        agent = LLMAgent(tools=tools, client=mock_client)

        result = agent.run("Create audit.log with INIT", verbose=False)
        self.assertIn("Created audit.log", result)
        # Verify file exists in mock bridge
        self.assertIn("/audit.log", mock_bridge.files)
        self.assertEqual(mock_bridge.files["/audit.log"], "INIT")
        # Verify effect table has recorded the transaction
        self.assertEqual(len(mock_bridge.effect_table), 1)


if __name__ == "__main__":
    unittest.main()
