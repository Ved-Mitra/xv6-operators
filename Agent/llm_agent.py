"""
Autonomous LLM Agent (ReAct Loop) for xv6
Course: CSL3030 Operating Systems Lab, IIT Jodhpur

Executes the autonomous loop:
Prompt -> LLM Proposes Action -> Layer 1 Schema Validation -> Tool Execution -> Observation Feedback -> LLM Answer.
Guarantees defense-in-depth:
- Layer 1 rejects unknown tools and malicious paths before QEMU.
- Kernel effect system call guarantees exactly-once file mutations.
"""

import json
from typing import Any, Dict, List, Optional

try:
    from .tools import Tools, ValidationError, validate_action
    from .gemini_client import GeminiClient
    from .llm_planner import LLMPlanner
except ImportError:
    from tools import Tools, ValidationError, validate_action
    from gemini_client import GeminiClient
    from llm_planner import LLMPlanner


class LLMAgent:
    """
    Autonomous LLM Agent with ReAct loop and defense-in-depth security.
    """

    def __init__(
        self,
        tools: Tools,
        client: Optional[GeminiClient] = None,
        max_steps: int = 6
    ):
        self.tools = tools
        self.client = client or GeminiClient()
        self.planner = LLMPlanner(self.client)
        self.max_steps = max_steps

    def run(self, request: str, verbose: bool = True) -> str:
        """
        Runs the agent control loop for the user's natural language goal.
        Uses single-context ReAct trace to ensure 100% stability across all LLM models.
        """
        if not self.client.is_configured():
            return "Error: API key is not configured! Please provide an API key."

        trace: List[Dict[str, str]] = []

        if verbose:
            print(f"\n[Agent] Starting goal: '{request}'")

        for step in range(1, self.max_steps + 1):
            if verbose:
                print(f"\n--- [Step {step}/{self.max_steps}] Calling LLM Planner ---")

            # Format the entire execution trace so far into the prompt
            prompt_parts = [f"User Goal: {request}"]
            if trace:
                prompt_parts.append("\nExecution Steps & Observations So Far:")
                for i, t in enumerate(trace, 1):
                    prompt_parts.append(
                        f"Step {i}:\n"
                        f"- Thought: {t.get('thought', '')}\n"
                        f"- Action: {t.get('action_str', '')}\n"
                        f"- Observation: {t.get('observation', '')}"
                    )
                prompt_parts.append("\nBased on these observations, decide what to do next. If the user's goal is complete, return a 'response'.")

            prompt_text = "\n".join(prompt_parts)
            history = [{"role": "user", "text": prompt_text}]

            try:
                proposal = self.planner.propose(history)
            except Exception as e:
                err_msg = f"LLM Planner failed: {e}"
                if verbose:
                    print(f"[!] {err_msg}")
                return err_msg

            thought = proposal.get("thought", "")
            if verbose and thought:
                print(f"[Thought] {thought}")

            # Case A: Model has completed the task and provided a final answer
            if "response" in proposal:
                response = proposal["response"]
                if verbose:
                    print(f"[Final Answer] {response}")
                return response

            # Case B: Model proposed an action
            action = proposal.get("action")
            if not action or not isinstance(action, dict):
                trace.append({
                    "thought": thought,
                    "action_str": "None",
                    "observation": "Error: Response was missing an 'action' or 'response' field."
                })
                continue

            tool_name = action.get("tool", "unknown")
            args = action.get("args", {})
            action_str = f"{tool_name}({args})"

            if verbose:
                print(f"[Proposed Action] {action_str}")

            # Layer 1: Validate proposed action before dispatching to guest
            try:
                validate_action(action)
                if verbose:
                    print("[Layer 1 Validator] Action VALIDATED successfully.")
            except ValidationError as val_err:
                err_str = f"Layer 1 Validation Error: {val_err}"
                if verbose:
                    print(f"[Layer 1 Security Violation] {err_str}")
                trace.append({
                    "thought": thought,
                    "action_str": action_str,
                    "observation": f"{err_str}. Please choose an approved tool or summarize."
                })
                continue

            # Execute validated action in guest or mock environment
            try:
                observation = self.tools.execute(action)
            except Exception as exec_err:
                observation = f"Execution error: {exec_err}"

            if verbose:
                print(f"[Observation]\n{observation.strip()}")

            # Record turn in trace for next step
            trace.append({
                "thought": thought,
                "action_str": action_str,
                "observation": observation.strip()
            })

        return "Agent stopped: Reached maximum allowed planning steps."

