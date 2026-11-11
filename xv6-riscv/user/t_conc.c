#include "kernel/types.h"
#include "kernel/stat.h"
#include "user/user.h"
#include "kernel/fs.h"

#define NCHILDREN 5
#define RACE_KEY 55555

static int
file_size(const char *path)
{
  int fd = open(path, 0);
  if (fd < 0)
    return -1;
  struct stat st;
  if (fstat(fd, &st) < 0) {
    close(fd);
    return -1;
  }
  close(fd);
  return st.size;
}

int
main(void)
{
  printf("=== Phase 6: test_concurrent (Multi-core race on same key) ===\n");

  unlink("race.txt");

  printf("Spawning %d concurrent processes calling effect(key=%d, OP_CREATE)...\n",
         NCHILDREN, RACE_KEY);

  for (int i = 0; i < NCHILDREN; i++) {
    int pid = fork();
    if (pid < 0) {
      printf("FAIL: fork() failed\n");
      exit(1);
    }
    if (pid == 0) {
      // Child: compete on the exact same key to create the file
      int r = effect(RACE_KEY, OP_CREATE, "race.txt", "RACE_DATA", 9);
      if (r != 9) {
        printf("FAIL: child %d got return value %d, expected 9\n", i, r);
        exit(1);
      }
      exit(0);
    }
  }

  // Parent: wait for all children to finish
  int status;
  for (int i = 0; i < NCHILDREN; i++) {
    wait(&status);
    if (status != 0) {
      printf("FAIL: child failed with status %d\n", status);
      exit(1);
    }
  }

  // Verify file size: exactly-once semantics mean size must be exactly 9 bytes, not 9 * 5 bytes
  int sz = file_size("race.txt");
  if (sz != 9) {
    printf("FAIL: race.txt size is %d, expected exactly 9 bytes\n", sz);
    exit(1);
  }
  printf("Concurrent OP_CREATE: PASS (exactly 9 bytes written across %d racing processes)\n",
         NCHILDREN);

  // Now test concurrent OP_APPEND on the same key
  #define APPEND_RACE_KEY 77777
  printf("Spawning %d concurrent processes calling effect(key=%d, OP_APPEND)...\n",
         NCHILDREN, APPEND_RACE_KEY);

  for (int i = 0; i < NCHILDREN; i++) {
    int pid = fork();
    if (pid < 0) {
      printf("FAIL: fork() failed\n");
      exit(1);
    }
    if (pid == 0) {
      int r = effect(APPEND_RACE_KEY, OP_APPEND, "race.txt", "_APPEND", 7);
      if (r != 7) {
        printf("FAIL: child %d got return value %d, expected 7\n", i, r);
        exit(1);
      }
      exit(0);
    }
  }

  for (int i = 0; i < NCHILDREN; i++) {
    wait(&status);
    if (status != 0) {
      printf("FAIL: child failed with status %d\n", status);
      exit(1);
    }
  }

  // Size must be 9 + 7 = 16 bytes
  sz = file_size("race.txt");
  if (sz != 16) {
    printf("FAIL: race.txt size is %d, expected exactly 16 bytes\n", sz);
    exit(1);
  }
  printf("Concurrent OP_APPEND: PASS (exactly 16 bytes written across %d racing processes)\n",
         NCHILDREN);

  printf("=== ALL CONCURRENT TESTS PASSED! ===\n");
  exit(0);
}
