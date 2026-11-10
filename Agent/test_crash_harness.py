"""
Automated Crash-Replay Test Harness

Sweeps crashpoints N = 1 ... MAX_CRASHPOINT for effect(key, op, path, content).
For each crashpoint:
1. Starts from a clean fs.img.
2. Injects crash via crashat(N) during effect().
3. Catches kernel panic.
4. Reboots QEMU WITHOUT rebuilding fs.img (so recovery can run).
5. Replays the identical effect() request.
6. Verifies file content holds the data EXACTLY ONCE (never 0 times, never 2 times).
7. Outputs verification table required for course report.
"""

import os
import shutil
import subprocess
import sys
import time
import pexpect


XV6_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "xv6-riscv")
FS_IMG = os.path.join(XV6_DIR, "fs.img")
FS_IMG_BAK = os.path.join(XV6_DIR, "fs.img.clean_bak")

QEMU_CMD = (
    "qemu-system-riscv64 -machine virt -bios none -kernel kernel/kernel "
    "-m 128M -smp 1 -nographic -global virtio-mmio.force-legacy=false "
    "-drive file=fs.img,if=none,format=raw,id=x0 "
    "-device virtio-blk-device,drive=x0,bus=virtio-mmio-bus.0"
)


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
                          filename: str = "crash_test.txt", payload: str = "HELLOCRASH"):
    """
    Executes one crash-reboot-replay cycle for a given crashpoint.
    Returns: (stage_panicked, replay_ret, final_content, passed)
    """
    # Restore pristine fs.img
    shutil.copyfile(FS_IMG_BAK, FS_IMG)

    # If testing append, first boot and create the initial file
    if op == "append":
        child = spawn_qemu()
        child.sendline(f"effect 50 create {filename} INIT_")
        child.expect_exact("$ ")
        # Cleanly quit QEMU using monitor Ctrl-A x
        child.send("\x01x")
        child.close()
        time.sleep(0.5)

    # Boot QEMU and inject crash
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
    try:
        # Expect panic from log.c
        idx = child.expect([
            r"panic: crashat: (.*)",
            r"crash: completed without panic",
            pexpect.EOF,
            pexpect.TIMEOUT
        ], timeout=5)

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
    finally:
        if child.isalive():
            child.close(force=True)

    time.sleep(0.5)

    # REBOOT QEMU WITHOUT REBUILDING fs.img
    reboot_child = spawn_qemu(timeout=15)

    # Replay identical request
    replay_cmd = f"effect {key} {op} {filename} {payload}"
    reboot_child.sendline(replay_cmd)
    reboot_child.expect_exact("$ ")
    replay_output = reboot_child.before or ""

    # Check file content
    reboot_child.sendline(f"cat {filename}")
    reboot_child.expect_exact("$ ")
    cat_output = (reboot_child.before or "").strip()

    # Cleanly exit reboot session
    reboot_child.send("\x01x")
    reboot_child.close()

    # Parse cat output
    lines = [l.replace("\r", "").strip() for l in cat_output.splitlines() if l.strip()]
    content = lines[-1] if lines else ""

    # Verify Exactly-Once semantics
    # Payload must appear exactly once
    occurrences = content.count(payload)
    passed = (occurrences == 1)

    return panic_stage, replay_output.strip().splitlines()[-1] if replay_output else "", content, passed


def main():
    print("=" * 80)
    print(" CSL3030: Automated Crash-Replay Test Harness (Phase 5 / Project 4)")
    print(" Verifying Exactly-Once Syscall Semantics Across Crashes")
    print("=" * 80)

    if not os.path.exists(FS_IMG):
        print(f"Error: fs.img not found at {FS_IMG}. Please run 'make fs.img' first.")
        sys.exit(1)

    # Create master backup of clean fs.img
    print("[*] Creating master backup of clean fs.img...")
    shutil.copyfile(FS_IMG, FS_IMG_BAK)

    results = []
    print("\n[*] Sweeping crashpoints N = 1 ... 12 for OP_CREATE:")
    print("-" * 80)
    print(f"{'CP':<4} | {'Crash Injection Point / Stage':<35} | {'File Content':<18} | {'Status'}")
    print("-" * 80)

    for cp in range(1, 13):
        stage, replay_out, content, passed = run_single_crash_test(
            crashpoint=cp,
            op="create",
            key=1000 + cp,
            filename=f"cfile_{cp}.txt",
            payload="EXACTLY_ONCE"
        )
        status_str = "PASS (Exactly-Once)" if passed else "FAIL"
        print(f"{cp:<4} | {stage:<35} | {content:<18} | {status_str}")
        results.append((cp, stage, content, passed))

        # Stop sweeping if we reached beyond the last write of the transaction
        if stage == "COMPLETED_WITHOUT_PANIC":
            break

    print("-" * 80)
    all_passed = all(r[3] for r in results)
    if all_passed:
        print("[SUCCESS] All crash points verified! File holds data exactly once across every crash.")
    else:
        print("[FAILURE] One or more crash points violated exactly-once semantics.")

    # Cleanup backup
    if os.path.exists(FS_IMG_BAK):
        shutil.copyfile(FS_IMG_BAK, FS_IMG)
        os.remove(FS_IMG_BAK)


if __name__ == "__main__":
    main()
