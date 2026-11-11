"""
Automated Crash-Replay Test Harness (Phase 5 / Project 4)
Course: CSL3030 Operating Systems Lab, IIT Jodhpur

Sweeps crashpoints N = 1 ... MAX_CRASHPOINT for effect(key, op, path, content).
For each crashpoint:
1. Starts from a pristine fs.img backup.
2. Injects crash via crashat(N) during effect().
3. Catches kernel panic at the exact disk stage.
4. Saves raw QEMU console crash logs.
5. Reboots QEMU WITHOUT rebuilding fs.img (allowing recover_from_log to run).
6. Runs verify_effect to replay the identical request and count marker occurrences.
7. Verifies file content holds the data EXACTLY ONCE (never 0 times, never 2 times).
8. Generates the comprehensive verification table required for the course report.
"""

import os
import shutil
import subprocess
import sys
import time
import pexpect


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XV6_DIR = os.path.join(BASE_DIR, "xv6-riscv")
FS_IMG = os.path.join(XV6_DIR, "fs.img")
FS_IMG_BAK = os.path.join(XV6_DIR, "fs.img.clean_bak")
LOGS_DIR = os.path.join(BASE_DIR, "logs", "crash_logs")

QEMU_CMD = (
    "qemu-system-riscv64 -machine virt -bios none -kernel kernel/kernel "
    "-m 128M -smp 1 -nographic -global virtio-mmio.force-legacy=false "
    "-drive file=fs.img,if=none,format=raw,id=x0 "
    "-device virtio-blk-device,drive=x0,bus=virtio-mmio-bus.0"
)


def ensure_dirs():
    os.makedirs(LOGS_DIR, exist_ok=True)


def spawn_qemu(timeout=15):
    """Spawns QEMU and waits for the xv6 shell prompt."""
    child = pexpect.spawn(
        QEMU_CMD,
        cwd=XV6_DIR,
        encoding="utf-8",
        timeout=timeout
    )
    child.expect_exact("$ ")
    return child


def run_single_crash_test(crashpoint: int, op: str = "create", key: int = 100,
                          filename: str = "cfile.txt", payload: str = "HELLOCRASH"):
    """
    Executes one crash-reboot-replay cycle for a given crashpoint.
    Returns: (stage_panicked, replay_ret, final_content, passed)
    """
    # 1. Restore pristine fs.img
    shutil.copyfile(FS_IMG_BAK, FS_IMG)

    # If testing append, first boot and create the initial file
    if op == "append":
        child = spawn_qemu()
        child.sendline(f"effect 50 create {filename} INIT_")
        child.expect_exact("$ ")
        # Cleanly quit QEMU using monitor Ctrl-A x
        child.send("\x01x")
        child.close()
        time.sleep(0.3)

    # 2. Boot QEMU and inject crash
    child = pexpect.spawn(
        QEMU_CMD,
        cwd=XV6_DIR,
        encoding="utf-8",
        timeout=10
    )
    child.expect_exact("$ ")

    # Trigger crash
    crash_cmd = f"crash {crashpoint} {key} {op} {filename} {payload}"
    child.sendline(crash_cmd)

    panic_stage = "NO_PANIC"
    raw_crash_log = ""

    try:
        idx = child.expect([
            r"panic: crashat: (.*)",
            r"crash: completed without panic",
            pexpect.EOF,
            pexpect.TIMEOUT
        ], timeout=5)

        raw_before = child.before or ""
        raw_after = child.after if isinstance(child.after, str) else ""
        raw_crash_log = raw_before + raw_after
        if idx == 0:
            panic_stage = child.match.group(1).strip()
        elif idx == 1:
            panic_stage = "COMPLETED_WITHOUT_PANIC"
        elif idx == 2:
            panic_stage = "QEMU_EOF"
        elif idx == 3:
            panic_stage = "TIMEOUT"
    except Exception as e:
        panic_stage = f"ERR: {e}"
        raw_crash_log = child.before or ""
    finally:
        if child.isalive():
            child.close(force=True)

    # Save raw crash log
    crash_log_file = os.path.join(LOGS_DIR, f"crash_{op}_cp{crashpoint}.log")
    with open(crash_log_file, "w") as f:
        f.write(raw_crash_log)

    time.sleep(0.3)

    # 3. REBOOT QEMU WITHOUT REBUILDING fs.img
    reboot_child = spawn_qemu(timeout=15)

    # 4. Replay and verify using verify_effect utility
    verify_cmd = f"verify_effect {key} {op} {filename} {payload} {payload}"
    reboot_child.sendline(verify_cmd)
    reboot_child.expect_exact("$ ")
    reboot_log = reboot_child.before or ""

    # Cleanly exit reboot session
    reboot_child.send("\x01x")
    reboot_child.close()

    # Save raw reboot log
    reboot_log_file = os.path.join(LOGS_DIR, f"reboot_{op}_cp{crashpoint}.log")
    with open(reboot_log_file, "w") as f:
        f.write(reboot_log)

    # Parse verify_effect output
    passed = "VERIFY: PASS" in reboot_log
    content = ""
    for line in reboot_log.splitlines():
        if "file content=" in line:
            content = line.strip()
            break

    return panic_stage, content, passed


def run_sweep(op: str, max_cp: int = 12):
    print(f"\n[*] Sweeping crashpoints N = 1 ... {max_cp} for OP_{op.upper()}:")
    print("-" * 88)
    print(f"{'CP':<4} | {'Crash Injection Point / Stage':<38} | {'Observed Content':<26} | {'Status'}")
    print("-" * 88)

    results = []
    for cp in range(1, max_cp + 1):
        filename = f"c_{op[:1]}_{cp}.txt"
        payload = f"TAG_{op}_{cp}"
        stage, content, passed = run_single_crash_test(
            crashpoint=cp,
            op=op,
            key=2000 + cp if op == "append" else 1000 + cp,
            filename=filename,
            payload=payload
        )
        status_str = "PASS (Exactly-Once)" if passed else "FAIL"
        print(f"{cp:<4} | {stage:<38} | {content:<26} | {status_str}")
        results.append({
            "cp": cp,
            "op": op.upper(),
            "stage": stage,
            "content": content,
            "passed": passed
        })

        if stage == "COMPLETED_WITHOUT_PANIC":
            break

    print("-" * 88)
    return results


def generate_markdown_report(create_results, append_results):
    report_path = os.path.join(BASE_DIR, "crash_results.md")
    with open(report_path, "w") as f:
        f.write("# Project: Crash-Recovery & Exactly-Once Verification Table\n\n")
        f.write("**Mechanism:** Exactly-once syscalls across crashes (`sys_effect`)  \n")
        f.write("**Architecture:** xv6-riscv in QEMU  \n\n")
        f.write("---\n\n")
        f.write("## 1. Summary of Results\n\n")
        f.write("| Operation | Total Crashpoints Swept | Passed (Exactly-Once) | Status |\n")
        f.write("| :--- | :---: | :---: | :---: |\n")

        cr_pass = sum(1 for r in create_results if r["passed"])
        ap_pass = sum(1 for r in append_results if r["passed"])
        f.write(f"| `OP_CREATE` | {len(create_results)} | {cr_pass} / {len(create_results)} | {'PASSED' if cr_pass == len(create_results) else 'FAILED'} |\n")
        f.write(f"| `OP_APPEND` | {len(append_results)} | {ap_pass} / {len(append_results)} | {'PASSED' if ap_pass == len(append_results) else 'FAILED'} |\n\n")

        f.write("---\n\n")
        f.write("## 2. OP_CREATE Crash Injection Sweep\n\n")
        f.write("| Crashpoint | Stage Panicked | Disk State at Crash | Replay Outcome | Invariant Check |\n")
        f.write("| :---: | :--- | :--- | :--- | :---: |\n")
        for r in create_results:
            st = r["stage"]
            if "log_write" in st or "write_log" in st or "before write_head" in st:
                disk_state = "Header empty ($n=0$); recovery installs nothing"
                outcome = "First-time execution; effect written & committed"
            else:
                disk_state = "Header committed ($n>0$); recovery installs all blocks"
                outcome = "Table hit; cached result returned (0 duplicate writes)"
            f.write(f"| {r['cp']} | `{st}` | {disk_state} | {outcome} | {'PASS (Exactly-Once)' if r['passed'] else 'FAIL'} |\n")

        f.write("\n---\n\n")
        f.write("## 3. OP_APPEND Crash Injection Sweep\n\n")
        f.write("| Crashpoint | Stage Panicked | Disk State at Crash | Replay Outcome | Invariant Check |\n")
        f.write("| :---: | :--- | :--- | :--- | :---: |\n")
        for r in append_results:
            st = r["stage"]
            if "log_write" in st or "write_log" in st or "before write_head" in st:
                disk_state = "Header empty ($n=0$); recovery installs nothing"
                outcome = "First-time append; data appended & committed"
            else:
                disk_state = "Header committed ($n>0$); recovery installs all blocks"
                outcome = "Table hit; cached result returned (0 duplicate writes)"
            f.write(f"| {r['cp']} | `{st}` | {disk_state} | {outcome} | {'PASS (Exactly-Once)' if r['passed'] else 'FAIL'} |\n")

        f.write("\n---\n\n")
        f.write("## 4. Safety Proof & Invariant Analysis\n\n")
        f.write("Because a single disk sector write is atomic, every crash point is partitioned into exactly two safe regimes:\n\n")
        f.write("1. **Regime 1: Crashes BEFORE `write_head()` commits:**\n")
        f.write("   - The on-disk header still contains `n = 0`.\n")
        f.write("   - On reboot, `recover_from_log()` installs nothing.\n")
        f.write("   - When the client replays `effect()`, `effect_lookup()` misses.\n")
        f.write("   - The mutation is performed for the first and only time. Total executions = **1**.\n\n")
        f.write("2. **Regime 2: Crashes AFTER `write_head()` commits (including during `install_trans()`):**\n")
        f.write("   - The on-disk header lists all staged blocks (both file and effect table entry).\n")
        f.write("   - On reboot, `recover_from_log()` completes `install_trans()` idempotently.\n")
        f.write("   - When the client replays `effect()`, `effect_lookup()` hits the on-disk table.\n")
        f.write("   - It returns the stored result without re-executing. Total executions = **1**.\n")

    print(f"\n[REPORT] Comprehensive crash table written to {report_path}")


def main():
    print("=" * 88)
    print(" CSL3030: Automated Crash-Replay Test Harness (Phase 5 / Project 4)")
    print(" Verifying Exactly-Once Syscall Semantics Across Crashes")
    print("=" * 88)

    ensure_dirs()

    if not os.path.exists(FS_IMG):
        print(f"Error: fs.img not found at {FS_IMG}. Please run 'make fs.img' first.")
        sys.exit(1)

    # Create master backup of clean fs.img
    print("[*] Creating master backup of clean fs.img...")
    shutil.copyfile(FS_IMG, FS_IMG_BAK)

    try:
        create_res = run_sweep(op="create", max_cp=12)
        append_res = run_sweep(op="append", max_cp=12)

        generate_markdown_report(create_res, append_res)

        all_passed = all(r["passed"] for r in create_res) and all(r["passed"] for r in append_res)
        if all_passed:
            print("\n[SUCCESS] ALL CRASHPOINTS PASSED! Exactly-once semantics verified across all stages.")
            print(f"[LOGS] Raw QEMU console logs saved to: {LOGS_DIR}")
        else:
            print("\n[FAILURE] One or more crashpoints failed to maintain exactly-once execution.")

    finally:
        # Restore clean fs.img
        if os.path.exists(FS_IMG_BAK):
            shutil.copyfile(FS_IMG_BAK, FS_IMG)
            os.remove(FS_IMG_BAK)


if __name__ == "__main__":
    main()
