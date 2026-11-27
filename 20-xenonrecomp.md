# XenonRecomp, XenosRecomp and UnleashedRecomp (Xbox 360)

Repos (shallow clones read 2026-11-27): XenonRecomp `ddd128bc` https://github.com/hedge-dev/XenonRecomp ·
XenosRecomp `70a084c2` https://github.com/hedge-dev/XenosRecomp · UnleashedRecomp `700bbd2c`
https://github.com/hedge-dev/UnleashedRecomp . Paths below are relative to each repo; `UR/` = UnleashedRecomp,
`XR/` = XenonRecomp, `XS/` = XenosRecomp.

## 1. Identity

- **What**: XenonRecomp converts an Xbox 360 executable (XEX2) into C++ source; XenosRecomp converts Xbox 360
  (Xenos) shader binaries into HLSL, then DXIL and SPIR-V; UnleashedRecomp (*Sonic Unleashed: Recompiled*) is the
  runtime, kernel reimplementation and renderer that makes that C++ run. **[docs]** (XR/README.md, XS/README.md)
- **Target**: Xenon CPU (3-core, 2-way SMT, 64-bit PowerPC with VMX128: 128 vector registers, big-endian, 32-bit
  pointers), Xbox 360 kernel (`xboxkrnl.exe`) and XAM (`xam.xex`), Xenos GPU driven through Microsoft's Xbox D3D
  library linked into the game.
- **Host**: x86-64 (SSE4.1/AVX intrinsics through SIMDe) and ARM64 (SIMDe plus an FPCR path,
  `XR/XenonUtils/ppc_context.h:236-255`); Windows, Linux (and macOS code paths exist in `UR/UnleashedRecomp/os/macos/`).
  Graphics: D3D12 or Vulkan through the plume RHI (`UR/UnleashedRecomp/gpu/video.cpp:101-117`). **[code]**
- **Language/licence**: C++20, Clang 18+ required (generated code relies on Clang builtins and codegen). XenonRecomp and
  XenosRecomp MIT; UnleashedRecomp GPL-3.0 (`UR/COPYING`). **[docs]/[code]**
- **Users**: UnleashedRecomp is the main user and the source of every tuned heuristic (jump-table patterns, shader
  container fields). README explicitly says "inspired by N64: Recompiled" and that the CPU translation heavily references
  Xenia's PPC translator. **[docs]**
- **Maturity**: UnleashedRecomp is a shipped, fully playable PC port. XenonRecomp/XenosRecomp are honest about being
  game-tuned: "Do not expect the recompiler to work out of the box." (XS/README.md) **[docs]**

## 2. Pipeline at a glance

1. User supplies `default.xex`, the title update `default.xexp` and `shader.ar` in `UnleashedRecompLib/private/`
   (`UR/docs/BUILDING.md`). **[docs]**
2. XenonRecomp applies the XEXP delta patch, decrypts (AES), decompresses (LZX) and maps the PE image
   (`XR/XenonRecomp/recompiler.cpp:13-94`, `XR/XenonUtils/xex.cpp:127-350`). **[code]**
3. Offline helper XenonAnalyse pattern-matches jump tables into `SWA_switch_tables.toml` (372 tables). **[code]**
4. XenonRecomp discovers functions (save/restore helpers from TOML, explicit TOML boundaries, `.pdata`, `bl` targets,
   linear sweep), then prints one C++ function per guest function, 256 per file, into `ppc/ppc_recomp.N.cpp`
   (`XR/XenonRecomp/recompiler.cpp:96-255, 2503-2620`). **[code]**
5. XenosRecomp scans the patched XEX and decompressed `shader.ar` for shader containers, emits HLSL, compiles it with DXC
   to DXIL and SPIR-V, and embeds both zstd-compressed in `shader_cache.cpp` (`XS/XenosRecomp/main.cpp:70-209`). **[code]**
6. Clang compiles the generated C++ into a static library `UnleashedRecompLib` with `-ffp-model=strict`
   (`UR/UnleashedRecompLib/CMakeLists.txt:1-90`), linked with the hand-written runtime. **[code]**
7. At run time: reserve 4 GiB, fill the indirect-call table, copy the installed XEX image into guest memory, mount
   content, create the D3D12/Vulkan device, start the guest entry point on a host thread
   (`UR/UnleashedRecomp/main.cpp:62-170, 344-364`). **[code]**

## Loading

XEX2 is a wrapper around a PE image. `Xex2LoadImage` (`XR/XenonUtils/xex.cpp:127`) decrypts the session key with the
retail key and AES-CBC (`:145-161`), then handles three compression modes: none, "basic" (data+zero runs, `:172-196`)
and "normal" (SHA-1-verified block chain feeding LZX, `:197-257`). Sections are mapped by PE section headers, code
flagged by `IMAGE_SCN_CNT_CODE` (`:282-294`). The base and entry come from XEX optional headers, not the PE
(`:267-277`). **[code]**

Title updates are binary deltas: `XexPatcher::apply` produces a patched XEX that is cached on disk
(`patched_file_path`) and reused (`recompiler.cpp:18-45`). **[code]**

**Import binding** is the most interesting part. For each import thunk of `xam.xex` or `xboxkrnl.exe`, the loader looks up
the ordinal in generated tables (`XR/XenonUtils/xbox/*_table.inc`), adds a function symbol named `__imp__<Name>` at the
thunk address, and overwrites the 16-byte thunk with `nop; nop; nop; blr` (`xex.cpp:327-343`). The thunk becomes an
ordinary recompiled "function" whose symbol is never defined by generated code, so the runtime must define it; the
linker does the binding. **[code]** No relocation is needed: Xbox 360 executables load at a fixed address
(Sonic: around `0x82000000`, per the TOML addresses). No overlays, no dynamic modules.

At run time UnleashedRecomp does its own minimal XEX load (`UR/UnleashedRecomp/main.cpp:122-170`): it copies the
(already decrypted and decompressed by the installer) image to `g_memory.Translate(security->loadAddress)` so that the
game's data sections live at their original guest addresses, and reads the XDBF resource (achievements).

Difference from the reference: the reference recompiler handles four relocatable NSO modules with RELR relocations; here
one fixed-address image, imports bound by symbol name at link time, and a delta-patch step for title updates.

## Code discovery

`Recompiler::Analyse` (`XR/XenonRecomp/recompiler.cpp:96-255`) builds the function list in this order **[code]**:

1. **Register save/restore helpers** (`__savegprlr_14..31`, `__restfpr_*`, `__savevmx_14..127` ...). The Xbox compiler
   emits them as fall-through ladders; each entry point is a separate symbol whose size is computed from its index
   (`:98-169`). Their start addresses must be given in the TOML (byte patterns listed in the README). **[code]/[docs]**
2. **Explicit boundaries** from TOML `functions = [...]` (`:171-175`); Sonic lists ~30 functions that contain jump
   tables and are not in `.pdata` (`UR/UnleashedRecompLib/config/SWA.toml:29-60`).
3. **`.pdata`** (`IMAGE_CE_RUNTIME_FUNCTION`, byte-swapped begin + length*4) (`:177-194`): every function with a stack
   frame is listed there - the Xbox 360 counterpart of the reference's unwind tables.
4. **`bl` targets** inside code sections, sized by `Function::Analyze` (`:196-221`).
5. **Linear sweep**: walk each code section; skip `invalid_instructions` byte patterns (padding, exception-handler data
   embedded between functions, `SWA.toml:76-82`); where no symbol starts, analyse a new function (`:223-251`).

`Function::Analyze` (`XR/XenonAnalyse/function.cpp:41-246`) is a block-stack walker: conditional branches push
fall-through and target blocks, `b` forward pushes the target, `b` backwards before the function base is treated as a
tail call, `blr`/`bctr`/zero word end a block. Then it sorts blocks and **cuts at the first discontinuity**
(`:213-237`); size = furthest block end. A special case recognises an 8-byte "shifted pointer tail call" (`:45-49`).
It does not follow jump tables, which is why jump-table functions need manual boundaries. **[code]**

**Jump tables** are found offline by XenonAnalyse (`XR/XenonAnalyse/main.cpp`) by instruction-ID pattern search for four
code shapes (`:253-306`): absolute (`lis/addi/rlwinm/lwzx/mtctr/bctr`), computed (byte table shifted), byte-offset and
halfword-offset. `ScanTable` walks back up to 32 instructions for the bounding `bgt/ble` and the `cmplwi` that gives the
index register and case count (`:104-135`); `ReadTable` recomputes the table address from the `lis/addi` pair and reads
big-endian entries (`:24-102`). Output: `[[switch]] base, r, default, labels` TOML. During recompilation a `bctr` at a
registered address becomes a real C++ `switch` with `goto loc_X` per case and `__builtin_unreachable()` default
(`recompiler.cpp:609-635`); the recompiler warns if a `bctr` is preceded by the typical `nop`/`mtctr r0` pattern with no
table registered (`:2427-2428`). **[code]**

**Indirect calls** (`bctrl`, and `bctr` without table) go through `PPC_CALL_INDIRECT_FUNC` (see Runtime).

Difference: the reference does recursive descent from symbols/unwind tables and finds jump tables by symbolic execution;
XenonRecomp uses `.pdata` + linear sweep + per-compiler-version byte patterns, and pushes everything it cannot prove into
a human-edited TOML. The README admits other games will need new patterns.

## Decoding and semantics

Decoding uses a vendored binutils PowerPC disassembler (`XR/thirdparty/disasm/ppc-dis.c`) extended with VMX128; the
recompiler switches on `insn.opcode->id` (323 `case PPC_INST_` labels in `recompiler.cpp`). Two VMX128 unpack opcodes
that disassemble wrongly are fixed up by operand value (`:522-524`). An unknown opcode prints a warning and the function
is marked not fully recompiled (`:2430-2434`); unhandled D3D pack/unpack sub-types emit `__builtin_debugtrap()`
(`:2039-2041`, `:2215-2217`) - "trap, don't fail", like the reference. **[code]**

**Registers** are unions (`PPCRegister`: u8..u64, f32, f64; `ppc_context.h:126-138`). Instructions compute on 64-bit
GPRs (`add` is `.u64 + .u64`), word ops use `.u32`/`.s32` views.

**Condition register**: not packed bits. Each of the eight fields is a struct of four bytes `lt, gt, eq, so`
(`ppc_context.h:147-192`) with `compare<T>()` templates; signed/unsigned is chosen by the template type. Record forms
(`add.` etc.) append `cr0.compare<int32_t>(rD.s32, 0, xer)` (`recompiler.cpp:530-531`), and a self-check warns if a
`.`-suffixed opcode produced no `cr0`/`cr6` write (`:2270-2277`). `mfcr` rebuilds a 32-bit word from 32 byte flags
(`:1235-1241`); `mtcr` the reverse (`:1272-1278`). Byte-per-flag makes every branch a byte test that Clang turns into
`setcc`/`jcc`. `mfocrf` is hard-wired to cr6 (`:1257-1260`, TODO). **[code]**

**XER** is likewise `so, ov, ca` bytes (`ppc_context.h:140-145`). Carry is computed explicitly per instruction
(`adde` `:534-540`, `subfe` `:1700-1706`, `addic` `:549-554`); overflow (`o` forms) is mostly not modelled. **[code]**

**Branches**: `b` inside the function becomes `goto loc_X`; outside it becomes a call followed by `return` (tail call)
(`:597-607`). Conditional branches out of the function become `if (...) { call; return; }` (`:407-421`). `blr` is
`return` (`:710-712`); `bl` is a direct C++ call and execution continues (`:695-700`). `bdnzf` assumes the `eq` bit
because "all the instructions in the game do that" (`:665-669`). **[code]**

**Endianness**: all integer loads/stores byte-swap through macros (`PPC_LOAD_U32 = __builtin_bswap32(*(volatile
uint32_t*)(base + x))`, `ppc_context.h:34-102`). They are `volatile` "to prevent Clang from doing unsafe code
reordering" (README). **Vectors are reversed as a whole 16-byte unit** instead of per element: `lvx` loads and shuffles
with `VectorMaskL` (`recompiler.cpp:1138-1146`), `stvx` shuffles back (`:1636-1642`). Every lane-sensitive instruction is
then rewritten in mirrored form: `vmsum3fp128` uses `_mm_dp_ps` mask `0xEF` (sums lanes yzw, i.e. guest xyz)
(`:1947-1951`); `vpermwi128` maps each selector to `3 - x` (`:1985-1995`); `vperm` uses a custom
`simde_mm_perm_epi8_` that indexes `15 - (c & 15)` (`ppc_context.h:656-661`); D3D colour pack/unpack uses index tables
`{3,0,1,2}` (`recompiler.cpp:2003-2015`, `:2194-2201`). **[code]**

**VMX128 specifics**: 128 vector registers in the context (`ppc_context.h:411-544`); D3D-specific `vpkd3d128` /
`vupkd3d128` (colour, float16_4, 2 shorts) are expanded to scalar code with exact clamping rules (`:1997-2043`,
`:2189-2219`); `vctsxs` saturating convert and unsigned compares are synthesised from SSE (`ppc_context.h:663-683`).

**Atomics**: `lwarx` stores the loaded (big-endian) word into a `reserved` register (`recompiler.cpp:1189-1195`);
`stwcx.` is `cr0.eq = __sync_bool_compare_and_swap(addr, reserved, bswap(rS))` (`:1658-1666`). This is value-based
LL/SC (ABA-blind), the same trade-off as the reference's exclusive monitor emulation. `sync`, `lwsync`, `eieio`-
paired stores, cache hints (`dcbt`, `dcbf`) and traps (`tw*`, `td*`) are no-ops (`:799-813`, `:1211-1213`,
`:1713-1735`); `dcbz`/`dcbzl` are 32/128-byte memsets (`:815-827`). `mftb` reads `__rdtsc()` (`:1262-1264`). **[code]**

## IR and passes

There is **no IR**. The recompiler prints C++ text instruction by instruction with `fmt` into a string
(`recompiler.cpp:266` prints the disassembly as a comment before each instruction). All optimisation is delegated to
Clang. The only "passes" are textual decisions made while printing:

- **Register promotion by ABI assumption** (the main optimisation): configuration flags turn CTR, XER, the reservation,
  CR fields, "non-argument" registers (r0, r2, r11, r12, f0, v32-v63) and non-volatile registers (r14-r31, f14-f31,
  v14-v31, v64-v127) into C++ locals instead of `ctx.` fields (`recompiler.cpp:269-340`). Locals used are declared at
  the top of the function after the body is printed (`:2454-2498`), and `ppc_config.h` `#define`s remove those fields
  from `PPCContext` entirely (`:2513-2528`, `ppc_context.h:304-545`), so a mismatch is a compile error. With
  non-volatiles local, calls to `__save*/__rest*` helpers are dropped (`:391-394`). README: about 20 MB smaller
  executable and "several milliseconds" lower frame times. **[code]/[docs]**
- **FPU/VMX flush-mode tracking** (`csrState`, see Floating point).
- **Label set**: a pre-scan collects branch targets, switch labels and mid-asm-hook jump targets so only needed
  `loc_X:` labels are printed (`:2291-2371`).

Difference: the reference builds its own SSA-in-block IR with a verifier and passes, then LLVM IR. XenonRecomp's
correctness argument for register promotion is the *compiler ABI*, not dataflow: it is valid only because MSVC-for-Xbox
code never keeps a non-volatile register live across a call in a way the callee can observe, and never uses exceptions.
The reference's notes warn that lifting to C text and patching text is fragile; hedge-dev avoids text patching entirely
by making hooks part of generation (TOML) and linkage (weak symbols).

## Code generation and ABI

Every guest function becomes `extern "C" void __imp__sub_XXXXXXXX(PPCContext& __restrict ctx, uint8_t* base)` plus a
weak, `noinline` wrapper `sub_XXXXXXXX` that calls it (`recompiler.cpp:2384-2452`, macros at
`ppc_context.h:27-32`). The second argument is the guest memory base, passed explicitly so it can live in a register;
`PPC_FUNC_PROLOGUE()` tells Clang `base` is 32-byte aligned (`ppc_context.h:32`). Calls are direct C++ calls
`sub_X(ctx, base);` (`recompiler.cpp:397`); returns are C++ returns; the link register is not needed (`skip_lr`), so
the guest return address is the host return address. The guest stack is real guest memory addressed through `r1`; host
stack depth grows with guest call depth (no musttail), so UR gives pthreads an 8 MiB stack
(`UR/UnleashedRecomp/cpu/guest_thread.cpp:44-65`). **[code]**

Output files: `ppc_config.h` (feature defines, `PPC_IMAGE_BASE/SIZE`, `PPC_CODE_BASE/SIZE`), a copy of
`ppc_context.h`, `ppc_recomp_shared.h` (extern declarations of every symbol), `ppc_func_mapping.cpp`
(`PPCFuncMappings[] = {guest, host}`), then `ppc_recomp.N.cpp` with 256 functions each (`:2503-2620`). UR's CMake lists
`ppc_recomp.0..260.cpp` (`UR/UnleashedRecompLib/CMakeLists.txt:24-26`), i.e. up to ~66,800 functions **[inferred]**.

`setjmp`/`longjmp` at TOML-given addresses are replaced inline by host `setjmp` on a `jmp_buf` stored in guest memory at
`r3`, saving and restoring the whole `PPCContext` copy (`recompiler.cpp:374-384`); the README notes the guest buffer is
big enough because the Xbox context (128 vector registers) is huge. C++ exceptions are unsupported. **[code]/[docs]**

Host-to-guest and guest-to-host ABI glue is template code in UR, not generated: `HostToGuestFunction<Func>` reads
integer args from r3-r10 (then the stack at `r1 + 0x54 + 8*i`), floats from f1-f13, converts pointer arguments by adding
`base`, and writes results to r3/f1 (`UR/UnleashedRecomp/kernel/function.h:40-308`). `GuestToHostFunction` builds a
fresh `PPCContext` copying r1, r13 and FPSCR and calls a recompiled function (`:310-349`). `GUEST_FUNCTION_HOOK(sub,
fn)` and `GUEST_FUNCTION_STUB(sub)` define the symbol (`:351-355`). **[code]**

## Runtime and guest model

**Memory window**: `Memory::Memory()` reserves and commits 4 GiB (`PPC_MEMORY_SIZE = 0x100000000`), preferably at host
address `0x100000000`, otherwise anywhere, and makes the first 4 KiB no-access so guest null dereferences fault
(`UR/UnleashedRecomp/kernel/memory.cpp:64-87`). A guest pointer is a `uint32_t` offset; translation is `base + offset`
(`memory.h:32-46`). Since the offset is 32 bits and the window is exactly 4 GiB, **no bounds check is needed** - every
`base + u32` lands inside the reservation. Typed guest data in host code uses `be<T>` (swaps on read/write) and
`xpointer<T>` (stores a 32-bit offset) (`XR/XenonUtils/xbox.h:28-119`). **[code]**

**Indirect-call table inside the guest window**: `PPC_LOOKUP_FUNC(base, a)` is
`*(PPCFunc**)(base + PPC_IMAGE_BASE + PPC_IMAGE_SIZE + (a - PPC_CODE_BASE) * 2)` (`ppc_context.h:110-114`): every 4-byte
guest instruction slot maps to an 8-byte host pointer stored just after the image in the same 4 GiB reservation. At
start-up the constructor fills it from `PPCFuncMappings` (`memory.cpp:89-93`). An indirect call is one load and one
call, no hashing, no cache. The README says this replaced an 8 GB separate allocation that caused too much memory
pressure. The table also accepts *new* guest addresses: UR appends host functions past `PPC_CODE_BASE + PPC_CODE_SIZE`
(see GPU). **[code]/[docs]**

**Heaps**: o1heap instances over guest memory: a "virtual" heap at `0x20000..0x7FEA0000` and a "physical" heap at
`0xA0000000..0x100000000` (`UR/UnleashedRecomp/kernel/heap.cpp:6-13`). The game's own allocators are replaced:
`RtlAllocateHeap`, `RtlFreeHeap`, `XAllocMem`... are hooked at their *game* addresses (`heap.cpp:125-131`). **[code]**

**Threads**: one host thread per guest thread. `GuestThreadContext` allocates PCR (0xAB0) + TLS (0x100) + TEB (0x2E0)
+ 256 KiB stack in guest memory, writes the TLS/TEB pointers and CPU number into the PCR, sets `r1` to the stack top and
`r13` to the PCR, loads FPSCR from the host and stores the context in a `thread_local` pointer
(`UR/UnleashedRecomp/cpu/guest_thread.cpp:8-36`, `cpu/ppc_context.h:3-13`). Guest code that reads `r13` finds a
plausible PCR. Synchronisation primitives use `std::atomic_ref` directly on guest memory with the thread id taken from
`r13` (e.g. `RtlEnterCriticalSection`, `UR/UnleashedRecomp/kernel/imports.cpp:691-710`; spin locks `:757-775`).
**[code]**

Difference: the reference uses a guest memory window too, but with page marks, polls and virtual cores; here there are
no polls, no preemption model and no page tracking - guest threads are plain host threads.

## Floating point

FPRs hold doubles; single-precision ops compute in double and round with `double(float(...))` (`fadds`
`recompiler.cpp:883-886`). `fmadd` is emitted as `a * b + c` (`:923-926`), and the generated library is compiled with
`/fp:strict` / `-ffp-model=strict` (`UR/UnleashedRecompLib/CMakeLists.txt:7-11`), so Clang does not contract it: the
result is two roundings, not PowerPC's single fused rounding **[inferred]**. `fctiwz` and friends clamp the positive
overflow explicitly (`:898-911`). `fcmpu` sets `un` for NaN (`ppc_context.h:167-173`).

The key Xenon quirk: **the scalar FPU keeps denormals, VMX always flushes them**. Both map to the same host MXCSR (or
FPCR on ARM64). `PPCFPSCRRegister` caches the CSR and offers `enableFlushMode()/disableFlushMode()`
(`ppc_context.h:214-302`). The recompiler tracks a `CSRState` (Unknown/FPU/VMX) while printing; each FPU instruction calls
`printSetFlushMode(false)`, each VMX float instruction `printSetFlushMode(true)`, and a toggle is emitted only on change
(`recompiler.cpp:423-434`). State becomes Unknown after any call (`:647`, `:699`) and at every label (`:2404-2410`),
forcing a checked (cheap, `[[unlikely]]` branch) toggle. Rounding mode: `mtfsf` maps PPC RN bits to host rounding bits
(`ppc_context.h:260-271`, `recompiler.cpp:1284-1286`). **[code]**

Difference: the reference has an explicit float model with fast/slow paths and double-rounding rules. XenonRecomp relies
on the host being IEEE-equivalent for doubles and handles only the denormal split and rounding mode.

## OS / HLE

The boundary is **mixed**: kernel and XAM imports (by name), plus selected statically linked SDK/engine functions (by
address).

- **Imports**: UR defines 196 `GUEST_FUNCTION_HOOK(__imp__X, X)` entries in `UR/UnleashedRecomp/kernel/imports.cpp`
  (e.g. XAM content and UI at `:1615-1644`); 129 bodies are `LOG_UTILITY("!!! STUB !!!")` stubs. **[code]**
- **Above the kernel**: the XAPI file layer (`XCreateFileA`, `XReadFile`, `XFindFirstFileA`...) is hooked at game
  addresses (`kernel/io/file_system.cpp:417-428`), heaps likewise (`heap.cpp:125-131`). 79 `GUEST_FUNCTION_HOOK(sub_...)`
  sites in total in UR. This is the reference's "cut at the SDK boundary" applied opportunistically: hook as high as is
  convenient.
- **Kernel objects**: host C++ objects (`Event`, `Semaphore`, thread handles) derive from `KernelObject` and are
  allocated *in the guest physical heap*, so the guest handle is simply the object's guest address
  (`kernel/xdm.h:84-125`). Dispatcher headers embedded in game structures (`KEVENT` etc.) are bound lazily: on first use,
  `QueryKernelObject` stamps `'XBOX'` into `WaitListHead.Flink` and the host object's guest address into `Blink`
  (`xdm.h:129-143`). Waits use C++20 `atomic::wait/notify` (`imports.cpp:20-94`); only timeouts 0 and INFINITE are
  supported (`:404-419`). **[code]**
- **Content/filesystem**: `KiSystemStartup` registers `game`, `update`, `D:`, DLC and save content roots on host
  directories (`UR/UnleashedRecomp/main.cpp:62-120`). Audio is XAudio reimplemented over SDL (`apu/`). **[code]**

## GPU and shaders

UR does **not emulate Xenos command buffers (PM4)**. It hooks the Xbox D3D API functions statically linked in the game -
`CreateDevice`, `CreateTexture`, `SetRenderTarget`, `DrawIndexedPrimitive`, `CreateVertexShader`, `SetPixelShader`,
`Present`... - 42 hooks at `UR/UnleashedRecomp/gpu/video.cpp:7798-7861`, plus stubs for unneeded ones (`:7867-7882`).
Each hook records a `RenderCommand` into a lock-free `moodycamel::BlockingConcurrentQueue` consumed by a render thread
(`:811-1016`), which issues work through plume, hedge-dev's D3D12/Vulkan RHI. **[code]**

**Render-state function table trick**: Xbox D3D calls `SetRenderState` through a per-state function-pointer table in
the device. `CreateDevice` allocates a fake `GuestDevice` in guest memory, invents guest addresses past the end of the
code region (`PPC_CODE_BASE + PPC_CODE_SIZE + 4*k`), inserts host functions there with `g_memory.InsertFunction`, and
writes those addresses into the device's table (`video.cpp:2120-2135`, table at `:1250-1268`). The game's own indirect
`bctrl` then lands directly in host code. **[code]**

**Resources**: vertex/index buffers are byte-swapped as 32-bit words on unlock (`video.cpp:2226-2322`); textures never go
through Xenos tiling - UR hooks the engine's `MakePictureData` and loads the asset's DDS data directly
(`video.cpp:5852-5881`), with per-asset fixes (a 2D texture used as a cubemap, hash-matched, `:5865-5873`). **[code]**

**XenosRecomp** (`XS/XenosRecomp/`): input is any file; the scanner slides over it 4 bytes at a time looking for a
shader container with flags `0x102A11xx` (`main.cpp:86-110`) and keys it by `XXH3_64bits(container)`. For each shader
it reads the constant table (reflection data), emits HLSL (`shader_recompiler.cpp:1101-...`), compiles it in parallel
with DXC to DXIL and to SPIR-V (`main.cpp:118-147`), smol-v encodes SPIR-V, zstd-compresses both blobs and writes a
sorted `g_shaderCacheEntries[] = {hash, dxilOffset, dxilSize, spirvOffset, spirvSize, specConstantsMask}`
(`main.cpp:151-206`, `UR/UnleashedRecompLib/shader/shader_cache.h`). At run time `CreateShader` hashes the guest shader
the same way and binary-searches the table (`video.cpp:5046-5085`). **[code]**

Translation choices **[docs]+[code]**: Xenos control flow becomes a `while(true) switch(pc)` loop, or straight-line code
when no backward/unconditional jumps exist (`shader_recompiler.cpp:1511-1574`); constants live in three buffers
(VS 256 float4, PS 224 float4, shared) read through macros that become root CBVs in D3D12 or `vk::RawBufferLoad` from
push-constant addresses in Vulkan, with dynamic indices clamped and out-of-range forced to 0 (`:1157-1162`); results of
`log/rcp/rsq` are clamped to `FLT_MAX` (`:921-933`); textures/samplers are bindless indices in the shared buffer;
`cube` is emulated by storing directions in a local array that DXC optimises away. Vertex fetch is converted to native
input layouts; because buffers are swapped as 32-bit words, 16-bit texcoords arrive YXWZ and a `g_SwappedTexcoords` bit
mask fixes them. Specialisation constants (alpha test, R11G11B10 normals, reverse-Z, bicubic GI) are native in SPIR-V;
for DXIL the shader is compiled as a library calling an undefined `g_SpecConstants()`, and UR compiles and links a
one-line library per value at run time (`video.cpp:3886-3996`). **[code]**

**Pipelines**: a shipped `gpu/cache/pipeline_state_cache.h` lists observed pipeline states with shader hashes cast to
pointers; at start-up they are resolved and compiled in the background (`video.cpp:439-442`, `:7218-7245`). The README
describes compiling pipelines as part of asset loading by traversing the engine's render structures, so there are no
first-use stutters. **[code]/[docs]**

Difference: the reference replays NVN command streams captured at submit time and reuses Eden's shader recompiler for a
documented ISA. hedge-dev cut higher (D3D API, not GPU registers) and wrote a shader translator for an undocumented
container, accepting game-specific assumptions for speed.

## Hooks, patches, mods

Three hook mechanisms, all resolved by the linker, none by text patching **[code]**:

1. **Function replacement**: every generated `sub_X` is a weak wrapper; defining a strong `PPC_FUNC(sub_X)` in host code
   replaces it, and `__imp__sub_X(ctx, base)` still calls the original body (`recompiler.cpp:2384-2452`). UR uses this 90
   times, e.g. pre/post-processing index buffers around `Hedgehog::Mirage::CLightAndIndexBufferData::MakeV5`
   (`video.cpp:7766-7796`).
2. **Mid-asm hooks** declared in TOML `[[midasm_hook]]` with `name`, `address`, `registers`, and control options
   `return`, `return_on_true/false`, `jump_address(_on_true/_on_false)`, `after_instruction`
   (`XR/XenonRecomp/recompiler_config.cpp:96-134`). The recompiler declares `extern void|bool Name(PPCRegister& r3,
   ...)` (`recompiler.cpp:2313-2370`) and inserts the call before or after the instruction, passing *the C++ variable
   currently holding that register* - a local if promoted, `ctx.rN` otherwise - which is why registers must be listed
   (`:436-518`). Sonic's TOML has 191 hooks; e.g. `IndexBufferLengthMidAsmHook` (r3 *= 2, `video.cpp:5883-5886`),
   `CameraFieldOfViewMidAsmHook` with `jump_address` to skip original code (`SWA.toml:99-103`). The same name can be
   reused at several addresses (`DisableHintsMidAsmHook`, `SWA.toml:110-123`).
3. **Fake guest functions** in the lookup table (render-state trick above).

**Mods** (`UR/UnleashedRecomp/mod/mod_loader.cpp`): Hedge Mod Manager / Generations format. `ModLoader::ResolvePath`
redirects any guest path to the first mod include directory that has the file, cached per thread by XXH3 of the path
(`:30-87`), and is consulted by the filesystem layer (`kernel/io/file_system.cpp:364-368`). Archive lists (`.arl`) are
merged rather than replaced by overriding `Hedgehog::Database::CDatabaseLoader::ReadArchiveList` (`sub_82E0D3E8`,
`mod_loader.cpp:317-540`). Code mods are not supported; mods replacing `default.xex` or shaders cannot work because both
are compiled into the executable (README "Mod Support"). **[code]/[docs]**

## Build, caching

XenonRecomp and XenosRecomp are CMake custom commands of UR's build (`UR/UnleashedRecompLib/CMakeLists.txt:28-79`),
re-run when the XEX, XEXP, TOML or XenosRecomp sources change. `SaveCurrentOutData` only rewrites a generated file when
its XXH3-128 differs from the file on disk (`recompiler.cpp:2622-2668`), so regenerating leaves unchanged translation
units untouched for the build system - the reference's content-keyed cache in its simplest form. The 256-functions-per-
file split, a precompiled header (`ppc_recomp_shared.h`), and ccache in CI keep compile times manageable. Output is
deterministic: functions are sorted by address (`recompiler.cpp:254`) and symbols come from an ordered set **[inferred]**.

## Testing and verification

XenonTests: `test_recompiler.cpp` recompiles Xenia's PPC instruction test binaries and parses the `REGISTER_IN`,
`MEMORY_IN` and `REGISTER_OUT` annotations of the `.s` sources (`XR/XenonRecomp/test_recompiler.cpp:151, 180, 209`)
into a generated `main.cpp` that checks each register with `PPC_CHECK_VALUE_U/F` (`:111-112`). This is differential
testing against Xenia's expectations, not against a live CPU emulator. Generation-time diagnostics act as a second net
(unknown opcode, RC bit without compare, unregistered jump table, undecodable word: `recompiler.cpp:2271-2276,
2421-2434`). Beyond that: playing the game. UR CI builds Linux and Windows from a private repo holding the game files
(`UR/.github/workflows/validate.yml:30-35, 63-64`). **[code]**

## Distribution and legal model

No game assets in the repos. Builders copy their own `default.xex`, `default.xexp`, `shader.ar` into `private/`
(`UR/docs/BUILDING.md`). End users run a prebuilt release; its installer takes Xbox 360 disc images, XContent packages or
folders, verifies every file against shipped XXH3 hash lists (`UR/UnleashedRecomp/install/installer.cpp:70-110`,
`install/hashes/*.cpp`), extracts them and writes a patched XEX; the runtime then loads that XEX image for its data
(`main.cpp:122-170, 327-351`). **[code]/[docs]** Releases therefore contain machine code derived from the game executable,
unlike the reference's build-on-the-user's-machine model **[inferred]**.

## 4. What is unique here

1. **Function table inside the guest address space** (`PPC_LOOKUP_FUNC`): `(guest address - PPC_CODE_BASE) * 2` indexes an
   array of host pointers placed right after the image; one load per indirect call, and new host functions can be given guest addresses. Why: Xbox
   code uses C++ vtables heavily; a lookup must be as cheap as a native virtual call.
2. **Register promotion justified by the platform ABI**, with the context struct's fields compiled out by `#define`s so
   misuse fails to compile. Why: it gave a 20 MB smaller binary and milliseconds per frame with no dataflow analysis.
3. **Whole-vector reversal** for big-endian VMX: one shuffle per load/store and lane-mirrored instruction semantics,
   instead of per-element swaps on every operation.
4. **Weak-symbol hooks and TOML mid-asm hooks** resolved at link time; the generator never re-reads its own output.
5. **Kernel objects as host objects living in guest memory**, with lazy binding of guest dispatcher headers by stamping
   a signature. Why: handles stay 32-bit guest values with zero lookup tables.
6. **D3D-level GPU translation plus hash-keyed precompiled shader and pipeline caches**: no shader compilation at
   run time except DXIL specialisation linking.

## 5. Comparison with the reference recompiler

| Aspect | XenonRecomp / UR | Reference | Why they differ |
|-|-|-|-|
| Guest ISA | PowerPC 64 + VMX128, big-endian | AArch64, little-endian | Console hardware |
| Output | C++ text, Clang | Own mid IR -> LLVM IR | Simplicity; Clang optimises the C++ well enough |
| IR / verifier | None | SSA-in-block IR + verifier | Text emitter is one 2,669-line switch |
| Discovery | `.pdata` + `bl` targets + linear sweep + TOML | Recursive descent, symbols, unwind | Xbox `.pdata` covers framed functions; rest is curated |
| Jump tables | Offline pattern match -> TOML | Symbolic execution | Few compiler idioms in one game |
| ABI | `void f(PPCContext&, uint8_t* base)`, C++ calls/returns | `void f(Ctx*)`, musttail | No musttail in C++; LR skipped |
| Flags | CR as 8 x 4 bytes, XER bytes | NZCV | PowerPC CR fields |
| Pointers | 32-bit offsets into 4 GiB window, no bounds check | 64-bit guest in window | 32-bit guest on 64-bit host |
| Indirect calls | Table after image, 8 B per 4 B slot | Per-site caches + global table | Flat 32-bit space makes a dense table cheap |
| Floating point | Host IEEE, FPU/VMX denormal toggle | Explicit float model, slow paths | Xenon FPU is IEEE double |
| OS boundary | Kernel/XAM imports + hooked game SDK funcs | `nn::` SDK boundary | Imports bind by name at link time |
| GPU | Hook D3D API, plume D3D12/Vulkan | NVN record + Vulkan replay | Xbox D3D is in the game; cutting there avoids PM4 |
| Shaders | XenosRecomp -> HLSL -> DXIL/SPIR-V, prebuilt | Eden recompiler, runtime + cache | No reusable Xenos recompiler with these goals |
| Hooks | Weak symbols + TOML mid-asm | IR edits at signature-found sites | No IR; addresses fixed for one XEX |
| Caching | Skip-write if XXH3-128 equal | Content keys per stage | Clang + build system do the rest |
| Testing | Xenia PPC tests | Unicorn differential | Existing Xenia corpus |
| Distribution | Prebuilt binary + installer verifying user dump | Builder on user machine | Project choice |

## 6. Pitfalls and lessons

- **Register promotion breaks non-ABI code**: README says enable optimisations only after a working build; mid-asm hooks
  must name registers because promoted ones are not in `ctx` (README "Mid-asm Hooks"). **[docs]**
- **Jump-table functions confuse boundary analysis** (they look like tail calls); fixed by hand in TOML
  (`SWA.toml:29-60`). **[code]**
- **Exception data inside `.text`** must be skipped by byte value (`invalid_instructions`). **[code]**
- **Game-specific shortcuts are baked in**: `bdnzf` assumes eq, `mfocrf` assumes cr6, D3D pack types partial
  (`recompiler.cpp:665-669, 1257-1260, 2039`). **[code]**
- **LL/SC by value compare** is ABA-blind; works for the game's lock patterns. **[inferred]**
- **Waits with finite timeouts assert** (`imports.cpp:404-419`). **[code]**
- **MMIO is unimplemented**; stores followed by `eieio` route through `PPC_MM_STORE_*` macros that default to plain
  stores (`ppc_context.h:86-102`, `recompiler.cpp:367-370`). XMA audio is therefore handled above the hardware. **[code]**
- **Fixed-address hooks**: every `sub_X` hook and mid-asm address is valid for one XEX + title update; that is why the
  installer insists on unmodified files and the build applies the same XEXP. **[inferred]**
- **Strict FP compile flags** in the generated library prevent Clang from changing results (fusing or reassociating).
  **[code]**

## 7. Sources

- https://github.com/hedge-dev/XenonRecomp (README.md; XenonRecomp/recompiler.cpp, recompiler_config.cpp,
  test_recompiler.cpp; XenonAnalyse/main.cpp, function.cpp; XenonUtils/ppc_context.h, xex.cpp, xbox.h, byteswap.h)
- https://github.com/hedge-dev/XenosRecomp (README.md; XenosRecomp/main.cpp, shader_recompiler.cpp, shader.h)
- https://github.com/hedge-dev/UnleashedRecomp (README.md, docs/BUILDING.md, COPYING, .gitmodules,
  .github/workflows/validate.yml; UnleashedRecompLib/CMakeLists.txt, config/SWA.toml, config/SWA_switch_tables.toml,
  shader/shader_cache.h; UnleashedRecomp/main.cpp, kernel/memory.h, memory.cpp, function.h, imports.cpp, xdm.h,
  heap.cpp, io/file_system.cpp, cpu/ppc_context.h, guest_thread.cpp, gpu/video.cpp, gpu/cache/pipeline_state_cache.h,
  mod/mod_loader.cpp, mod_loader.h, install/installer.cpp)
- https://github.com/renderbag/plume (named in .gitmodules; not read)
- https://therealmjp.github.io/posts/dxil-linking/ (cited by XenosRecomp README; not read)
