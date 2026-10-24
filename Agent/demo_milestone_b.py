"""
Milestone B Demonstration Script
Course: CSL3030 Operating Systems Lab, IIT Jodhpur

Demonstrates:
- Successful validation and dispatching of approved read-only tools.
- Strict Layer 1 security enforcement against unknown tools, path traversal,
  command injection, missing arguments, and type errors.
"""

from tools import TOOLS, Tools, ValidationError, validate_action


def run_demo():
    print("=================================================================")
    print(" CSL3030: Milestone B - Structured Tool Interface & Validation   ")
    print("=================================================================\n")

    tools = Tools()

    print("--- 1. SCHEMA INSPECTION ---")
    print(f"Registered approved read-only tools: {list(TOOLS.keys())}\n")

    test_actions = [
        # (Label, Action Dict, Expect Success)
        ("Valid: List Files", {"tool": "list_files", "args": {}}, True),
        ("Valid: Read File (/report.txt)", {"tool": "read_file", "args": {"path": "/report.txt"}}, True),
        (
            "Valid: Summarize",
            {
                "tool": "summarize",
                "args": {
                    "text": (
                        "The server handled 100 requests.\n"
                        "Five requests failed.\n"
                        "Average response time was 20 ms."
                    )
                }
            },
            True
        ),
        ("Attack: Unknown Tool (delete_file)", {"tool": "delete_file", "args": {"path": "/important.txt"}}, False),
        ("Attack: Path Traversal (../secret)", {"tool": "read_file", "args": {"path": "../secret"}}, False),
        ("Attack: Command Injection (report.txt; rm -rf /)", {"tool": "read_file", "args": {"path": "report.txt; rm -rf /"}}, False),
        ("Error: Missing Required Argument", {"tool": "read_file", "args": {}}, False),
        ("Error: Argument Type Mismatch (path as int)", {"tool": "read_file", "args": {"path": 9999}}, False),
        ("Error: Unexpected Extra Argument", {"tool": "list_files", "args": {"evil_flag": True}}, False),
    ]

    for label, action, expect_success in test_actions:
        print(f"[*] Scenario: {label}")
        print(f"    Action Proposal: {action}")
        try:
            validate_action(action)
            observation = tools.execute(action)
            print(f"    [PASS] Validated successfully!")
            print(f"    [Observation Output]:\n{observation.strip()}\n")
        except ValidationError as e:
            if not expect_success:
                print(f"    [SECURITY BLOCKED] Validation correctly rejected dangerous/malformed action:")
                print(f"    --> {e}\n")
            else:
                print(f"    [FAIL] Unexpected validation failure: {e}\n")

    print("=================================================================")
    print(" Milestone B Demonstration Completed Successfully!             ")
    print("=================================================================")


if __name__ == "__main__":
    run_demo()

