#!/bin/bash
# Automated Crash-Replay Test Harness Runner
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
XV6_DIR="$SCRIPT_DIR/xv6-riscv"

echo "================================================================="
echo " Building xv6-riscv with Crash Injection Framework & fs.img..."
echo "================================================================="
cd "$XV6_DIR"
make -j4
make fs.img

echo ""
echo "================================================================="
echo " Running Automated Crash-Replay Test Harness..."
echo "================================================================="
cd "$SCRIPT_DIR"
python3 Agent/test_crash_harness.py
