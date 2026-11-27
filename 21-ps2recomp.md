# PS2Recomp: a PlayStation 2 static recompiler (MIPS R5900 to C++)

Repo: https://github.com/ran-j/PS2Recomp (shallow clone at commit `ccc1655f`, 2026-11-24). All paths below are
relative to that repo. Tags: **[code]** read in source, **[docs]** README/wiki/press, **[inferred]** my reading.

## 1. Identity

- **What**: an N64Recomp-inspired static recompiler that turns a PS2 game's EE executable (ELF) into C++ source, plus a
  large C++20 runtime (`ps2xRuntime`) that stands in for the console's hardware and kernel **[docs]** (README.md).
- **Target**: Sony PlayStation 2. Main CPU is the Emotion Engine (MIPS R5900, little-endian, 128-bit GPRs, MMI SIMD,
  COP1 FPU, COP2 = VU0 in macro mode); two vector units VU0/VU1 with their own micro-memory; the IOP (MIPS R3000A)
  running IRX modules for I/O, sound, CD; DMAC, VIF, GIF and the Graphics Synthesizer (GS), a fixed-function
  rasterizer with 4 MB local memory. No BIOS image is used.
- **Host**: x86-64 with SSE4 (the context uses `__m128i`); Windows/MSVC mainly, Linux; there are Android and PS Vita
  trees (`android/`, `vita/`, `ps2xRuntime/vita/`) **[code]**. Window/input/presentation via raylib
  (`ps2xRuntime/CMakeLists.txt:79-84`) **[code]**.
- **Modules** **[code]**: `ps2xAnalyzer` (ELF scan to TOML config), `ps2xRecomp` (decoder + C++ emitter, ~11 k lines),
  `ps2xRuntime` (memory, kernel HLE, GS software renderer, VU interpreter, ~70 k lines incl. tests), `ps2xIOP` (R3000A
  interpreter + virtual IOP kernel), `ps2xTest` (unit tests), `ps2xStudio` (GUI). Ghidra exporter at
  `ps2xRecomp/tools/ghidra/ExportPS2Functions.java`.
- **Licence**: GPL-3.0 (`LICENSE`). Uses ELFIO, toml11, fmt; "reference for runtime: PCSX2" **[docs]**.
- **Games**: none officially shipped by the author. Press in January 2026 said no game was playable yet
  (GIGAZINE). Downstream projects built on it or its forks: Ultraman Fighting Evolution 3 (idiazraz/ufe3-recomp),
  DBZ Budokai Tenkaichi 3 (z3xox/BT3-Recomp), Gitaroo Man (erinxocon/gitaroo-man-native, on a fork) **[docs]**.
- **Maturity**: experimental, self-declared. README "Limitations": "Performance is very bad for VU and GS" and
  "Hardware emulation is partial and many paths are stubbed" **[docs]**. The code is far larger and better tested than
  that suggests (a cooperative EE thread scheduler, a cycle-aware VU interpreter, a threaded GS rasterizer, hardware
  float vectors) **[code]**, but every game still needs per-game TOML tuning, stubs and overrides.
- **Other PS2 efforts**: *ico-recomp* (nathanialf) is independent: Rust translator, statically recompiles the five VU1
  microprograms too, uses paraLLEl-GS, HLE for the IOP; PAL disc boots and plays (pre-alpha) **[docs]**. An Ace
  Combat 5 recompilation (sal063) is mentioned by Gitaroo Man's README; not examined.

## 2. Pipeline at a glance

1. User opens the retail ELF (`SLUS_xxx.xx`) in Ghidra and runs `ExportPS2Functions.java`, which writes a function CSV
   and a TOML; or runs `ps2_analyzer game.elf config.toml` (DWARF, JAL scan, SCE SDK signature DB) **[docs]**.
2. `ps2_recomp config.toml`: parse ELF with ELFIO, take function boundaries (Ghidra first, heuristics after), decode
   each function's R5900 words, find internal branch targets, jump tables, resume entries.
3. Emit one C++ function per guest function (single file or one file per function) plus `register_functions.cpp`
   holding a dense address-indexed function table.
4. User compiles the output with `ps2xRuntime` + `ps2xIOP` into a native executable.
5. At run time the runtime loads the *same* ELF's PT_LOAD segments into a 32 MB RDRAM array, boots its HLE EE kernel,
   loads the disc's IRX modules into the interpreted IOP, and runs the EE scheduler on a game thread while the main
   thread presents GS frames through raylib.

## Loading

- **Recompile time**: ELFIO parses sections; executable sections are code except Sony's VU microcode sections
  `.vutext*` and `.DVP.overlay*`, which the linker marks executable but contain VU ISA
  (`ps2xRecomp/src/lib/elf_parser.cpp:1968-1981`) **[code]**. Relocations are read and used later for call naming.
- **Run time**: `PS2Runtime::loadELF` (`ps2xRuntime/src/lib/ps2_runtime.cpp:844`) checks 32-bit LE `EM_MIPS`
  `ET_EXEC`, sets `pc = e_entry`, then copies each PT_LOAD into RDRAM or the 16 KB scratchpad after address
  translation, with bounds checks **[code]**. So the original binary is still needed at run time as the data image;
  only code is replaced. No relocation is applied (PS2 games are fixed-address `ET_EXEC`) **[code]**.
- **Secondary images**: `SifLoadElfPart`/`sceSifLoadElf` are HLE'd (`ps2xRuntime/src/lib/Kernel/Syscalls/System.cpp:253-273`)
  and IRX modules are loaded into the IOP; whether code in a second EE ELF gets recompiled was **not found**: a
  target outside the dense function table is reported missing (`ps2_runtime.cpp:1221-1252`) **[code]**.
- **Versus reference**: no container unpacking, compression, NSO modules or import binding; the PS2 executable is a
  plain ELF. The hard part moves to code discovery on stripped binaries.

## Code discovery

- **Primary source is external**: the README's preferred workflow is Ghidra's function list; "the recompiler will
  prioritize Ghidra's boundaries over its own heuristics" (`ps2xAnalyzer/Readme.md`) **[docs]**. This is the
  biggest difference from the reference recompiler, which discovers everything itself.
- **Fallback scan** `ScanFunctionStartsFallback` (`ps2xRecomp/src/lib/elf_parser.cpp:1882-1931`): entry point, every
  `JAL` target in code sections, then materialized code addresses (`lui/addiu` pairs), data function-pointer tables
  (excluding words already identified as switch-table entries, `CollectSwitchJumpTables` at `:1418`), and runs of
  adjacent leaf thunks **[code]**.
- **SDK name recovery**: an embedded SCE symbol database (`ps2xAnalyzer/include/ps2recomp/sce_symbol_database_data.h`,
  1.5 k lines) matches library functions in stripped games so they can be stubbed by name **[code]/[docs]**.
- **Jump tables**: `ControlFlowAnalyzer::analyze` pattern-matches `lui/addiu` base + `sll` + `addu` + `lw` + `jr`,
  finds the bound from a preceding `sltiu/slti` (near window 30 instructions, extended back up to 256 while the
  index register is not rewritten, because GCC hoists the check), caps at 1000 cases, reads targets from the section
  data (`ps2xRecomp/src/lib/control_flow_analyzer.cpp:14-15, 360-453`); TOML can supply tables explicitly (`:328`)
  **[code]**. Resolved targets become a C `switch` in the `jr` emission (`control_flow_emitter.cpp:354-380`).
- **Synthetic entries and resume points**: `discoverAdditionalEntryPoints` (`ps2_recompiler.cpp:1975`) synthesizes
  standalone functions for configured entries Ghidra missed, and records per-function *resume targets*: addresses
  inside a function where execution can re-enter (return addresses after calls, mid-function entries) **[code]**.
- **Indirect calls**: unresolved `jr`/`jalr` and missing `j/jal` go through `runtime->dispatchGuestBranch`, which
  looks the target up in the dense table (see Codegen) **[code]**.

## Decoding and semantics

- **Decoder**: hand-written `r5900_decoder.cpp` (1,066 lines) with translators split by opcode space: special,
  regimm, COP0, FPU, MMI, VU (`ps2xRecomp/include/ps2recomp/Translators/`) **[code]**.
- **128-bit registers**: the context keeps `__m128i r[32]` (`ps2xRuntime/include/ps2_runtime.h:61-64`). 32/64-bit ops
  replace only the low 64 bits and keep the upper 64: `Ps2SetGprLow64` uses `_mm_move_sd`
  (`ps2xRuntime/include/ps2_runtime_macros.h:1040-1046`); 32-bit results are sign-extended to 64 (`SET_GPR_S32`,
  `:1070`). `$zero` is handled by every accessor checking `reg_idx == 0` (`:1034-1038`) **[code]**. This matches the
  R5900: non-MMI instructions leave bits 64-127 unchanged.
- **MMI**: parallel ops map to SSE intrinsics as macros, e.g. `PS2_PADDW` = `_mm_add_epi32`, `PS2_PEXTLW` =
  `_mm_unpacklo_epi32` (`ps2_runtime_macros.h:122-141`) **[code]**. The R5900's two multiply pipelines are kept as
  `hi, lo` and `hi1, lo1` (`ps2_runtime.h:69-70`) for `MULT1/DIV1` **[code]**.
- **Delay slots** (the reference never had them): the emitter consumes branch + slot as a pair
  (`ps2xRecomp/src/lib/function_emitter.cpp:128-170`). `ControlFlowEmitter` computes the condition into
  `branch_taken_0x...` *before* the slot runs (so a slot that overwrites a compared register is correct), emits the slot
  with `ctx->in_delay_slot = true`, then branches; for *likely* branches the slot is emitted only inside the taken
  arm (`control_flow_emitter.cpp:127-150, 462-533`) **[code]**. A slot that is itself a branch target gets a resume stub
  that runs the slot and continues at fallthrough (`:152-172`). A `SYSCALL` in a delay slot is a hard error
  (`ps2_runtime.cpp:1551-1555`) **[code]**.
- **Branch compares use 64 bits**: `BEQ/BNE` compare `GPR_U64`, sign branches use `GPR_S64`, with the comment that an
  `ld` of an IPU register yields `0x00000000_8xxxxxxx`, positive (`control_flow_emitter.cpp:401-420`) **[code]**.
- **Exceptions**: `ADDI`/`DADDI` overflow calls `runtime->SignalException(EXCEPTION_INTEGER_OVERFLOW)`
  (`instruction_translator.cpp:154-162, 217-225`) **[code]**. `LDL/LDR` etc. are expanded inline (`:244-262`).
- **Unknown opcodes**: become `throw std::runtime_error("Unhandled opcode ...")` in the output and are counted by the
  reporter (`code_generator.cpp:282-290`) **[code]**: the reference's "trap, don't fail", implemented as a C++ throw.

## IR and passes

No IR. Each instruction is translated straight to a C++ text fragment (README: "very literal, with each MIPS
instruction mapping to a C++ operation") **[docs]**. The only analyses are per-function: internal branch targets,
jump tables, resume entries, a small **constant-register tracker** (`updateConstantRegisters`, cleared at every label
and branch) that resolves `lui/addiu`-built addresses so a load/store can be emitted as `FAST_READ32(0x...)` (known
RAM) or `runtime->Load32(...)` (known MMIO) at recompile time (`instruction_translator.cpp:76-97`,
`gif_dma_kick_analyzer.cpp:163`) **[code]**, and the **GIF DMA kick fusion** (below). Optimization is left to the C++
compiler. This is the approach the reference recompiler rejected ("lifting straight to C text ... proved fragile").

## Code generation and ABI

- **Signature**: `void f(uint8_t* rdram, R5900Context* ctx, PS2Runtime* runtime)` (`function_emitter.cpp:86`;
  `RecompiledFunction` typedef `ps2_runtime.h:311`) **[code]**. Three pointers, versus the reference's single `Ctx*`.
- **Body**: optional `switch (ctx->pc)` over resume targets jumping to `label_<addr>` (`function_emitter.cpp:90-101`),
  then one block per instruction, each preceded by `ctx->pc = 0x...` (`:203`), so `pc` is always exact for HLE and
  exceptions (a cost the reference avoids by register sync by dataflow).
- **Intra-function branches**: `goto label_x`. Backward edges insert `if (runtime->eeCheckpointDue()) return;`
  (`control_flow_emitter.cpp:175-185`) **[code]**: the PS2 equivalent of the reference's polls.
- **Calls**: `JAL` sets `$ra`, runs the slot, then: a relocation-named SDK call goes straight to the HLE handler
  (`ps2_syscalls::X` / `ps2_stubs::X`, `:280-321`); a tail `J` to a known function is a direct C call + return
  (`:210-225`); otherwise `runtime->dispatchGuestBranch(...)`. Its implementation (`ps2_runtime.cpp:1434-1501`) charges
  8 scheduler cycles, looks up the callee, **calls it on the host stack**, and returns `true` only if the callee
  returned to the expected fallthrough PC; otherwise the caller `return`s too and the outer dispatcher continues at
  `ctx->pc`, re-entering the right function through its resume `switch` **[code]**. This hybrid (native nesting in the
  common case, unwind-and-redispatch otherwise) is how it survives setjmp-like control flow, thread switches and
  mismatched returns without musttail.
- **Returns**: `jr $ra` sets `ctx->pc` and returns (`:250-278`).
- **Lookup table**: `g_ps2RecompiledFunctionTable[(addr - base) >> 2]`, a dense array emitted by
  `function_table_emitter.cpp:138-166` and read by `generatedFunctionTableSlot` (`ps2_runtime.cpp:1157-1175`)
  **[code]**: O(1), one pointer per guest word. Missing targets follow a configurable `MissingFunctionPolicy`
  (Stop / ContinueToTarget / BreakOnce / SkipCallDebug) (`ps2_runtime.h:324-336`).

## Runtime and guest model

- **Context**: `struct alignas(16) R5900Context` (`ps2_runtime.h:61-145`): 32 x `__m128i` GPRs, pc, hi/lo/hi1/lo1,
  sa, VU0 state (`__m128 vu0_vf[32]`, `vi[16]`, Q/P/I, status, TPC), COP0 registers, `in_delay_slot`, `float f[32]`,
  `f_acc` (the R5900 FPU accumulator), `fcr31` **[code]**.
- **Memory**: one 32 MB `rdram` array. Fast path `rdram[addr & PS2_RAM_MASK]` with byte-wise wrap at the top
  (`ps2_runtime_macros.h:384-541`). `READn/WRITEn` macros first call `Ps2IsSpecialAddress` (KSEG2/3, BIOS range,
  scratchpad, I/O at 0x10000000, GS privileged regs at 0x12000000, VU memories at 0x11000000-0x1100FFFF) and send those
  to `runtime->LoadN/StoreN` (`ps2_runtime_macros.h:555-640`, `include/runtime/ps2_address.h:44-59`,
  `include/runtime/ps2_memory.h:27-55`) **[code]**. KSEG0/1 and the 0x20000000 uncached mirror fold to physical by
  `& 0x1FFFFFFF` (`ps2_address.h:34-42`). 32-bit guest pointers are just `uint32_t` offsets; no host-pointer window,
  no page marks.
- **Threads**: the EE kernel's threads run **cooperatively on one host thread**: `EeScheduler::run`
  (`src/lib/Kernel/EeScheduler.cpp:157-337`) picks a ready guest thread, looks up `context.pc`, calls the function, and
  catches `EeDispatcherTransfer`, a C++ exception documented as "the EE equivalent of a longjmp to the dispatcher"
  (`include/runtime/ee_scheduler.h:19-23`), thrown on blocking waits and thread exit (`EeScheduler.cpp:557, 846`)
  **[code]**. Time is a virtual EE clock (294.912 MHz) advanced by checkpoints (32 cycles per backward edge, 8 per
  dispatch, 65,536-cycle slices) (`ee_scheduler.h:262-273`) **[code]**. Versus the reference's virtual cores on host
  threads: the PS2 kernel is uniprocessor and priority-scheduled, so a deterministic single executor is both simpler
  and more faithful.
- **IOP**: `ps2xIOP` is an R3000A **interpreter**, with the load delay slot modelled (`scheduleLoad`, LWL/LWR merging
  into a pending load) (`ps2xIOP/src/emulator/core/iop_cpu.cpp:55-120`) **[code]**. It runs the game's original IRX
  modules; their imports are intercepted at the stub (`jr $ra` + `addiu $0,$0,ordinal`, magic 0x41E00000) and served
  by native libraries (sysclib, intrman, timrman, dmacman, cdvd, ioman, loadcore, ...)
  (`ps2xIOP/src/emulator/imports/iop_imports.cpp:13-14, 60-80`) **[code]**. IOP RAM is separate from EE RAM
  (`ps2xIOP/README.md`) **[docs]**. The IOP is advanced in batches of 2048 EE cycles from `checkpointDue`
  (`ee_scheduler.h:270-273`, `EeScheduler.cpp:364-370`) **[code]**. EE-side `SifCallRpc` is HLE'd and forwards an
  `RpcRequest` to the IOP subsystem (`src/lib/Kernel/Syscalls/RPC.cpp:342, 531-556`) **[code]**; generic HLE services
  (MCSERV, LIBSD, DBCMAN) answer only when no loaded IRX provides the SID **[docs]**.

## Floating point

The EE FPU and VU are **not IEEE**: no Inf/NaN/denormals; exponent 255 is an ordinary exponent (0x7F800000 = 2^128,
max 0x7FFFFFFF); exponent 0 is zero; overflow saturates; x/0 gives +-max. The runtime encodes this as a
**fast path / slow path** pair (`ps2_runtime_macros.h:142-348`) **[code]**:
- Fast: host op, then one integer check on the result (`ps2_fnormal`: `bits*2 + 0x01000000 >= 0x02000000`, i.e.
  exponent not 0 or 255; `:256-260`). For division and sqrt the operands are checked too (`ps2_fall_normal`, `:243-253`).
- Slow (`noinline`): convert to double treating exponent 255 as a real value (`ps2_to_double`, `:169-178`), compute,
  convert back with saturation and flush (`ps2_from_double`, `:180-197`).
- Vectors: `ps2_vfinish` tests four lanes at once with SSE, falls to lane-by-lane slow path only if a lane hits
  exponent 255, and flushes exponent-0 lanes to signed zero (`:328-348`).
- One documented gap: ADD/SUB/MUL do not treat an operand with exponent 0 and non-zero mantissa as zero (`:149-150`).
- Verified against real-hardware results from ps2autotests (`tests/cpu/ee_fpu`): 177 vectors in
  `ps2xTest/src/ps2_float_hw_vectors.inc` **[code]**.
- `MADD.S` is emitted as `FPU_ADD_S(f_acc, FPU_MUL_S(...))` (two roundings) (`fpu_translator.cpp:88-95`) **[code]**;
  `CVT.W.S` uses `nearbyintf` (`ps2_runtime_macros.h:924`), whereas hardware truncates and saturates **[inferred]**.
Same pattern as the reference's fast-path/slow-path float model, but for a non-IEEE format instead of NaN/FZ rules.

## OS / HLE

- **No BIOS**: the EE kernel is reimplemented. `SYSCALL` emits `runtime->handleSyscall(...)` with the immediate;
  dispatch tries the encoded ID, then `$v1` (`ps2_runtime.cpp:1549-1567`), a big `switch` in
  `src/lib/Kernel/Syscalls/Dispatcher.cpp:7-80` (threads, semaphores, alarms, INTC/DMAC handlers, GsSetCrt...) **[code]**.
- **Library-level HLE**: `ps2_call_list.h` lists 121 syscall handlers and 556 stub handlers (libc, math, sceCd, pad,
  memory card, MPEG/IPU, SIF, font, audio) **[code]**. They are reached by relocation symbol at call sites, by name from
  the TOML `stubs`, or by `handler@0xADDR` bindings for stripped games, plus `ret0/ret1/reta0` triage stubs **[docs]**.
- **Boundary**: unlike the reference's clean SDK cut, the boundary is chosen per game (any function can be stubbed or
  skipped); `skip` emits `ps2_stubs::TODO_NAMED(...)` wrappers **[docs]**.
- **Interrupts**: DMAC completion causes are queued and handlers run from the runtime
  (`drainCompletedDmacHandlers`, `ps2_runtime.cpp:1575-1581`) **[code]**.

## GPU and shaders

- **No shader translation**: the GS is fixed-function. The runtime has a GS front end (GIF packet parsing, privileged
  registers), swizzled local-memory formats (`include/runtime/gs/ps2_gs_psmct32.h` etc.), texture/CLUT caches, and a
  **multithreaded software rasterizer** `GSCpuBackend` (`src/lib/gs/gs_cpu_backend.cpp`, 4,354 lines) that can run
  asynchronously, capturing display registers at each vblank (`include/runtime/gs/gs_cpu_backend.h:25-38`) **[code]**.
  The main thread uploads the frame to a raylib texture each loop (`ps2_runtime.cpp:2508-2563`) **[code]**.
- **DMA/GIF**: DMAC channel registers are MMIO handled by `PS2Memory`; a VIF1 interpreter (`ps2_vif1_interpreter.cpp`)
  feeds VU1 **[code]**. **GIF DMA kick fusion** (recompile time): when a function writes D_PCR, D_STAT, GIF TADR and
  GIF CHCR in sequence with constant-resolvable addresses (32-instruction window), the four stores are captured and
  replaced by one `runtime->kickGifDmaChainFromMMIO(...)` (`ps2xRecomp/src/lib/gif_dma_kick_analyzer.cpp:296-307,
  258-266`), which tries native fast paths for image uploads and packed chains before the generic DMA
  (`ps2_runtime.cpp:2255-2285`) **[code]**.
- **VU microprograms are interpreted, not recompiled**: `VU1Interpreter` (used for both VU0 and VU1) executes
  upper/lower instruction pairs with a decoded-pair cache invalidated by a micro-memory generation counter, and models
  FMAC latency (4), flag pipelines, pending VF/VI/ACC writes and an XGKICK pipeline
  (`include/runtime/ps2_vu1.h:38-215`, `src/lib/vu/ps2_vu1_core.cpp:1534-1567`) **[code]**. `VCALLMS` in EE code calls
  `executeVU0Microprogram`, which copies the macro-mode VU0 state out of `R5900Context`, runs up to 4096 cycles
  synchronously, and copies it back (`vu_translation_helpers.cpp:150-177`, `ps2_runtime.cpp:1515-1542`) **[code]**.
  VU0 *macro* instructions (COP2 in EE code) are recompiled inline, e.g. `VADD` = `PS2_VADD` + dest-mask blend
  (`vu_translation_helpers.cpp:44-51`) **[code]**. README: "Performance is very bad for VU and GS" **[docs]**.

## Hooks, patches, mods

- TOML `patches.instructions` replace raw words by address before translation; `patch_syscalls`, `patch_cop0`,
  `patch_cache` flags **[docs]**.
- **Game overrides**: runtime C++ modules registered with `PS2_REGISTER_GAME_OVERRIDE(name, elfName, entry, crc32,
  applyFn)`, applied in `loadELF` when ELF name/entry/CRC match; they rebind addresses to handlers
  (`ps2xRuntime/include/game_overrides.h:12-55`) **[code]**. `replaceFunction(addr, fn)` swaps a table slot
  (`ps2_runtime.h:337`). No IR-level hook insertion; there is no IR.

## Build, caching

CMake 3.20+, C++20 (`ps2xRecomp/CMakeLists.txt:5`). Output generation is multithreaded (`output_worker_threads`) with a
`low_memory_mode` **[docs]**. No content-keyed cache or incremental rebuild was found; per-function output files let
the user's build system rebuild only changed files **[inferred]**.

## Testing and verification

`ps2xTest` (21 files, roughly 30 k lines) covers decoder, code generator, recompiler, memory, GS (6.4 k lines), VU/VU1,
kernel, interrupts, SIF RPC/DMA, pad, audio; `ps2xIOP/tests` cover IRX execution, imports, version resolution, SPU2
**[code]**. CI builds and runs `ps2x_tests` (`.github/workflows/build.yml:36-39`) **[code]**. Hardware ground truth comes
from ps2autotests float vectors. No instruction-by-instruction differential test against an emulator (Unicorn has no
R5900) was found.

## Distribution and legal model

GPL-3.0 tool; the user supplies the ELF (needed both at recompile and run time) and IRX modules from their disc.
README guidance for `.recomp.json` says never to put game files or links in it **[docs]**. Downstream ports ship
source only and build from the user's disc **[docs]**.

## 4. What is unique here (worth stealing)

1. **Unwind-and-redispatch calls with resume switches**: calls nest natively; if the callee does not come back to the
   expected PC, every frame returns and the scheduler re-enters at `ctx->pc` through the target function's
   `switch (ctx->pc)`. Why: correct for thread switches, longjmp and odd returns without musttail or a trampoline
   on every call.
2. **Exception-as-longjmp cooperative scheduler** with a virtual EE clock: deterministic, single-executor, preemption
   only at checkpoints. Why: the PS2 kernel is uniprocessor; this also gives a natural place to step the IOP.
3. **Non-IEEE float in one integer test**: `bits*2 + 0x01000000 >= 0x02000000` catches exponent 0 and 255 on the
   result, slow path in double. Why: near-native speed with hardware-exact saturation, checked against real-PS2 output.
4. **Recompile-time MMIO sequence fusion** (GIF DMA kick) using a constant-register tracker. Why: replace a hardware
   protocol with one native call at the point where the guest triggers it.
5. **Keep the original second CPU's code, interpret it**: run IRX modules on an R3000A interpreter with HLE imports
   caught at the import stub pattern, instead of rewriting every sound/CD driver. Why: IOP code is small, per-game and
   timing-tolerant; HLE of every driver does not scale.
6. **Dense function table**, one slot per guest word: O(1) indirect dispatch for a 32 MB address space.

## 5. Comparison with the reference recompiler

| Aspect | PS2Recomp | Reference | Why they differ |
|---|---|---|---|
| Input | plain MIPS ELF, fixed address; ELF also needed at run time | NUP/NSO modules, compressed, relocated | PS2 executables are static ET_EXEC |
| Discovery | Ghidra CSV first, JAL/pointer heuristics, SDK signature DB | own recursive descent from symbols/unwind/relocs | stripped MIPS binaries without unwind tables; leverage existing RE tools |
| IR | none, instruction to C++ text | own mid IR, then LLVM IR | simplicity; reference found text patching fragile |
| ABI | `f(rdram, ctx, runtime)`, pc stored every instruction | `f(Ctx*)`, musttail, register sync | literal translation, HLE needs exact pc |
| Calls | native nesting + unwind to scheduler + resume switch | musttail + indirect caches + lookup table | no musttail in portable C++ |
| Registers | `__m128i r[32]`, upper 64 preserved | 64-bit X regs + 128-bit V regs | R5900 128-bit GPRs, MMI |
| Delay slots | branch+slot emitted together, condition latched first, likely variants | none in AArch64 | MIPS ISA |
| FP | non-IEEE PS2 float, fast/slow path, HW vectors | IEEE with FZ/DN/NaN rules, fast/slow path | different float format, same technique |
| Threads | cooperative single executor, exceptions as longjmp | virtual cores on host threads | uniprocessor guest kernel |
| Second CPU | IOP R3000A interpreted, IRX run as-is | none | PS2 has an I/O processor |
| OS | EE kernel syscalls + 556 library stubs, boundary per game | HLE at nn:: SDK boundary | no clean OS service layer, libraries statically linked |
| GPU | software GS rasterizer, VU microcode interpreted | NVN reimplementation, Vulkan replay, shader recompiler | fixed-function GS, VU microcode instead of shaders |
| Testing | unit tests + ps2autotests vectors | differential vs Unicorn | no R5900 in Unicorn |
| Cache | none found | content-keyed stores | maturity |

## 6. Pitfalls and lessons

- **Literal per-instruction `ctx->pc =` and register-in-memory** costs speed; the compiler cannot keep GPRs in host
  registers across `__m128i` context accesses **[inferred]**.
- **PMADDW looks wrong**: `translatePMADDW` uses unsigned `_mm_mul_epu32`, sums lane 0 product, lane 2 product twice
  (once from `p01 >> 64`, once from `p23`), and folds everything into one 64-bit HI/LO, while the hardware does signed
  multiplies of words 0 and 2 into two separate HI/LO halves (`ps2xRecomp/src/lib/mmi_translation_helpers.cpp:304-315`)
  **[code]/[inferred]**; no test for PMADDW was found in `ps2xTest/src`. Lesson: MMI needs per-instruction tests.
- **LQ/SQ alignment**: hardware ignores the low 4 address bits; the fast path does not mask them
  (`ps2_runtime_macros.h:454-470`) and the slow path throws on unaligned 128-bit access (`src/lib/ps2_memory.cpp:852-857`)
  **[code]**. Masking was not found anywhere in the recompiler **[inferred: latent bug unless compilers always align]**.
- **Constant address hints were turned off** for causing issues in some games (`instruction_translator.cpp:70-74`,
  "TODO disable for now") **[code]**: the hint is returned unchanged, suggesting the earlier filter was removed.
- **Syscall in a delay slot** is unsupported by design (`ps2_runtime.cpp:1551-1555`).
- **VU sections marked executable** must be excluded from EE discovery (`elf_parser.cpp:1972-1981`).
- **GCC hoists switch bound checks** far above the table load; bound search must walk back while the index register
  is unchanged (`control_flow_analyzer.cpp:384-406`).
- **Unimplemented control registers** compile to zero reads or comments (`cop0_translator.cpp:75, 125`,
  `fpu_translator.cpp:37`, `vu_translator.cpp:63, 102`) rather than traps, so silent divergence is possible.
- README iteration loop: run with minimal config, fix "function not found" and syscall TODOs first, use `ret0`-style
  stubs only to classify importance, move per-game hacks into overrides keyed by ELF metadata, re-test from cold boot
  **[docs]**.

## 7. Sources

- https://github.com/ran-j/PS2Recomp (commit ccc1655f): README.md, ps2xIOP/README.md, ps2xAnalyzer/Readme.md,
  ps2xRecomp/src/lib/{function_emitter,control_flow_emitter,control_flow_analyzer,instruction_translator,code_generator,
  fpu_translator,mmi_translation_helpers,vu_translation_helpers,gif_dma_kick_analyzer,function_table_emitter,
  elf_parser,ps2_recompiler}.cpp, ps2xRuntime/include/{ps2_runtime.h,ps2_runtime_macros.h,ps2_call_list.h,
  game_overrides.h}, ps2xRuntime/include/runtime/{ps2_memory.h,ps2_address.h,ee_scheduler.h,ps2_vu1.h,
  gs/gs_cpu_backend.h}, ps2xRuntime/src/lib/{ps2_runtime.cpp,ps2_memory.cpp,Kernel/EeScheduler.cpp,
  Kernel/Syscalls/{Dispatcher,RPC,System}.cpp,vu/ps2_vu1_core.cpp}, ps2xIOP/src/emulator/{core/iop_cpu.cpp,
  imports/iop_imports.cpp}, ps2xTest/src/ps2_float_hw_vectors.inc, .github/workflows/build.yml
- https://github.com/ran-j/PS2Recomp/wiki (index only; pages did not load)
- https://www.gigazine.net/gsc_news/en/20260130-ps2recomp
- https://raw.githubusercontent.com/nathanialf/ico-recomp/HEAD/README.md
- https://raw.githubusercontent.com/idiazraz/ufe3-recomp/HEAD/README.md,
  https://raw.githubusercontent.com/z3xox/BT3-Recomp/HEAD/README.md,
  https://raw.githubusercontent.com/erinxocon/gitaroo-man-native/HEAD/README.md (via search results)
- https://github.com/unknownbrackets/ps2autotests (cited in the test vectors file)
