"""
QEMU Serial-Console Bridge (Milestone D)
Course: CSL3030 Operating Systems Lab, IIT Jodhpur

Connects the host-side Python Agent to an xv6 guest running inside QEMU.
- Spawns and manages a persistent QEMU guest session.
- Submits approved fixed commands over the pseudo-terminal.
- Waits for completion via shell prompt boundary synchronization ('$ ').
- Captures observations cleanly, handling chunked reads and prompt artifacts.
- Detects timeouts and errors without hanging or faking success.
"""

import os
import pexpect
from typing import Optional


class QEMUBridge:
    """
    Persistent QEMU console bridge.
    Maintains a single running xv6 guest across multiple agent prompts.
    """
    def __init__(
        self,
        xv6_dir: Optional[str] = None,
        timeout: int = 10,
        prompt: str = "$ "
    ):
        # Locate xv6-riscv directory relative to this file if not provided
        if xv6_dir is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            xv6_dir = os.path.join(base_dir, "xv6-riscv")

        self.xv6_dir = xv6_dir
        self.timeout = timeout
        self.prompt = prompt
        self.child: Optional[pexpect.spawn] = None
        self.is_running = False

    def start(self, boot_timeout: int = 15) -> None:
        """
        Launches the QEMU process and waits for xv6 to boot up to the shell prompt.
        """
        if self.is_running and self.child is not None and self.child.isalive():
            return

        kernel_path = os.path.join(self.xv6_dir, "kernel", "kernel")
        fs_path = os.path.join(self.xv6_dir, "fs.img")

        if not os.path.exists(kernel_path):
            raise FileNotFoundError(f"xv6 kernel binary not found at '{kernel_path}'. Did you run 'make'?")
        if not os.path.exists(fs_path):
            raise FileNotFoundError(f"xv6 fs.img not found at '{fs_path}'. Did you run 'make fs.img'?")

        qemu_cmd = (
            "qemu-system-riscv64 -machine virt -bios none -kernel kernel/kernel "
            "-m 128M -smp 1 -nographic -global virtio-mmio.force-legacy=false "
            "-drive file=fs.img,if=none,format=raw,id=x0 "
            "-device virtio-blk-device,drive=x0,bus=virtio-mmio-bus.0"
        )

        try:
            self.child = pexpect.spawn(
                qemu_cmd,
                cwd=self.xv6_dir,
                encoding="utf-8",
                timeout=boot_timeout
            )
            # Wait for xv6 to complete boot and display the shell prompt
            self.child.expect_exact(self.prompt)
            self.is_running = True
        except pexpect.TIMEOUT:
            if self.child is not None:
                self.child.close(force=True)
            self.is_running = False
            raise TimeoutError(f"QEMU failed to boot and reach shell prompt within {boot_timeout}s")
        except Exception as e:
            if self.child is not None:
                self.child.close(force=True)
            self.is_running = False
            raise RuntimeError(f"Failed to start QEMU bridge: {e}")

    def execute_guest_command(self, cmd: str, timeout: Optional[int] = None) -> str:
        """
        Submits a command to the running xv6 shell, awaits completion,
        and returns the sanitized command output.
        """
        if not self.is_running or self.child is None or not self.child.isalive():
            self.start()

        effective_timeout = timeout or self.timeout
        clean_cmd = cmd.strip()

        try:
            # Submit command with trailing newline
            self.child.sendline(clean_cmd)

            # Wait until the shell produces the next prompt
            self.child.expect_exact(self.prompt, timeout=effective_timeout)

            raw_output = self.child.before or ""

            # Post-process terminal buffer:
            # 1. Split lines and normalize \r\n to \n
            lines = [line.replace("\r", "") for line in raw_output.splitlines()]

            # 2. Strip echoed command line if present at the top
            if lines and lines[0].strip() == clean_cmd:
                lines = lines[1:]

            cleaned_text = "\n".join(lines).strip()
            return cleaned_text

        except pexpect.TIMEOUT:
            return f"Bridge Error: Command '{clean_cmd}' timed out after {effective_timeout}s"
        except pexpect.EOF:
            self.is_running = False
            return "Bridge Error: QEMU guest terminated unexpectedly (EOF)"
        except Exception as e:
            return f"Bridge Error: Failed to execute command: {e}"

    def close(self) -> None:
        """Cleanly shuts down the QEMU process."""
        if self.child is not None:
            try:
                if self.child.isalive():
                    # Send Ctrl-A x to tell QEMU monitor to exit
                    self.child.send("\x01x")
                    self.child.close(force=False)
            except Exception:
                pass
            finally:
                if self.child.isalive():
                    self.child.close(force=True)
            self.child = None
        self.is_running = False

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

