#include "kernel/types.h"
#include "kernel/stat.h"
#include "user/user.h"
#include "kernel/fs.h"

int
main(void)
{
  printf("=== Phase 6: test_conflict (Inconsistent Key Reuse Defense) ===\n");

  unlink("orig.txt");
  unlink("conf1.txt");
  unlink("conf2.txt");

  uint64 test_key = 88888;

  // 1. Initial successful operation
  printf("Test 1: Initial call effect(key=%d, OP_CREATE, 'orig.txt', 'ALPHA', 5)... ", (int)test_key);
  int r = effect(test_key, OP_CREATE, "orig.txt", "ALPHA", 5);
  if (r != 5) {
    printf("FAIL: expected 5, got %d\n", r);
    exit(1);
  }
  printf("PASS\n");

  // 2. Exact match replay should succeed and return cached result
  printf("Test 2: Replay with identical parameters... ");
  r = effect(test_key, OP_CREATE, "orig.txt", "ALPHA", 5);
  if (r != 5) {
    printf("FAIL: expected cached 5, got %d\n", r);
    exit(1);
  }
  printf("PASS\n");

  // 3. Conflict: Different file path
  printf("Test 3: Reuse key=%d with different path 'conf1.txt'... ", (int)test_key);
  r = effect(test_key, OP_CREATE, "conf1.txt", "ALPHA", 5);
  if (r != -1) {
    printf("FAIL: expected conflict rejection -1, got %d\n", r);
    exit(1);
  }
  printf("PASS (rejected with -1)\n");

  // 4. Conflict: Different payload content
  printf("Test 4: Reuse key=%d with different payload 'OMEGA'... ", (int)test_key);
  r = effect(test_key, OP_CREATE, "orig.txt", "OMEGA", 5);
  if (r != -1) {
    printf("FAIL: expected conflict rejection -1, got %d\n", r);
    exit(1);
  }
  printf("PASS (rejected with -1)\n");

  // 5. Conflict: Different payload length
  printf("Test 5: Reuse key=%d with different payload length... ", (int)test_key);
  r = effect(test_key, OP_CREATE, "orig.txt", "ALPHABET", 8);
  if (r != -1) {
    printf("FAIL: expected conflict rejection -1, got %d\n", r);
    exit(1);
  }
  printf("PASS (rejected with -1)\n");

  // 6. Conflict: Different operation (OP_APPEND instead of OP_CREATE)
  printf("Test 6: Reuse key=%d with different op (OP_APPEND)... ", (int)test_key);
  r = effect(test_key, OP_APPEND, "orig.txt", "ALPHA", 5);
  if (r != -1) {
    printf("FAIL: expected conflict rejection -1, got %d\n", r);
    exit(1);
  }
  printf("PASS (rejected with -1)\n");

  printf("=== ALL CONFLICT TESTS PASSED! ===\n");
  exit(0);
}
