# CSL3030: Operating Systems Lab — Course Project Documentation
**Department of Computer Science and Engineering, IIT Jodhpur**

* **Team Size:** 3 to 4 students
* **Duration:** 15 to 20 days
* **Assigned Project:** **Project 4: Exactly-once syscalls across crashes (Hard)**

---

## 1. Project Summary & Core Context

### 1.1 Summary of Assigned Project

| Project ID | Title | Difficulty | Assigned To | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Project 4** | **Exactly-once syscalls across crashes** | **Hard** | **My Team** | **Active** |

---

### 1.2 System-Level Context

All projects in this lab address the fundamental boundary between autonomous user-space software (e.g., an LLM/AI agent driving shell commands and system utilities) and the OS kernel:

```
+-------------------------------------------------------------+
|                     AI Agent (LLM)                          |
+-------------------------------------------------------------+
                              |
                              v  Tool call (e.g., JSON)
+-------------------------------------------------------------+
|                    xv6 User Utility                         |
|         (C binary, user program, or shell script)           |
+-------------------------------------------------------------+
                              |
                              v  sys_write / syscall (ecall, trap)
+-------------------------------------------------------------+
|                       xv6 Kernel                            |
|             (The absolute enforcement barrier)              |
+-------------------------------------------------------------+
```

An AI agent or user process can be misled, enter an infinite loop, or issue duplicate commands on timeouts. The kernel is the final arbiter and the only layer capable of guaranteeing safety, atomicity, and idempotency below user space.

---

## 2. Before You Begin — xv6-riscv Prerequisites & Patterns

### 2.1 Critical xv6-riscv Tree Differences
This course uses a modern `xv6-riscv` tree with four crucial distinctions from classic tutorials:
1. **`sleep()` is split:** It uses a prepare step followed by the sleep itself:
   ```c
   sleep_prepare(&chan);
   // release locks...
   sleep();
   ```
2. **Kernel Print:** Use `printk()`, not `cprintf()`.
3. **Log Constants:** The constants are `LOGBLOCKS` (30) and `MAXOPBLOCKS` (10), **not** `LOGSIZE`.
4. **Memory Copying:** `copyin` and `copyout` take the process size:
   ```c
   copyin(pagetable, sz, dst, srcva, len);
   ```
> [!IMPORTANT]
> Always verify the exact function signatures in `kernel/defs.h` before invoking any kernel API.

---

### 2.2 Golden Rule for Filesystem Layout Changes
If you modify `fs.h` or `mkfs/mkfs.c`:
```bash
make clean && make qemu
```
`mkfs` hard-bakes the disk layout into `fs.img` during build time. Running a modified kernel against a stale `fs.img` causes the filesystem to mount cleanly but subsequently return corrupted data or panic under subtle conditions.

---

### 2.3 Build & Debug Commands
* **Boot xv6:** `make qemu`
* **Single Core (Debugging):** `make CPUS=1 qemu`
* **Multi-Core (Exposing Race Conditions):** `make CPUS=3 qemu`
* **GDB Debugging:**
  * Terminal 1: `make qemu-gdb`
  * Terminal 2: `riscv64-unknown-elf-gdb` then in GDB: `target remote :26000`
* **Exit QEMU:** Press `Ctrl-A` then `X`.

---

### 2.4 Worked Example: Adding a System Call (Day 4 Checkpoint)
Every system call in xv6 touches six files:

1. **`user/user.h`** (User space declaration):
   ```c
   int hello(int a, int b, int c, int d);
   ```
2. **`user/usys.pl`** (Generates assembly trap stub):
   ```perl
   entry("hello");
   ```
3. **`kernel/syscall.h`** (Syscall number definition):
   ```c
   #define SYS_hello 23
   ```
4. **`kernel/syscall.c`** (Declare handler and dispatch table entry):
   ```c
   extern uint64 sys_hello(void);
   static uint64 (*syscalls[])(void) = {
       ...
       [SYS_hello] sys_hello,
   };
   ```
5. **`kernel/sysproc.c`** (Syscall implementation & argument extraction):
   ```c
   uint64
   sys_hello(void)
   {
       int a, b, c, d;
       argint(0, &a);
       argint(1, &b);
       argint(2, &c);
       argint(3, &d);
       printk("hello %d %d %d %d\n", a, b, c, d);
       return a + b + c + d;
   }
   ```
6. **`user/hello.c` & `Makefile`** (Test user program added to `UPROGS`):
   ```c
   // user/hello.c
   #include "kernel/types.h"
   #include "user/user.h"
   int main(void) {
       printf("sum = %d\n", hello(1, 2, 3, 4));
       exit(0);
   }
   ```
   In `Makefile`: Add `$U/_hello\` to `UPROGS`.

> [!NOTE]
> Argument helpers:
> - `argint(n, &i)` for 32-bit integers.
> - `argaddr(n, &a)` for pointers and 64-bit values (e.g. 64-bit keys).
> - `argstr(n, buf, MAXPATH)` for null-terminated strings/paths.
> - Never directly dereference user-space pointers; use `copyin`/`copyout`.

---

### 2.5 Essential Kernel Patterns

#### Pattern A: Spinlocks
```c
struct spinlock lk;
initlock(&lk, "mylock"); // At boot

acquire(&lk);
/* Read or modify shared data */
release(&lk);
```
*Never sleep or call a function that might sleep while holding a spinlock.*

#### Pattern B: Sleeping and Waking
```c
acquire(&lk);
while (!condition_is_true) { // ALWAYS while, NEVER if
    sleep_prepare(&chan);
    release(&lk);
    sleep();
    acquire(&lk);
}
/* Condition met with lock held */
release(&lk);
```

#### Pattern C: Reading the Clock
```c
acquire(&tickslock);
uint now = ticks;
release(&tickslock);

// ticks wraps after ~49 days; unsigned subtraction handles wrap-around correctly:
uint elapsed = now - earlier;
```

#### Pattern D: Disk Transactions
```c
begin_op();
struct buf *b = bread(dev, blockno);
/* Modify b->data */
log_write(b); // Stage in log; DO NOT call bwrite()
brelse(b);
end_op();     // Commit transaction
```

---

## 3. Deep Dive — Project 4: Exactly-Once Syscalls Across Crashes (Hard)

### 3.1 Problem Overview & Motivation
When an AI agent or distributed client issues a state-modifying request (e.g., placing an order, writing financial records, appending audit logs), network delays or machine crashes may prevent the acknowledgement from reaching the sender. A naive retry leads to double execution (e.g., duplicate orders or duplicated log lines).

To guarantee **exactly-once execution**, systems employ **idempotency keys**. The kernel remembers which keys it has completed and returns the cached result without repeating the underlying mutation.

> [!IMPORTANT]
> The record of the idempotency key and the mutation itself **must be written together in the same transaction**. If a crash could record the mutation without the key, a replay would execute twice. If a crash could record the key without the mutation, a replay would return success without having performed the work.

---

### 3.2 xv6 Transaction Commit Point & Recovery Lifecycle

xv6 organizes disk logging in `kernel/log.c` around `commit()`:

```
        write_log()             write_head()            install_trans()           write_head()
  +--------------------+   +--------------------+   +---------------------+   +--------------------+
  | Stage blocks in    |-->| Write log header   |-->| Copy logged blocks  |-->| Clear header on    |
  | log area on disk   |   | to disk (COMMIT!)  |   | to home locations   |   | disk (mark empty)  |
  +--------------------+   +--------------------+   +---------------------+   +--------------------+
                                      |
                 +--------------------+--------------------+
                 |                                         |
                 v                                         v
   Crash BEFORE write_head()                 Crash AFTER write_head()
   On-disk header says log is empty.         Header lists all staged blocks.
   Recovery installs NOTHING.                Recovery installs ALL blocks.
   Replay performs the work (1st time).      Replay returns cached result (no re-exec).
```

* `write_head()` writing the header sector is the **single atomic transition**:
  * Before `write_head()` completes: Log is empty. Recovery does nothing.
  * After `write_head()` completes: Header has block mappings. Recovery copies all staged blocks home.
* Because a single block write is atomic on disk, there is no third state. Wrapping both key insertion and the file operation in one `begin_op()` / `end_op()` transaction guarantees all-or-nothing atomicity across crashes.

---

### 3.3 Detailed Requirements & Specification

1. **System Call Interface:**
   ```c
   int effect(uint64 key, int op, char *path, char *buf, int n);
   ```
   * `key`: 64-bit unsigned integer (must be parsed with `argaddr`, never `argint`).
   * `op`: Operation type (`OP_APPEND` or `OP_CREATE`).
   * `path`: Target file path.
   * `buf`: User buffer containing payload.
   * `n`: Byte count.
2. **On-Disk Effect Table:**
   * Maps `uint64 key -> int result`.
   * Stored in reserved blocks allocated by `mkfs`.
   * Record the effect table block locations in `struct superblock` (`fs.h`).
   * Each entry: `{ uint64 key; int result; uint pad; }` (16 bytes).
   * For standard block size `BSIZE = 1024`, exactly $1024 / 16 = 64$ entries fit in one block.
   * Collision resolution: Hash modulo table size with linear probing.
3. **Atomic Transaction Enclosure:**
   * Table lookup, file modification (`do_append` / `do_create`), and `effect_insert` must execute inside the **same** `begin_op()` and `end_op()` boundary.
4. **Replay Logic:**
   * If `effect_lookup(key)` hits: Immediately unlock, end transaction, and return the recorded result without touching the file data.
5. **Crash Injection Framework:**
   * Implement system call `crashat(int n)`.
   * Maintain global variables in `kernel/log.c`:
     ```c
     int crashpoint = 0; // Set by crashat(); 0 = disabled
     int writecount = 0;
     ```
   * Trigger panic:
     ```c
     if (crashpoint && ++writecount >= crashpoint)
         panic("crashat: injected crash");
     ```
   * Add crash points both in `log_write()` (while blocks are staged) and inside `commit()` (around `write_head()` and `install_trans()`).
6. **Automated Crash/Replay QEMU Test Harness:**
   * Write an external bash/Python test runner in the repository root.
   * For crash points $n = 1, 2, \dots, N$:
     1. Set `crashat(n)`.
     2. Call `effect(key, APPEND, ...)`.
     3. Allow QEMU to crash / panic.
     4. Reboot QEMU **without rebuilding `fs.img`**.
     5. Re-run `effect()` with the identical key.
     6. Verify file contents: must contain appended data **exactly once** (never 0 times, never 2 times).

---

### 3.4 Files to Modify & Create

| File | Status | Responsibility |
| :--- | :--- | :--- |
| `kernel/effect.c` | **New File** | Syscall handler `sys_effect`, in-memory concurrency locks, effect table lookup/insert, file append/create logic. |
| `kernel/fs.h` | **Modify** | Add effect table block metadata to `struct superblock`; define `struct effect_entry`. |
| `kernel/fs.c` | **Modify** | Read and interact with reserved effect blocks using the superblock metadata. |
| `kernel/log.c` | **Modify** | Add `crashpoint`, `writecount`, and crash injection hooks in `log_write()` and `commit()`. |
| `mkfs/mkfs.c` | **Modify** | Reserve dedicated blocks for the effect table and populate superblock offsets. |
| `kernel/sysproc.c` | **Modify** | Implement `sys_crashat()` syscall handler. |
| `kernel/syscall.h` | **Modify** | Assign syscall numbers `SYS_effect` and `SYS_crashat`. |
| `kernel/syscall.c` | **Modify** | Add syscall dispatch table entries for `sys_effect` and `sys_crashat`. |
| `kernel/defs.h` | **Modify** | Add prototypes for effect and crash functions. |
| `user/user.h` | **Modify** | Expose `effect()` and `crashat()` declarations to user programs. |
| `user/usys.pl` | **Modify** | Add trap stubs for `effect` and `crashat`. |
| `Makefile` | **Modify** | Add `kernel/effect.o` to `OBJS`, test programs to `UPROGS`. |
| `run_crash_test.sh` | **New File** | Shell harness in repository root to orchestrate crash sweeps and verification. |

---

### 3.5 Reference Implementation Skeletons

#### Kernel Effect Handler (`kernel/effect.c`)
```c
#include "types.h"
#include "riscv.h"
#include "defs.h"
#include "param.h"
#include "spinlock.h"
#include "sleeplock.h"
#include "fs.h"
#include "buf.h"
#include "proc.h"

uint64
sys_effect(void)
{
    uint64 key, ubuf;
    int op, n, res;
    char path[MAXPATH];

    // Must use argaddr for 64-bit key; argint truncates to 32 bits!
    argaddr(0, &key);
    argint(1, &op);
    argstr(2, path, MAXPATH);
    argaddr(3, &ubuf);
    argint(4, &n);

    // Concurrency lock on key to prevent parallel identical executions
    key_lock(key);

    begin_op(); // ONE atomic transaction for both table and file mutation

    if (effect_lookup(key, &res) == 0) {
        // Key already completed: return cached result
        end_op();
        key_unlock(key);
        return res;
    }

    // New operation: execute effect
    if (op == OP_APPEND) {
        res = do_append(path, ubuf, n);
    } else if (op == OP_CREATE) {
        res = do_create(path, ubuf, n);
    } else {
        res = -1;
    }

    // Insert key and result into on-disk table within the same transaction
    effect_insert(key, res);

    end_op(); // Both mutation and key entry become durable here
    key_unlock(key);

    return res;
}
```

#### Crash Hook in `kernel/log.c`
```c
int crashpoint = 0;
int writecount = 0;

void
log_write(struct buf *b)
{
    if (crashpoint && ++writecount >= crashpoint)
        panic("crashat: injected crash in log_write");

    /* Existing log_write staging code */
}

// Add secondary hook inside commit():
static void
commit()
{
    if (log.lh.n > 0) {
        write_log();     // Write staged blocks to log area

        if (crashpoint && ++writecount >= crashpoint)
            panic("crashat: crash before write_head");

        write_head();    // Atomic commit point

        if (crashpoint && ++writecount >= crashpoint)
            panic("crashat: crash after write_head");

        install_trans(0);// Copy from log to home locations
        write_head();    // Clear log header
    }
}
```

---

### 3.6 Defending Against Hidden Test Cases

| Hidden Test Scenario | Failure Mode / Vulnerability | Required Defense Implementation |
| :--- | :--- | :--- |
| **1. Concurrency (Two processes using the same key simultaneously)** | Both processes lookup the key before either commits, causing both to miss, perform the file mutation twice, and insert duplicates. | Implement an in-memory lock table (`key_lock(key)` / `key_unlock(key)`). Hash keys into a pool of spinlocks/sleeplocks so concurrent calls on the same key serialize. |
| **2. Key Reused with Different Payload** | An application reuses an existing key but supplies different content or file paths. | Verify key semantics: lookup matches key and checks whether payload/file matches. Reject or return stored original result per idempotency contract without performing new writes. |
| **3. Effect Table Exhaustion** | Table runs out of free slots after many requests. Linear probe infinite loops or overwrites existing keys. | Track load factor and capacity. When table is full, fail gracefully with an error code (e.g. `-ENOSPC` / `-1`), abort the transaction with `end_op()`, and unlock. |

---

### 3.7 Critical Pitfalls & Technical Constraints
1. **`MAXOPBLOCKS` Budget:**
   * In xv6, `MAXOPBLOCKS = 10`.
   * A single append touches: Inode block + Indirect block (if large) + Bitmap block + Data block(s) + Effect table block.
   * If block usage exceeds `MAXOPBLOCKS`, `log_write()` will panic (`"too many blocks"`).
   * **Rule:** Keep test payloads small, or increase `MAXOPBLOCKS` in `param.h` and explicitly document the change. Never split the operation into two transactions using multiple `end_op()` calls!
2. **Preserving `fs.img`:**
   * Your crash-test harness must boot QEMU against the existing `fs.img`. If the Makefile or script runs `mkfs` between test iterations, recovery is erased.
3. **64-bit Key Handling:**
   * Always use `argaddr(0, &key)`. Using `argint()` truncates the key to 32 bits, leading to silent collisions between keys sharing the lower 32 bits.

---

## 4. Evaluation Rules & Academic Integrity

No project is fully LLM-proof, so these evaluation rules carry as much grading weight as the code itself:

| Rule | Requirement & Details |
| :--- | :--- |
| **Per-team parameters** | Each team receives distinct parameters (e.g., table sizing, cost formulas, conflict rules). Generic/copied code will immediately fail grading tests. Keep parameters centralized and easily configurable. |
| **Hidden tests** | Teams receive ~30% of tests. The remaining 70% (crash variations, concurrency races, boundary limits) are held by the instructors. |
| **Own run evidence** | All graphs and claims must be accompanied by raw QEMU console logs. **A mandatory GDB session log** documenting a real bug encountered, diagnosed, and resolved by the team must be submitted. |
| **Live viva code change** | During the viva, each team member will be required to make an on-the-spot kernel modification (e.g., relocating the crash point inside `install_trans()` or adjusting table lookup behavior). |
| **Design journal** | Git repository must reflect continuous progress with commits every 2 days explaining what failed and why. A single monolithic final commit is an immediate red flag. |
| **Documented limits** | Honestly identifying and writing down edge cases and architectural limitations scores significantly higher than concealing flaws. |

---

## 5. Timeline & Milestones

```
+-----------------------------------------------------------------------------------------------+
| Days 1 - 3: Architecture & Source Reading                                                     |
| -> Study commit() in log.c, fs.c, mkfs.c, and syscall conventions.                            |
+-----------------------------------------------------------------------------------------------+
                                                |
                                                v
+-----------------------------------------------------------------------------------------------+
| Days 4 - 10: Core Mechanism Implementation                                                    |
| -> Day 4: Implement worked hello syscall.                                                      |
| -> Days 5-10: Superblock reservation, effect table layout, sys_effect, single begin_op/end_op.  |
| -> Day 10 Checkpoint: Single-process happy path passing at CPUS=1.                            |
+-----------------------------------------------------------------------------------------------+
                                                |
                                                v
+-----------------------------------------------------------------------------------------------+
| Days 11 - 14: Crash Harness & Testing                                                         |
| -> Implement crashat() in log.c.                                                              |
| -> Build unattended QEMU crash/reboot script. Verify crash points 1..N.                       |
+-----------------------------------------------------------------------------------------------+
                                                |
                                                v
+-----------------------------------------------------------------------------------------------+
| Days 15 - 17: Empirical Measurements & Benchmarks                                             |
| -> Measure extra disk writes per effect vs normal writes.                                     |
| -> Sweep crash points and produce verification table and performance graphs.                  |
+-----------------------------------------------------------------------------------------------+
                                                |
                                                v
+-----------------------------------------------------------------------------------------------+
| Days 18 - 20: Report & Viva Preparation                                                       |
| -> Produce 2-page handwritten report and GDB bug trace; rehearse live viva code changes.      |
+-----------------------------------------------------------------------------------------------+
```

---

## 6. Deliverables

1. **Submission Archive:**
   * A zip file named `Team_Name_problem_no` (e.g., `TeamAlpha_problem_4.zip`).
   * Must contain **only the files added or modified** for the implementation.
   * Include per-person breakdown clearly highlighting each team member's specific contributions.
2. **Written Report:**
   * Strictly **2 pages**, **handwritten**, per team.
   * Explain:
     1. How the problem was solved (with mathematical formulations/disk write overhead models).
     2. Problems encountered during development and how they were overcome.
     3. Safety proof demonstrating why crash recovery guarantees exactly-once execution across all crash points.
