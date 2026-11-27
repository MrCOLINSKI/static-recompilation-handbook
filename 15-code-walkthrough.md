# Code walkthrough: what the reference recompiler's code actually does (verified in source)

Read from the source on 2026-11-27, not from the design docs. Paths are relative to the reference recompiler's repository; line
numbers are from that checkout. This is the mechanism level: enough to rewrite each piece.

## 1. The guest model is one C struct and one address window (`builder/rt/a64.h`)

- `GuestContext` (864 bytes, offsets `_Static_assert`ed against the IR writer, a64.h:41): `x[32]` (X0-X30, **x[31] is
  SP**), `pc` (written only when a thread stops), `n, z, c, v` (NZCV, **one byte each**), `halted`, `vreg[32][2]`
  (Q0-Q31 as two u64), `tpidr_el0`, `tpidrro_el0` (Horizon's TLS region, also the IPC buffer), `fpcr`, `fpsr`, the
  exclusive monitor (`excl_addr/lo/hi/size/valid`), `thread` (OS object), `poll` (interrupt request), `piece` (entry
  block of a split function's next piece).
- **Guest memory = host memory + a constant**: `A64_PTR(a) = A64_HOST_BASE + a` (a64.h:64). The IR writer's default
  base is 0x1000_0000_0000 (16 TB, `llvm/src/lib.rs` Options::default). No translation table, no bounds check: the
  host reserves the whole 512 GB guest space at that base (`host/hos_main.c` reserve_guest: `VirtualAlloc(MEM_RESERVE)`
  on Windows, `mmap` on Linux), and commits pages on demand.
- **Every store marks pages**: `recomp_store*` = plain store + `A64_MARK(a, n)`, which release-stores 1 into
  `a64_dirty[page]` for the first and last byte's 4 KB page. With `A64_MARK_BITMAP`, only pages the GPU maps are marked
  (`a64_gpu_pages` bitmap). Stack stores (`*_sp`) never mark. The renderer reads and clears these marks to know which
  guest pages to re-capture: a software write-watch, cheaper than OS page protection.
- Polls: `A64_POLL(c)` = if `c->poll` set, clear it and call `a64_poll_cur()` (a64.h:149). Emitted on back edges.

## 2. Function lookup and indirect calls (`builder/rt/a64_rt.c`)

- `gen/table.c` holds `a64_fn_addr[]` (every lifted entry, ascending) and `a64_fn_ptr[]`.
- `a64_lookup(addr)` (a64_rt.c:40): addresses >= 4 GB are rejected (all code is below 4 GB). A **direct-mapped cache of
  2^18 slots**, index `(a>>2 ^ a>>20) & 0x3FFFF`; a slot is one atomic u64: `addr<<32 | (fn - &a64_lookup)` as a signed
  32-bit offset (so a racing thread reads an old or new entry, never a torn one). Miss: **binary search** of the sorted
  table, else `a64_lookup_host` (host functions at run-time addresses). Misses are cached too (`A64_NO_FN`).
- **Per-site two-slot inline cache** (`site_call`, a64_rt.c:181; IR side `llvm/src/lib.rs` site_call): each BLR/BR site
  has a `[2 x i64]` global. Slot 0 is tested inline in the IR (`lshr 32 == target` then call
  `&a64_lookup + sext(lo32)`); slot 1 and filling happen in C. Only the first two distinct targets are kept (so a
  megamorphic site does not keep rewriting a line other threads read).
- Devirtualisation: a BLR with a known usual target compiles to `if (x == usual) call f_usual else site_call`.
- A call to no function: `a64_call_miss` (the OS layer claims host-call addresses) else trap.

## 3. Atomics (`a64_rt.c:217`)

- `LDXR` = seq_cst load, remember (address, size, **value**) in the context. `STXR` succeeds iff address and size
  match and a **compare-and-swap against the remembered value** succeeds. This is value-based (it accepts an ABA write
  the hardware monitor would reject), which is safe for lock and counter idioms and works across real host threads.
- Pairs: `LDXP/STXP` of 2x64 use a 128-bit CAS (`cmpxchg16b`, hence `-mcx16`). The successful store marks pages
  after the CAS (a mark first could be cleared and read with the old bytes).
- `CNTPCT_EL0` = host QPC (Windows) or CLOCK_MONOTONIC scaled to 19.2 MHz with a 32.32 fixed-point multiplier.

## 4. Discovery (`builder/crates/cfg/src/walk.rs`, `table.rs`)

- `run()` (walk.rs:98): walk every entry in address order (hooks excluded) -> retry missed jump tables once all are
  known, re-walk the functions that gained one -> PLT stubs -> setjmp owners (whose BL return addresses become new
  entries, walked).
- `walk(entry)` (walk.rs:131): a worklist; scan forward from a pc until it hits an instruction already in the body,
  **another entry**, or non-code. `B` ends the run after queueing the target; `B.cond/CBZ/TBZ` queue the target and
  fall through; `BR` asks `jump_table` and queues every target; `RET`/traps end; `BL` is recorded as a call (not
  followed: the callee is its own entry).
- PLT recognised by exact masked words (walk.rs:208): `adrp x16 / ldr x17,[x16,#off] / add x16 / br x17`, the target
  read from the relocated GOT slot.
- **Jump tables** (`table.rs:136` jump_table / `window_table`): symbolically execute a window of instructions before the
  BR (cut at an authenticated return). Values tracked per register: `Const` (from ADRP/ADR/ADD-imm), `Reg`, `RegOff`,
  `Load{base,index,size,signed}` (register-offset LDR), `Add(a, b, shift)`. Recognise **target = base + (Load(table,
  idx) << k)**. Bound: a `CMP idx, #imm` followed by `B.HI/B.HS` gives count imm+1 (honouring CMP's `lsl #12` flag: a
  real bug when ignored); else a bound found by walking predecessor paths from the table load (masks like `and #3` -> 4);
  the larger of a general bound and the made one; capped at 4096. A table address set before the window is found from
  every ADRP+ADD constant reaching the BR through predecessors (union of tables). With no bound: read entries until one
  leaves the function's unwind range (`.eh_frame_hdr` extents). A `BR` of a code constant (`adr x19, label; br x19`) is a
  one-target "table".

## 5. One function from words to IR (`builder/crates/lift/src/lib.rs`)

- Block starts = entry, branch targets, fall-throughs after branches, jump-table targets, edit labels.
- `instruction()` (lib.rs:407) by `Flow`:
  - `Next` -> `sem::lower` (semantics); `Undefined`/`Unsupported` -> `Term::Trap{pc, word}`.
  - `Jump` -> `transfer()`: same function -> block edge (**`poll` flag set when target <= from**: a back edge); another
    entry -> `Dest::Tail` (a tail call); elsewhere -> `BadTarget`.
  - `CondJump` -> `Term::Branch{cond, then, otherwise}` (allow-sites insert a check block).
  - `Call` (BL): `X30 = pc+4` is set (so guest code that reads LR sees the real value), then `Op::Call{target}` - **a
    real host call**: the guest call stack is the host stack; guest `RET` -> `Term::Return` -> host `ret`. setjmp owners
    get `Op::SetjmpCall` (host setjmp, `returns_twice`, resume through `recomp_sj_target`).
  - `CallReg` (BLR) -> `Op::CallIndirect{target, usual}`.
  - `JumpReg` (BR) -> `Term::Switch` over the table's distinct targets, else `Term::IndirectJump`.
  - `Svc` -> `Op::Svc{imm}` inline; the block continues after it.
- Edits are written around/instead of the instruction (`edited`, lib.rs:376): before, branch, replace, after; entry
  code gets its own head block so a branch back to the entry does not rerun it.

## 6. IR to LLVM (`builder/crates/llvm/src/lib.rs`)

- Each function: `define void @f_<entry>(ptr noalias nocapture %c)`.
- `Op::Call`: spill the locations the callee may read, `call void @f_<t>(ptr %c)`, reload what it may have written
  (`around`; with `callee_saved`, X19-X29 and SP are assumed preserved and not reloaded).
- `Op::Svc`: spill/reload around `call void @a64_svc(ptr %c, i32 imm)`.
- Tail edge: `musttail call void @f_<t>(ptr %c)` then `ret`. Split-function piece edges: musttail to the piece.
- `Term::Switch`: an LLVM `switch` on the guest address with a default that does the generic indirect jump (a stale or
  missed case still works). `Term::IndirectJump`: spill everything, `site_call(..., a64_ijump_site)`, `ret void`.
- Back-edge poll: atomic load of `c->poll`, unlikely branch to clear + `a64_poll_cur()`.
- `Op::Checked` (fast/slow float): `br i1 slow, call @helper, join; phi(fast, helper)` with an unlikely weight.

## 7. Boot (`host/hos_main.c:1270-1336`)

1. Reserve the 512 GB guest window at the fixed host base; load `image.bin` (the image the builder relocated) at
   guest 0x80000000; mods and cheats initialised; open the window/display.
2. `hos_boot_main_thread()`: the host's main thread becomes guest thread 1 (its context, a main stack in the system
   region 0x01000000-0x07000000, TLS).
3. Run what rtld and `nn::init::Start` would, by `call_guest(c, addr, sp)` = `a64_lookup(addr)(c)` with x0=x1=0,
   x30=0 and SP set: `_init_libc0` -> `nnosInitialize(main thread handle, no args)` -> `_init_libc1` ->
   `nninitStartup` -> `_init_libc2` -> every module's `DT_INIT` in rtld order -> **`nnMain`**.
   `nninitInitializeSdkModule` (which opens IPC sessions to sm:, fs, etc.) is deliberately not run: HLE replaces those
   services.

## 8. HLE binding (`host/hos.h:25`)

- `HLE(mangled)` defines `void imp_<mangled>(Ctx *c)`: **the same signature as a lifted function**. Arguments in
  `c->x[0..7]` (floats in `vreg`), result in `c->x[0]`. The image build hooks the symbol both at its import and at the
  SDK's own definition, so lifted SDK code calling it internally lands in the host too. The lift emits a direct call to
  `imp_...` where it would have called the guest function. Unimplemented imports: generated stubs that log the first
  call and return 0 (`a64_unimplemented`).
- Function pointers to host code (NVN's proc tables from `nvnDeviceGetProcAddress`, callbacks): `hos_hostcall(name, fn)`
  allocates a fake guest address in a 16-byte-slot range at 0x06000000 (no memory behind it). A BLR to it misses the
  function table and `a64_call_miss` / `a64_lookup_host` resolves it to the host function.
- Game-side host functions call back into guest code with `game_call()` (host/game_call.c): checks it is on the right
  guest thread with its own context, takes a virtual core if needed, saves the context, sets args/SP/LR=0, calls
  `a64_lookup(fn)(c)`, restores.

## 9. System calls and IPC (`host/hos_svc.c:374`)

- `a64_svc(c, imm)` is a `switch` over Horizon SVC numbers: SetHeapSize, memory permission/attribute (no-ops),
  Exit/Sleep thread, priorities and core masks, QueryMemory, ArbitrateLock/Unlock, WaitProcessWideKeyAtomic /
  SignalProcessWideKey (condition variables), WaitForAddress/SignalToAddress, GetSystemTick, Break, OutputDebugString,
  Map/UnmapPhysicalMemory, GetInfo...
- IPC fallback: `ConnectToNamedPort` returns a fake session; `SendSyncRequest` writes an **empty CMIF success reply**
  ("SFCO", result 0, zeroed outputs) into the thread's IPC buffer at TPIDRRO_EL0, so any service client the SDK still
  runs sees success instead of crashing.

## 10. Threads and virtual cores (`host/hos_thread.c`)

- Each guest thread is a real host thread (`thread_main`, hos_thread.c:569): set x0 = arg, x30 = 0, SP = top of its
  guest stack; run the SDK's thread-start hook (`a64_icall` of musl's TLS setup, then read the thread pointer at
  TLR+0x1F0 into `tpidr_el0`) so every thread gets its own TLS/DTV; then `a64_lookup(entry)(c)`; then the exit hook.
- **Virtual cores** (hos_thread.c ~1795): the Switch gives the game three cores, and games rely on per-core state and
  cooperative assumptions. A guest thread must **hold** one of `hos_cores()` cores while running guest code; it gives
  it up at every blocking point (cond-var sleep, waits, sleep, NVN waits, yield, exit). A free core goes to the best
  waiter (lowest priority value, then longest waiting). A better waiter asks a holder to yield (`vc_kick`, via
  `c->poll`), honoured at its next checkpoint (every nn::os call and SVC). Deadlock breaker: after 2 s a waiter
  "escapes" and runs without a core; starvation: after 1 s a waiter jumps the queue.
- Host code that blocks (the GPU replay at submit) gives the core away (`hos_vcore_away`) and takes it back after.

## 11. Graphics (`host/nvn_native.c`, `gpu/render/rx_nvn.h`, `gpu/vk/vk_replay.cpp`)

- NVN calls arrive as `NV(name)` host functions (args from guest registers, pointers are guest addresses). Objects
  with semantics (device, memory pools, buffers, textures, samplers, descriptor pools, queues, windows, syncs,
  events) are implemented **in place in the game's object memory**. Calls that only set state or do GPU work (binds,
  draws, clears, copies) are **recorded as commands in host memory**. A function never seen called stops the game with
  its name (no silent wrong result).
- GPU addresses: identity with guest addresses for ordinary pools; virtual (sparse) pools get addresses above 4 GB
  with a 64 KiB page table.
- `nvnQueueSubmitCommands` (nvn_native.c:2513): copy the command-buffer handles, resolve deferred texture tables
  **at submit time** (when the console's GPU would read them; games rewrite them right after), give up the virtual core,
  and hand the handles to the replay (`rx_nvn_submit_q`), which replays them on Vulkan 1.3 from captured pages.
- Texture storage follows the Tegra/NVIDIA block-linear layout (`nvn_layout.c`, after deko3d) so the renderer can
  detile game-written textures.

## What this means for replicating it

The whole system rests on four contracts: (1) **one context struct** shared by lifted code, runtime and host, with
asserted offsets; (2) **one function signature** `void f(Ctx*)` for lifted functions, HLE functions and host calls, so
any of them can stand in for another; (3) **guest address = host address - constant**, so pointers need no translation
and host code can read game data structures directly; (4) **the host call stack is the guest call stack**, so BL/RET
are native call/ret and only setjmp/longjmp and indirect jumps need runtime help.
