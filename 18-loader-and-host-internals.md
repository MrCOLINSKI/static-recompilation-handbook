# Loader formats and host internals (verified in source)

Read from the reference recompiler's source on 2026-11-27. Complements 01-loading-and-image and 08-os-hle.

## The .nup package (`builder/crates/game-files/src/nup.rs`)

A decrypted Switch 2 dump (layout worked out from the file; little-endian):
- `0x000` `"NUP\x01"`; u64 TOC offset at +8, u64 TOC size at +0x10, **the TOC's SHA-256 at +0x18**, u64 data offset
  at +0x38, u64 file size at +0x40.
- `0x080` `"TOC\x01"`: u32 titles, u64 dirs, u64 files, u64 strings offset (from 0x80), u64 strings size.
- `0x0b0` titles, 0x40 bytes each: u64 title id, u32 root/exefs/romfs dir, u32 version, metadata offset/size at +0x20.
- Then dirs (24 B: name offset/len, first child, child count), files (80 B: name offset/len, u64 size, u64 data
  offset, u64 stored size, **SHA-256 of the file**, u8 codec 0 raw / 1 zstd, flags), the child list (u32 node indices:
  below the dir count a dir, else a file), and unterminated name strings.
- A file is stored raw or as one zstd frame whose content is the file. A romfs `.zs` file is zstd inside the game too,
  so it is "packed" only when its frame's content is itself a zstd frame.
- The built game folder records the package's size and TOC hash; at start the host verifies the .nup is the one it was
  built from (else `nup_moved` / `not_the_same_nup`) and then reads romfs files **in place** through an index.

## Code modules: NSO (`builder/crates/game-files/src/nso.rs`)

- 0x100-byte header: three segments (.text, .rodata, .data), each file offset, memory offset, size; compressed when
  flag bit 0/1/2 is set, with **LZ4** blocks, or (bit 7, Switch firmware 22.0.0+) **ZBIC** (a zstd-based format);
  bits 3-5 say a SHA-256 of the plain segment is at 0xA0. bss size at 0x3C, the **build id at 0x40**.
- `.text + 4` holds the offset of the **MOD0** header, which points at the ELF dynamic section, bss,
  `.eh_frame_hdr` and the module object.
- The dynamic section is AArch64 ELF: symbols, RELA and JMPREL relocations, and **DT_RELR** on every Switch 2 module
  (packed relative relocations: an even entry is an address, an odd one a bitmap of the next 63 words). A RELR
  relocation's addend is the word it relocates, read as shipped (before ExeFS patches).
- `.eh_frame_hdr`'s sorted table gives every function start with unwind info (a key discovery input).
- Module order as the system loader takes them: rtld, main, subsdk0..9, sdk.

## setjmp/longjmp in lifted code (`host/hos_setjmp.c`)

- Problem: guest `longjmp` ends with `BR x30` to setjmp's return address, which in lifted code is the middle of a C
  function, not an entry; and the setjmp caller may already have returned (on the console its stack frame is still
  intact, in lifted code it is a dead host frame).
- Solution: discovery makes each setjmp return address an entry; every call of a setjmp owner is wrapped in the
  caller's own frame: `sj = recomp_sj_push(c, rets...); if (recomp_sj_setjmp(sj) == 0) f_owner(c); else
  a64_icall(c, recomp_sj_target(sj)); recomp_sj_pop(sj);`. A guest jump that misses to a pushed return address is a
  longjmp: the guest registers are already restored by the guest's own longjmp, so the host `recomp_sj_longjmp`es back
  to that caller, which runs the owner's code from the return address.
- `recomp_sj_setjmp/longjmp` are hand-written assembly saving every Win64 callee-saved register (incl. xmm6-15), SP
  and return address: clang's `__builtin_setjmp` saved the wrong frame address on Win64 and corrupted reloads.

## Memory map (`host/hos.h`, `host/hos_mem.c`)

- Guest map: 0x01000000-0x07000000 system region (host-made guest objects: main stack, TLS blocks, thread regions;
  host-call slots at 0x06000000); 0x80000000 the image (rtld, main, subsdk*, sdk); heap from 64 GB up
  (SetHeapSize); address regions down from 512 GB.
- The window is reserved up front; "mapping" is bookkeeping and zeroing; pages commit on first touch.

## Synchronisation objects (`host/nn_os_sync.c`)

- Every guest `nn::os` object (mutex, condition variable, light/normal/system/timer events, semaphores, message
  queues, reader/writer locks, multi-wait) is a **host monitor** (SRW lock + condition variable + state) **found by the
  guest address of its struct**; the guest struct itself is left untouched.
- Objects the game never initialised (static initialisers) are created on first use.
- Mutexes are always recursive (relocking a non-recursive one would be a game bug on hardware anyway).
- Every blocking wait gives up the virtual core and takes it back after (see 15-code-walkthrough §10).

## Romfs reads (`host/romfs.c`, `host/romfs_index.c`, `host/nn_fs.c`)

File lookup order: developer overlay (`HOS_FS_OVERLAY`) -> mods -> the romfs read in place from the .nup through the
builder's index. Saves live outside the game folder (Windows `%APPDATA%\<game>`, Linux `$XDG_DATA_HOME/<game>`).
