"""
Interactive Agent Session REPL
Course: CSL3030 Operating Systems Lab, IIT Jodhpur

Runs a persistent interactive host-to-xv6 agent session in the terminal.
Usage:
    # Rule-based agent with live QEMU
    python3 Agent/interactive_agent.py

    # LLM-powered agent with Google Gemini
    python3 Agent/interactive_agent.py --llm

    # LLM-powered agent with offline mock filesystem
    python3 Agent/interactive_agent.py --llm --mock
"""

import argparse
import os
import sys
from typing import Any, Dict

try:
    from .tools import TOOLS, Tools, MockBridge, ValidationError, validate_action
    from .agent import Agent
    from .bridge import QEMUBridge
    from .gemini_client import GeminiClient
    from .llm_agent import LLMAgent
except ImportError:
    from tools import TOOLS, Tools, MockBridge, ValidationError, validate_action
    from agent import Agent
    from bridge import QEMUBridge
    from gemini_client import GeminiClient
    from llm_agent import LLMAgent


def parse_action(request: str) -> Dict[str, Any]:
    """Inspects how the deterministic planner maps a request into an action."""
    trimmed = request.strip()
    if trimmed.startswith("list"):
        return {"tool": "list_files", "args": {}}
    elif trimmed.startswith("read "):
        path = trimmed[len("read "):].strip()
        return {"tool": "read_file", "args": {"path": path}}
    elif trimmed.startswith("create "):
        rest = trimmed[len("create "):].strip()
        parts = rest.split(maxsplit=1)
        path = parts[0]
        content = parts[1] if len(parts) > 1 else ""
        return {"tool": "create_file", "args": {"path": path, "content": content}}
    elif trimmed.startswith("append "):
        rest = trimmed[len("append "):].strip()
        parts = rest.split(maxsplit=1)
        if len(parts) < 2:
            return {}
        return {"tool": "append_file", "args": {"path": parts[0], "content": parts[1]}}
    elif trimmed.startswith("summarize "):
        text = trimmed[len("summarize "):].strip()
        return {"tool": "summarize", "args": {"text": text}}
    else:
        return {}


def run_interactive_session(
    use_mock: bool = False,
    use_llm: bool = False,
    api_key: str = "",
    model_name: str = "",
    timeout: int = 10,
    verbose: bool = True
):
    print("=" * 75)
    mode_str = "Google Gemini LLM Agent" if use_llm else "Rule-Based Deterministic Agent"
    print(f"     CSL3030: Interactive xv6 AI Agent Session ({mode_str})     ")
    print("  Type 'help' for examples, 'tools' for schema, or 'exit' to quit. ")
    print("=" * 75)

    if use_mock:
        print("[Bridge] Mode: MOCK (Offline simulated guest filesystem)")
        bridge = MockBridge()
    else:
        print("[Bridge] Mode: LIVE (Spawning persistent xv6 inside QEMU)...")
        try:
            bridge = QEMUBridge(timeout=timeout)
            bridge.start(boot_timeout=15)
            print("[Bridge] xv6 booted successfully! Connected to guest shell.")
        except Exception as e:
            print(f"[!] Error starting QEMU bridge: {e}")
            print("Tip: Run with --mock for offline mode without QEMU.")
            return

    tools = Tools(bridge=bridge)

    if use_llm:
        key = api_key or os.environ.get("GEMINI_API_KEY", "").strip()
        if not key:
            print("\n[!] GEMINI_API_KEY environment variable is not set.")
            try:
                key = input("Enter your Google Gemini API Key: ").strip()
            except (KeyboardInterrupt, EOFError):
                print("\nExiting.")
                return
        chosen_model = model_name or "gemini-flash-lite-latest"
        client = GeminiClient(api_key=key, model=chosen_model)
        agent = LLMAgent(tools=tools, client=client)
        print(f"[LLM] Connected to Gemini model: {chosen_model}\n")
    else:
        agent = Agent(tools=tools)

    print("Ready for requests. Try natural language instructions, e.g.:")
    if use_llm:
        print("  - 'List all files and check what is in report.txt'")
        print("  - 'Create a log file named audit.txt with System initialized'")
        print("  - 'Read inbox.txt and summarize the contents'")
    else:
        print("  - 'list', 'read README', or 'create hello.txt world'")
    print()

    try:
        while True:
            try:
                user_input = input("Agent> ").strip()
            except (KeyboardInterrupt, EOFError):
                print("\n")
                break

            if not user_input:
                continue

            if user_input.lower() in ("exit", "quit", "q"):
                break

            if user_input.lower() == "help":
                print("\nAvailable Commands & Examples:")
                print("  Natural language goals: 'List files and summarize report.txt'")
                print("  create <file> [text]  : Create file via idempotent effect syscall")
                print("  append <file> <text>  : Append to file via idempotent effect syscall")
                print("  tools                 : Show registered tool schema")
                print("  exit / quit           : Shut down QEMU and exit\n")
                continue

            if user_input.lower() == "tools":
                print("\nRegistered Tools in Schema:")
                for name, info in TOOLS.items():
                    print(f"  - {name}: required={info['required']}, props={list(info.get('properties', {}).keys())}")
                print()
                continue

            if use_llm:
                # Run through Gemini LLM Agent with multi-step ReAct loop
                result = agent.run(user_input, verbose=verbose)
                print(f"\n[Result]\n{result}\n")
            else:
                # Deterministic proposal step
                action = parse_action(user_input)
                if verbose:
                    if action:
                        print(f"[*] Proposed Action : {action}")
                    else:
                        print(f"[*] Proposed Action : None (Unknown natural language intent)")

                if not action:
                    print("[!] Result          : Unsupported request (Tip: Run with --llm for open natural language!)\n")
                    continue

                try:
                    validate_action(action)
                    if verbose:
                        print("[*] Layer 1 Defense : Validated successfully!")
                    obs = tools.execute(action)
                    print(f"[*] Guest Output:\n{obs.strip()}\n")
                except ValidationError as ve:
                    print(f"[!] Layer 1 Defense : BLOCKED! {ve}\n")

    finally:
        print("[Bridge] Closing session...")
        if not use_mock and isinstance(bridge, QEMUBridge):
            bridge.close()
        print("[Bridge] Session closed cleanly.")


def main():
    parser = argparse.ArgumentParser(description="Interactive xv6 AI Agent Session")
    parser.add_argument("--mock", action="store_true", help="Use offline MockBridge instead of booting QEMU")
    parser.add_argument("--llm", "--gemini", dest="llm", action="store_true", help="Use Google Gemini LLM agent")
    parser.add_argument("--key", type=str, default="", help="Google Gemini API key")
    parser.add_argument("--model", type=str, default="gemini-flash-lite-latest", help="Gemini model name (default: gemini-flash-lite-latest)")
    parser.add_argument("--timeout", type=int, default=10, help="Command timeout in seconds (default: 10)")
    parser.add_argument("--quiet", action="store_true", help="Suppress internal action proposal logs")
    args = parser.parse_args()

    run_interactive_session(
        use_mock=args.mock,
        use_llm=args.llm,
        api_key=args.key,
        model_name=args.model,
        timeout=args.timeout,
        verbose=not args.quiet
    )


if __name__ == "__main__":
    main()
