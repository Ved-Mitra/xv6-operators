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

int
main(int argc, char *argv[])
{
  if (argc < 4) {
    printf("Usage: effect <key> <create|append> <path> [content]\n");
    printf("Example: effect 100 create myfile.txt hello\n");
    printf("         effect 200 append myfile.txt \" world\"\n");
    exit(1);
  }

  uint64 key = parse_u64(argv[1]);
  int op = 0;
  if (strcmp(argv[2], "create") == 0) {
    op = OP_CREATE;
  } else if (strcmp(argv[2], "append") == 0) {
    op = OP_APPEND;
  } else {
    printf("effect: unknown op '%s' (must be 'create' or 'append')\n", argv[2]);
    exit(1);
  }

  char *path = argv[3];
  char buf[512] = "";
  char *data = "";
  if (argc == 5) {
    data = argv[4];
  } else if (argc > 5) {
    int cur = 0;
    for (int i = 4; i < argc; i++) {
      int al = strlen(argv[i]);
      if (cur + al + 1 < sizeof(buf)) {
        if (cur > 0)
          buf[cur++] = ' ';
        memmove(buf + cur, argv[i], al);
        cur += al;
        buf[cur] = '\0';
      }
    }
    data = buf;
  }
  int len = strlen(data);

  int ret = effect(key, op, path, data, len);
  if (ret >= 0) {
    printf("effect: success (returned %d)\n", ret);
  } else {
    printf("effect: failed / conflict rejected (returned %d)\n", ret);
  }

  exit(0);
}

