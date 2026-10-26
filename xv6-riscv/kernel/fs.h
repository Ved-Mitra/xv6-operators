// On-disk file system format.
// Both the kernel and user programs use this header file.

#define ROOTINO 1    // root i-number
#define BSIZE   1024 // block size

// Disk layout:
// [ boot block | super block | log | inode blocks |
//                                          free bit map | data blocks]
//
// mkfs computes the super block and builds an initial file system. The
// super block describes the disk layout:
struct superblock {
  uint magic;      // Must be FSMAGIC
  uint size;       // Size of file system image (blocks)
  uint nblocks;    // Number of data blocks
  uint ninodes;    // Number of inodes.
  uint nlog;       // Number of log blocks
  uint logstart;   // Block number of first log block
  uint inodestart; // Block number of first inode block
  uint bmapstart;  // Block number of first free map block
  uint effectstart;// Block number of first effect table block
  uint neffect;    // Number of effect table blocks
};

// Effect table definitions (Project 4: Exactly-once syscalls across crashes)
#define OP_APPEND 1
#define OP_CREATE 2

#define EFFECT_BLOCKS 4 // Number of reserved blocks for effect table
struct effect_entry {
  uint64 key;      // 8 bytes: 0 = empty slot, non-zero = idempotency key
  int    result;   // 4 bytes: stored syscall return value
  uint   checksum; // 4 bytes: hash of (op, path) to verify matching payload
};

#define ENTRIES_PER_BLOCK    (BSIZE / sizeof(struct effect_entry)) // 1024 / 16 = 64
#define TOTAL_EFFECT_ENTRIES (EFFECT_BLOCKS * ENTRIES_PER_BLOCK)   // 4 * 64 = 256


#define FSMAGIC 0x10203040

#define NDIRECT   12
#define NINDIRECT (BSIZE / sizeof(uint))
#define MAXFILE   (NDIRECT + NINDIRECT)
#define NLINK_MAX 32767 // nlink is a short; refuse links past its maximum

// On-disk inode structure
struct dinode {
  short type;              // File type
  short major;             // Major device number (T_DEVICE only)
  short minor;             // Minor device number (T_DEVICE only)
  short nlink;             // Number of links to inode in file system
  uint size;               // Size of file (bytes)
  uint addrs[NDIRECT + 1]; // Data block addresses
};

// Inodes per block.
#define IPB (BSIZE / sizeof(struct dinode))

// Block containing inode i
#define IBLOCK(i, sb) ((i) / IPB + sb.inodestart)

// Bitmap bits per block
#define BPB (BSIZE * 8)

// Block of free map containing bit for block b
#define BBLOCK(b, sb) ((b) / BPB + sb.bmapstart)

// Directory is a file containing a sequence of dirent structures.
#define DIRSIZ 14

// The name field may have DIRSIZ characters and not end in a NUL
// character.
struct dirent {
  ushort inum;
  char name[DIRSIZ] __attribute__((nonstring));
};
