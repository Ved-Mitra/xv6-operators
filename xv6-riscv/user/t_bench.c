#include "kernel/types.h"
#include "kernel/stat.h"
#include "user/user.h"
#include "kernel/fs.h"

#define ITERS 50

int
main(void)
{
  printf("Benchmark & Overhead Measurement\n");

  unlink("bench_reg.txt");
  unlink("bench_eff.txt");

  // 1. Regular append benchmark (open + write + close)
  int fd = open("bench_reg.txt", 0x200 | 0x002); // O_CREATE | O_RDWR
  if (fd < 0) {
    printf("FAIL: open bench_reg.txt failed\n");
    exit(1);
  }
  close(fd);

  int t0 = uptime();
  for (int i = 0; i < ITERS; i++) {
    fd = open("bench_reg.txt", 0x002);
    if (fd < 0) {
      printf("FAIL: open failed\n");
      exit(1);
    }
    // seek to end by reading or write
    write(fd, "BENCHMARK_DATA", 14);
    close(fd);
  }
  int t1 = uptime();
  int reg_ticks = t1 - t0;
  printf("Standard file operations (%d writes): %d ticks\n", ITERS, reg_ticks);

  // 2. effect() first-time mutation benchmark
  int cr = effect(10000, OP_CREATE, "bench_eff.txt", "INIT", 4);
  if (cr != 4) {
    printf("FAIL: effect create returned %d (table full? Run on a fresh fs.img!)\n", cr);
    exit(1);
  }
  t0 = uptime();
  for (int i = 0; i < ITERS; i++) {
    uint64 key = 10001 + i;
    int r = effect(key, OP_APPEND, "bench_eff.txt", "BENCHMARK_DATA", 14);
    if (r != 14) {
      printf("FAIL: effect append returned %d\n", r);
      exit(1);
    }
  }
  t1 = uptime();
  int eff_ticks = t1 - t0;
  printf("Idempotent effect() new mutations (%d writes): %d ticks\n", ITERS, eff_ticks);

  // 3. effect() cached lookup benchmark (replays)
  t0 = uptime();
  for (int i = 0; i < ITERS; i++) {
    uint64 key = 10001 + i;
    int r = effect(key, OP_APPEND, "bench_eff.txt", "BENCHMARK_DATA", 14);
    if (r != 14) {
      printf("FAIL: effect replay returned %d\n", r);
      exit(1);
    }
  }
  t1 = uptime();
  int replay_ticks = t1 - t0;
  printf("Idempotent effect() cached replays (%d reads): %d ticks\n", ITERS, replay_ticks);

  printf("\nSummary of Overhead\n");
  printf("New mutation: Includes atomic transaction logging for data block, inode, AND effect table block.\n");
  printf("Cached replay: Bypasses file write log entirely, completing with pure table lookup.\n");
  printf("BENCHMARK COMPLETED SUCCESSFULLY\n");
  exit(0);
}
