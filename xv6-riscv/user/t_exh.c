#include "kernel/types.h"
#include "kernel/stat.h"
#include "user/user.h"
#include "kernel/fs.h"

int
main(void)
{
  printf("=== Phase 6: test_exhaust (Effect Table Exhaustion Defense) ===\n");

  unlink("exhaust.txt");

  printf("Filling effect table with unique keys (TOTAL_EFFECT_ENTRIES = %d)...\n",
         (int)TOTAL_EFFECT_ENTRIES);

  int inserted = 0;
  int r = 0;
  uint64 k = 1000;
  char filename[32];

  // Insert until table is completely full (effect_lookup returns -3 and sys_effect returns -1)
  while (inserted < TOTAL_EFFECT_ENTRIES + 10) {
    // Generate a fresh filename every 20 appends to avoid exceeding MAXFILE
    int fileno = inserted / 20;
    // Simple itoa for filename
    filename[0] = 'e';
    filename[1] = 'x';
    filename[2] = '0' + (fileno / 10);
    filename[3] = '0' + (fileno % 10);
    filename[4] = '.';
    filename[5] = 't';
    filename[6] = 'x';
    filename[7] = 't';
    filename[8] = '\0';

    if (inserted % 20 == 0) {
      r = effect(k, OP_CREATE, filename, "X", 1);
    } else {
      r = effect(k, OP_APPEND, filename, "X", 1);
    }

    if (r != 1) {
      // Table is full!
      printf("Hit effect table limit after %d successful inserts (key %d rejected with %d)\n",
             inserted, (int)k, r);
      break;
    }

    inserted++;
    if (inserted % 64 == 0) {
      printf("  Inserted %d/%d entries...\n", inserted, (int)TOTAL_EFFECT_ENTRIES);
    }
    k++;
  }

  printf("Total entries successfully recorded: %d\n", inserted);

  // Now attempt to insert an additional new key into the exhausted table
  printf("Testing insertion into fully exhausted table... ");
  r = effect(999999, OP_CREATE, "ex_full.txt", "!", 1);
  if (r != -1) {
    printf("FAIL: effect() on exhausted table returned %d, expected -1\n", r);
    exit(1);
  }
  printf("PASS (gracefully rejected with -1, no kernel panic)\n");

  // Verify that an existing entry (key 1000) can still be looked up and replayed even when table is full
  printf("Testing replay of existing key 1000 on full table... ");
  r = effect(1000, OP_CREATE, "ex00.txt", "X", 1);
  if (r != 1) {
    printf("FAIL: replay of key 1000 returned %d, expected 1\n", r);
    exit(1);
  }
  printf("PASS (cached result returned properly)\n");

  printf("=== ALL EXHAUSTION TESTS PASSED! ===\n");
  exit(0);
}
