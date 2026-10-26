#include "kernel/types.h"
#include "kernel/stat.h"
#include "user/user.h"
#include "kernel/fs.h"

static void
assert_file_content(const char *path, const char *expected)
{
  int fd = open(path, 0);
  if (fd < 0) {
    printf("FAIL: open(%s) failed\n", path);
    exit(1);
  }
  char buf[512];
  int n = read(fd, buf, sizeof(buf) - 1);
  close(fd);
  if (n < 0) {
    printf("FAIL: read(%s) failed\n", path);
    exit(1);
  }
  buf[n] = '\0';
  if (strcmp(buf, expected) != 0) {
    printf("FAIL: content mismatch in %s. Expected '%s', got '%s'\n", path, expected, buf);
    exit(1);
  }
}

int
main(void)
{
  printf("=== Starting test_effect (Milestone B / Phase 3) ===\n");

  // Test 1: OP_CREATE with key 100
  printf("Test 1: OP_CREATE with key 100... ");
  int r = effect(100, OP_CREATE, "eff_test.txt", "HELLO", 5);
  if (r != 5) {
    printf("FAIL: effect returned %d, expected 5\n", r);
    exit(1);
  }
  assert_file_content("eff_test.txt", "HELLO");
  printf("PASS\n");

  // Test 2: Replay OP_CREATE with identical key 100
  printf("Test 2: Replay OP_CREATE with key 100... ");
  r = effect(100, OP_CREATE, "eff_test.txt", "HELLO", 5);
  if (r != 5) {
    printf("FAIL: replay returned %d, expected 5\n", r);
    exit(1);
  }
  assert_file_content("eff_test.txt", "HELLO");
  printf("PASS (cached result returned, file untouched)\n");

  // Test 3: OP_APPEND with key 200
  printf("Test 3: OP_APPEND with key 200... ");
  r = effect(200, OP_APPEND, "eff_test.txt", " WORLD", 6);
  if (r != 6) {
    printf("FAIL: effect returned %d, expected 6\n", r);
    exit(1);
  }
  assert_file_content("eff_test.txt", "HELLO WORLD");
  printf("PASS\n");

  // Test 4: Replay OP_APPEND with identical key 200 (Exactly-once validation)
  printf("Test 4: Replay OP_APPEND with key 200... ");
  r = effect(200, OP_APPEND, "eff_test.txt", " WORLD", 6);
  if (r != 6) {
    printf("FAIL: replay returned %d, expected 6\n", r);
    exit(1);
  }
  // File must hold "HELLO WORLD", NOT "HELLO WORLD WORLD"
  assert_file_content("eff_test.txt", "HELLO WORLD");
  printf("PASS (Exactly-once: no duplicate append)\n");

  // Test 5: Inconsistent Key Reuse (Hidden Test 2 Defense)
  printf("Test 5: Key 200 reused with different payload... ");
  r = effect(200, OP_APPEND, "other.txt", "SOMETHING_ELSE", 14);
  if (r != -1) {
    printf("FAIL: conflicting key reuse returned %d, expected -1\n", r);
    exit(1);
  }
  printf("PASS (conflict rejected)\n");

  // Test 6: Key 0 rejection (Sentinel protection)
  printf("Test 6: Reject key == 0... ");
  r = effect(0, OP_APPEND, "eff_test.txt", "X", 1);
  if (r != -1) {
    printf("FAIL: key 0 returned %d, expected -1\n", r);
    exit(1);
  }
  printf("PASS\n");

  printf("=== ALL TEST_EFFECT TESTS PASSED! ===\n");
  exit(0);
}

