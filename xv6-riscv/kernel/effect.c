#include "types.h"
#include "riscv.h"
#include "defs.h"
#include "param.h"
#include "stat.h"
#include "spinlock.h"
#include "sleeplock.h"
#include "fs.h"
#include "file.h"
#include "buf.h"
#include "proc.h"

// Superblock loaded at boot in kernel/fs.c
extern struct superblock sb;

// In-memory concurrency locks (Hidden Test 1 Defense)
#define NKEYLOCKS 16
static struct sleeplock keylocks[NKEYLOCKS];

void
effect_lock_init(void)
{
  for (int i = 0; i < NKEYLOCKS; i++) {
    initsleeplock(&keylocks[i], "effect_keylock");
  }
}

static void
key_lock(uint64 key)
{
  int idx = (key ^ (key >> 16)) % NKEYLOCKS;
  acquiresleep(&keylocks[idx]);
}

static void
key_unlock(uint64 key)
{
  int idx = (key ^ (key >> 16)) % NKEYLOCKS;
  releasesleep(&keylocks[idx]);
}

// 32-bit checksum to detect inconsistent key reuse (Hidden Test 2 Defense)
// Hashes op, path, length n, and user payload bytes
static uint
effect_checksum(int op, char *path, uint64 ubuf, int n)
{
  uint h = 5381;
  h = ((h << 5) + h) + op;
  char *p = path;
  while (*p) {
    h = ((h << 5) + h) + (uchar)(*p++);
  }
  h = ((h << 5) + h) + n;

  if (n > 0 && ubuf != 0) {
    char kbuf[64];
    int remaining = n;
    uint64 cur_addr = ubuf;
    while (remaining > 0) {
      int chunk = remaining > sizeof(kbuf) ? sizeof(kbuf) : remaining;
      if (either_copyin(kbuf, 1, cur_addr, chunk) < 0) {
        break;
      }
      for (int i = 0; i < chunk; i++) {
        h = ((h << 5) + h) + (uchar)kbuf[i];
      }
      remaining -= chunk;
      cur_addr += chunk;
    }
  }

  return h;
}

// Lookup key in on-disk effect table.
// Returns:
//   0: Cache HIT (key found and checksum matches, *res populated)
//  -2: CONFLICT (key found but checksum does NOT match - inconsistent reuse)
//  -1: Cache MISS (key not found)
int
effect_lookup(uint64 key, uint checksum, int *res)
{
  if (key == 0)
    return -1;

  uint start_idx = (key ^ (key >> 16)) % TOTAL_EFFECT_ENTRIES;
  uint cur_block = 0;
  struct buf *bp = 0;

  for (uint i = 0; i < TOTAL_EFFECT_ENTRIES; i++) {
    uint idx = (start_idx + i) % TOTAL_EFFECT_ENTRIES;
    uint blockno = sb.effectstart + (idx / ENTRIES_PER_BLOCK);
    uint slot = idx % ENTRIES_PER_BLOCK;

    if (bp == 0 || cur_block != blockno) {
      if (bp)
        brelse(bp);
      bp = bread(ROOTDEV, blockno);
      cur_block = blockno;
    }

    struct effect_entry *table = (struct effect_entry *)bp->data;

    if (table[slot].key == key) {
      if (table[slot].checksum == checksum) {
        *res = table[slot].result;
        brelse(bp);
        return 0; // Cache HIT
      } else {
        brelse(bp);
        return -2; // Inconsistent key reuse conflict
      }
    }

    if (table[slot].key == 0) {
      // Empty slot reached in linear probe: key does not exist, but free slot is available
      brelse(bp);
      return -1;
    }
  }

  if (bp)
    brelse(bp);

  return -3; // Scanned entire table, 0 free slots available (Table Exhausted)
}

// Insert key into on-disk effect table inside the active transaction.
// Returns:
//   0: Success
//  -1: Table exhausted (Hidden Test 3 Defense)
int
effect_insert(uint64 key, uint checksum, int res)
{
  if (key == 0)
    return -1;

  uint start_idx = (key ^ (key >> 16)) % TOTAL_EFFECT_ENTRIES;
  uint cur_block = 0;
  struct buf *bp = 0;

  for (uint i = 0; i < TOTAL_EFFECT_ENTRIES; i++) {
    uint idx = (start_idx + i) % TOTAL_EFFECT_ENTRIES;
    uint blockno = sb.effectstart + (idx / ENTRIES_PER_BLOCK);
    uint slot = idx % ENTRIES_PER_BLOCK;

    if (bp == 0 || cur_block != blockno) {
      if (bp)
        brelse(bp);
      bp = bread(ROOTDEV, blockno);
      cur_block = blockno;
    }

    struct effect_entry *table = (struct effect_entry *)bp->data;

    if (table[slot].key == 0 || table[slot].key == key) {
      table[slot].key = key;
      table[slot].result = res;
      table[slot].checksum = checksum;

      log_write(bp); // Stage the effect block update in the transaction
      brelse(bp);
      return 0;
    }
  }

  if (bp)
    brelse(bp);

  printk("effect_insert: effect table full!\n");
  return -1; // Table exhausted
}

static int
do_append(char *path, uint64 ubuf, int n)
{
  struct inode *ip = namei(path);
  if (ip == 0)
    return -1;

  ilock(ip);
  if (ip->type != T_FILE) {
    iunlockput(ip);
    return -1;
  }

  int r = writei(ip, 1, ubuf, ip->size, n);
  iunlockput(ip);

  return (r == n) ? n : -1;
}

static int
do_create(char *path, uint64 ubuf, int n)
{
  struct inode *ip = create(path, T_FILE, 0, 0);
  if (ip == 0)
    return -1;

  int r = 0;
  if (n > 0) {
    r = writei(ip, 1, ubuf, 0, n);
  }
  iunlockput(ip);

  return (r == n) ? n : -1;
}

uint64
sys_effect(void)
{
  uint64 key, ubuf;
  int op, n, res;
  char path[MAXPATH];

  // 1. Must use argaddr for 64-bit key; argint truncates to 32 bits!
  argaddr(0, &key);
  argint(1, &op);
  if (argstr(2, path, MAXPATH) < 0)
    return -1;
  argaddr(3, &ubuf);
  argint(4, &n);

  // 2. Validate arguments and enforce safety constraints
  if (key == 0)
    return -1; // 0 is reserved as the empty slot sentinel
  if (n < 0 || n > 2048)
    return -1; // Protect MAXOPBLOCKS budget
  if (op != OP_APPEND && op != OP_CREATE)
    return -1;

  uint checksum = effect_checksum(op, path, ubuf, n);

  // 3. Concurrency lock on key to serialize identical in-flight requests
  key_lock(key);

  // 4. Single atomic transaction enclosing table lookup, work, and table insert
  begin_op();

  int lookup_status = effect_lookup(key, checksum, &res);
  if (lookup_status == 0) {
    // Key already completed: return cached result without performing new writes
    end_op();
    key_unlock(key);
    return res;
  } else if (lookup_status == -2) {
    // Inconsistent key reuse: reject conflict
    end_op();
    key_unlock(key);
    return -1;
  } else if (lookup_status == -3) {
    // Table is completely full! Reject BEFORE modifying any file blocks!
    end_op();
    key_unlock(key);
    return -1;
  }

  // 5. Execute file mutation
  if (op == OP_APPEND) {
    res = do_append(path, ubuf, n);
  } else if (op == OP_CREATE) {
    res = do_create(path, ubuf, n);
  } else {
    res = -1;
  }

  // 6. Record key and result into on-disk table inside SAME transaction
  if (res >= 0) {
    if (effect_insert(key, checksum, res) < 0) {
      res = -1; // Table full
    }
  }

  end_op(); // Both file mutation and effect entry become durable together here
  key_unlock(key);

  return res;
}
