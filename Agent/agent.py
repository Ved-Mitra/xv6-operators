"""
Deterministic Agent (Milestone C)
Course: CSL3030 Operating Systems Lab, IIT Jodhpur

Implements the rule-based Agent class that parses natural language requests,
creates structured tool calls, validates them via validate_action(),
and returns observations from the tool dispatcher.
"""

from typing import Any, Dict

try:
    from .tools import Tools, ValidationError, validate_action
except ImportError:
    from tools import Tools, ValidationError, validate_action


class Agent:
    """
    Deterministic, rule-based AI agent.
    Proves the tool interface and host-to-guest execution flow
    independently before introducing an LLM.
    """
    def __init__(self, tools: Tools):
        self.tools = tools

    def run(self, request: str) -> str:
        """
        Executes the agent control loop for a given natural language request:
        1. Formulates a structured action proposal.
        2. Enforces Layer 1 validation.
        3. Executes the action and returns the observation.
        """
        if not isinstance(request, str):
            return "Unsupported request: Input must be a string"

        trimmed = request.strip()

        if trimmed.startswith("list"):
            action: Dict[str, Any] = {"tool": "list_files", "args": {}}
        elif trimmed.startswith("read "):
            path = trimmed[len("read "):].strip()
            action = {"tool": "read_file", "args": {"path": path}}
        else:
            return "Unsupported request"

        try:
            validate_action(action)
            return self.tools.execute(action)
        except ValidationError as e:
            return f"Validation error: {e}"

