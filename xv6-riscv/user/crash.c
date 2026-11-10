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
  if (argc < 5) {
    printf("Usage: crash <crashpoint> <key> <create|append> <path> [content]\n");
    printf("Example: crash 2 100 create myfile.txt hello\n");
    printf("         crash 4 200 append myfile.txt \" more\"\n");
    exit(1);
  }

  int cp = atoi(argv[1]);
  uint64 key = parse_u64(argv[2]);
  int op = 0;
  if (strcmp(argv[3], "create") == 0) {
    op = OP_CREATE;
  } else if (strcmp(argv[3], "append") == 0) {
    op = OP_APPEND;
  } else {
    printf("crash: unknown op '%s' (must be 'create' or 'append')\n", argv[3]);
    exit(1);
  }

  char *path = argv[4];
  char buf[512] = "";
  char *data = "";
  if (argc == 6) {
    data = argv[5];
  } else if (argc > 6) {
    int cur = 0;
    for (int i = 5; i < argc; i++) {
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

  printf("crash: setting crashpoint=%d and invoking effect(key=%d, op=%d, path=%s)...\n",
         cp, (uint)key, op, path);

  // Arm the kernel crash trigger
  crashat(cp);

  // Invoke effect syscall
  int ret = effect(key, op, path, data, len);

  // Disarm crash trigger if it didn't panic
  crashat(0);

  if (ret >= 0) {
    printf("crash: completed without panic (returned %d)\n", ret);
  } else {
    printf("crash: failed (returned %d)\n", ret);
  }

  exit(0);
}
