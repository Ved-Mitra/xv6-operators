#include "kernel/types.h"
#include "kernel/stat.h"
#include "user/user.h"
#include "kernel/fs.h"

static uint64
parse_u64(const char *s)
{
  uint64 val = 0;
  while (*s >= '0' && *s <= '9') {
    val = val * 10 + (*s - '0');
    s++;
  }
  return val;
}

// Counts occurrences of substring 'sub' in string 'str'
static int
count_occurrences(const char *str, const char *sub)
{
  int count = 0;
  int sub_len = strlen(sub);
  if (sub_len == 0)
    return 0;

  const char *p = str;
  while ((p = strchr(p, sub[0])) != 0) {
    if (memcmp(p, sub, sub_len) == 0) {
      count++;
      p += sub_len;
    } else {
      p++;
    }
  }
  return count;
}

int
main(int argc, char *argv[])
{
  if (argc < 6) {
    printf("Usage: verify_effect <key> <create|append> <path> <payload> <marker>\n");
    printf("Example: verify_effect 100 create file.txt HELLO HELLO\n");
    exit(1);
  }

  uint64 key = parse_u64(argv[1]);
  int op = 0;
  if (strcmp(argv[2], "create") == 0) {
    op = OP_CREATE;
  } else if (strcmp(argv[2], "append") == 0) {
    op = OP_APPEND;
  } else {
    printf("verify_effect: invalid op '%s'\n", argv[2]);
    exit(1);
  }

  char *path = argv[3];
  char *payload = argv[4];
  char *marker = argv[5];
  int len = strlen(payload);

  // Replay the identical effect request
  printf("verify_effect: replaying effect(key=%d, op=%d, path=%s)...\n",
         (uint)key, op, path);
  int ret = effect(key, op, path, payload, len);
  printf("verify_effect: replay returned %d\n", ret);

  // Read the target file
  int fd = open(path, 0);
  if (fd < 0) {
    printf("verify_effect: FAIL - open(%s) failed\n", path);
    exit(1);
  }

  char buf[1024];
  int n = read(fd, buf, sizeof(buf) - 1);
  close(fd);
  if (n < 0) {
    printf("verify_effect: FAIL - read(%s) failed\n", path);
    exit(1);
  }
  buf[n] = '\0';

  // Count occurrences of marker
  int occ = count_occurrences(buf, marker);
  printf("verify_effect: file content='%s', marker='%s', count=%d\n", buf, marker, occ);

  if (occ == 1) {
    printf("VERIFY: PASS (Exactly-once: marker appeared exactly 1 time)\n");
    exit(0);
  } else {
    printf("VERIFY: FAIL (VIOLATION: marker appeared %d times!)\n", occ);
    exit(1);
  }
}
