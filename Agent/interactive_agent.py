"""
Interactive Agent Session REPL
Course: CSL3030 Operating Systems Lab, IIT Jodhpur

Runs a persistent interactive host-to-xv6 agent session in the terminal.
Usage:
    python3 Agent/interactive_agent.py          # Connects to live xv6 QEMU
    python3 Agent/interactive_agent.py --mock   # Offline testing with MockBridge
"""

import argparse
import sys
from typing import Any, Dict

try:
    from .tools import TOOLS, Tools, MockBridge, ValidationError, validate_action
    from .agent import Agent
    from .bridge import QEMUBridge
except ImportError:
    from tools import TOOLS, Tools, MockBridge, ValidationError, validate_action
    from agent import Agent
    from bridge import QEMUBridge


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


def run_interactive_session(use_mock: bool = False, timeout: int = 10, verbose: bool = True):
    print("=" * 70)
    print("     CSL3030: Interactive xv6 AI Agent Session (Host <-> Guest)     ")
    print("  Type 'help' for examples, 'tools' for schema, or 'exit' to quit. ")
    print("=" * 70)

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
    agent = Agent(tools=tools)

    print("\nReady for requests. Try: 'list', 'read README', or 'read report.txt'\n")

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
                print("  list                       - List files in xv6 guest directory")
                print("  read <filename>            - Read file from xv6 (e.g. 'read README')")
                print("  create <filename> [text]   - Create file via idempotent effect syscall")
                print("  append <filename> <text>   - Append to file via idempotent effect syscall")
                print("  summarize <text>           - Safe host-side summary of text")
                print("  tools                      - Show registered tool schema")
                print("  exit / quit                - Shut down QEMU and exit\n")
                continue

            if user_input.lower() == "tools":
                print("\nRegistered Tools in Schema:")
                for name, info in TOOLS.items():
                    print(f"  - {name}: required={info['required']}, props={list(info.get('properties', {}).keys())}")
                print()
                continue

            # Deterministic proposal step
            action = parse_action(user_input)

            if verbose:
                if action:
                    print(f"[*] Proposed Action : {action}")
                else:
                    print(f"[*] Proposed Action : None (Unknown natural language intent)")

            # Run through Agent and display output
            if not action:
                print("[!] Result          : Unsupported request\n")
                continue

            # Validate before execution for clear visual inspection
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
    parser.add_argument("--timeout", type=int, default=10, help="Command timeout in seconds (default: 10)")
    parser.add_argument("--quiet", action="store_true", help="Suppress internal action proposal logs")
    args = parser.parse_args()

    run_interactive_session(use_mock=args.mock, timeout=args.timeout, verbose=not args.quiet)


if __name__ == "__main__":
    main()

