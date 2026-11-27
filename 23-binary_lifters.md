# General-purpose binary lifters and static binary translators (remill, rev.ng, and the rest)

The academic and industry contrast to console recompilers. A console recompiler knows one binary, one OS, one GPU.
A general lifter has to accept *any* binary for *any* supported CPU and still produce correct LLVM IR. The design
choices below follow from that difference.

Repos read (shallow clones, read only, never built):
- remill: https://github.com/lifting-bits/remill @ `66c488c` (2026-11-10). Paths below are relative to that repo.
- rev.ng: https://github.com/revng/revng @ `9b6db40` (2026-11-26). Paths below are relative to that repo.

Tags: **[code]** read in source, **[docs]** README, docs or paper, **[inferred]** my reasoning.

## 1. Identity

| | remill | rev.ng |
|---|---|---|
| What | A library that lifts *single instructions* (and traces) to LLVM bitcode. It is not a whole-program tool. | A whole-binary analysis framework and decompiler. It lifts an entire ELF/PE to one LLVM module that can also be recompiled. |
| Guest CPUs | x86/amd64 (with AVX/AVX512), AArch64, SPARC32/64, plus AArch32, Thumb2 and PPC through SLEIGH (`README.md`, `lib/Arch/Arch.cpp:112-118`) **[code]** | Whatever QEMU's TCG frontends support. The CC'17 paper says 17 architectures; the evaluation used MIPS, ARM and x86-64 **[docs]** |
| Guest OS | None. OS effects are left as intrinsics. | Linux user mode: QEMU's linux-user syscall layer is linked in (`share/revng/support.c:512`) **[code]** |
| GPU | Not applicable | Not applicable |
| Host | Linux and macOS, experimental Windows | Linux (x86-64 ELF output) |
| Language, licence | C++, Apache-2.0 | C++ and Python. Files are MIT, but the whole is GPLv2 because of QEMU (`README.md`) |
| Users | McSema (archived 2022-08-23), anvill, and Rellic-based decompilation **[docs]** | rev.ng decompiler, fuzzing via recompile-and-instrument (`docs/Overview.rst`) **[docs]** |
| Maturity | Long-lived Trail of Bits library, tested natively per instruction | Active, commercial-backed (rev.ng Labs). The old `docs/*.rst` are marked "significantly outdated" |

Related tools covered briefly: McSema/anvill, Ghidra P-code/SLEIGH, QEMU TCG, and the static binary translation
literature (§3.13).

## 2. Pipeline at a glance

**remill** is library only. The client (McSema, anvill, your tool) does steps 1 and 5.
1. The client supplies bytes through `TraceManager::TryReadExecutableByte` (`include/remill/BC/TraceLifter.h:81`).
2. The arch decoder (XED for x86, a hand-written decoder for AArch64, SLEIGH for the rest) produces a `remill::Instruction`
   with an ISEL name and typed operands.
3. `InstructionLifter::LiftIntoBlock` emits a call to the `ISEL_<name>` semantics function, which is compiled from C++ to bitcode.
4. `TraceLifter::Lift` runs recursive descent over direct edges. Every unknown edge becomes a tail call to a control-flow
   intrinsic (`__remill_jump`, `__remill_function_call`, `__remill_missing_block`).
5. The client implements the intrinsics (memory, calls, hypercalls), optimises the result, and compiles or analyses it.

**rev.ng** (`lib/Lift/CodeGenerator.cpp:193-696`)
1. Load the binary into the model, link the QEMU helper bitcode and `early-linked.c`.
2. Seed jump targets from the entry point, function symbols, and pointer-sized words in non-PIC data or relocations.
3. For each target, `libtcg` (QEMU's frontend as a `.so`) returns TCG ops. `InstructionTranslator` turns them into LLVM IR
   inside one giant `root` function.
4. If no unexplored targets remain, *harvest* indirect-jump targets with progressively heavier LLVM analyses. Repeat.
5. The `dispatcher` (a `switch` on PC) catches anything left. Run function-call identification, isolation, and ABI enforcement.
6. Recompile: `llc`, then link with the segments forced to their original addresses and `support.c` providing `main`.

## 3. Stages

### 3.1 Loading

- **remill**: none. The client owns the image. `TryReadExecutableByte` is the only interface **[code]**.
- **rev.ng**: the original segments become LLVM globals. At link time each one is pinned to its original virtual address
  with `--section-start=.<name>=0x<addr>` (`lib/Recompile/LinkForTranslation.cpp:231-234`) **[code]**. The guest address
  space is therefore *identity mapped* into the host process. This needs a 64-bit host and a non-colliding guest layout,
  and it is why a 32-bit guest's stack is mapped with `MAP_32BIT` (`share/revng/support.c:485-486`) **[code]**.
- **Reference**: lays out NSO modules in a guest memory window at a base, applies RELR relocations, binds imports.
  **Difference**: rev.ng uses the host linker as its loader. The reference recompiler uses an explicit window plus pointer
  translation.

### 3.2 Code discovery: the core problem for a general tool

**remill: recursive descent within a trace, with every unknown edge deferred.** `TraceLifter::Impl::Lift` keeps two worklists,
`trace_work_list` and `inst_work_list` (`lib/BC/TraceLifter.cpp:147-148`). It decodes from the trace head and switches on
the instruction category (`lib/BC/TraceLifter.cpp:394-660`):
- direct jumps and conditional branches become LLVM `br` to blocks that are enqueued (`:410-412`, `:612-614`);
- an **indirect jump** becomes `AddTerminatingTailCall(block, intrinsics->jump, ...)` (`:415-419`): the lifter just
  hands the problem to `__remill_jump(State&, pc, Memory*)` (`include/remill/Arch/Runtime/Intrinsics.h:121`);
- a direct call enqueues the target as a *new trace* and emits a call to its declaration (`:484-500`);
- a missing or unreadable byte becomes `__remill_missing_block` (`:341-344`), and any block left without a terminator
  gets one too (`:666-669`).

The devirtualisation hook `TraceManager::ForEachDevirtualizedTarget` (meant for "jump tables as `switch` statements",
`include/remill/BC/TraceLifter.h:69-76`) is an empty virtual in the library (`lib/BC/TraceLifter.cpp:48-53`, "Must be
extended"), and nothing in `lib/` calls it **[code]**. Jump-table recovery is not remill's job: McSema delegated it to
IDA Pro ("IDA is the only supported frontend for control-flow recovery", serialised as `CFG.proto`), and anvill takes
specs from a Ghidra or Binary Ninja plugin **[docs]**.

**rev.ng: an iterative fixpoint with LLVM as the analysis engine.** This is the most interesting part of either codebase.
- *Seeds*: `harvestGlobalData` registers `Model->ExtraCodeAddresses()`. For each non-PIC segment it scans every
  pointer-sized word, honouring endianness, for values that land in code. For PIC binaries it reads relocations instead
  (`lib/Lift/JumpTargetManager.cpp:558-605`, the PIC skip at `:564`) **[code]**.
- *During translation*: any constant stored to memory that looks like a PC is registered as a "simple literal"
  (`lib/Lift/InstructionTranslator.cpp:917-927`) **[code]**.
- *Escalating harvest* (`lib/Lift/JumpTargetManager.cpp:1311-1423`, comment at `:1311-1317`): the expensive analysis runs
  only when the cheap ones found nothing new:
  1. simple literals;
  2. SROA + InstSimplify, then `TranslateDirectBranchesPass`;
  3. InstCombine, then the same pass again;
  4. `RootAnalyzer::cloneOptimizeAndHarvest`: clone `root`, cut call edges, detach no-return fallthroughs, promote CSVs
     to allocas, clobber registers the default ABI does not preserve, "optimize the hell out of it", then ask the
     **AdvancedValueInfo** / `ValueMaterializer` analysis for the set of values the PC can hold before each `exit_tb`
     (`lib/Lift/RootAnalyzer.cpp:977-1039`, `:403-546`). This recovers jump tables without an architecture-specific
     pattern matcher;
  5. finally, function entries from the model.
- `peek()` loops `harvest()` until it finds no new targets and no new branches (`:885-902`).
- *Fallback at run time*: any PC that was never translated goes to `dispatcher.entry`, a `switch` over every known jump
  target. The default case checks `is_executable` and then calls `unknown_pc()`, which prints the PC and aborts
  (`JumpTargetManager.cpp:1094-1105`, `share/revng/support.c:305-318`) **[code]**. A jump into non-translated code (a
  dynamic library) uses a `setjmp` block, and a SIGSEGV handler `longjmp`s back when the foreign code returns into a
  guest executable address (`lib/Lift/ExternalJumpsHandler.cpp:230-234`, `support.c:441-452`) **[code]**.
- *Self-modifying and JIT code*: modelled in the address type only. `MetaAddress` carries an `Epoch` field for "different
  code at the same address at different time" (`docs/GeneratedIRReference.rst`) **[docs]**. I found no code that lifts
  more than one epoch.

**Reference**: discovery is over in 2.9 s by symbols, unwind tables and relocations, with jump tables found by symbolic
execution and a global function lookup table for indirect calls. **Difference**: the reference recompiler can count on
compiler-generated code from one toolchain, so a precise pattern-based jump-table pass is enough. rev.ng has to work
for hand-written assembly and 17 ISAs, so it pays for repeated whole-program LLVM optimisation in exchange for not
writing per-architecture heuristics.

### 3.3 Decoding and semantics: hand-written versus taken from a spec

**remill, hand-written path (x86, AArch64, SPARC).** The semantics are C++ templates, compiled *by clang to bitcode* at
build time (`cmake/BCCompiler.cmake:12`, `-emit-llvm`), and loaded by the lifter as a module of functions.
- `DEF_SEM(name, ...)` expands to `ALWAYS_INLINE __attribute__((flatten)) static Memory *name(Memory *memory, State &state, ...)`
  (`include/remill/Arch/Runtime/Definitions.h:57-59`).
- `DEF_ISEL(name)` expands to `extern "C" constexpr auto ISEL_##name [[gnu::used]]`, a named constant function pointer
  that binds one encoding to one template instantiation (`Definitions.h:51`).
- Example: x86 `ADD` (`lib/Arch/X86/Semantics/BINARY.cpp:36-44`): `Read` both sources, `UAdd`, `WriteZExt(dst, sum)`,
  then `WriteFlagsAddSub<tag_add>` sets CF, PF, AF, ZF, SF and OF eagerly (`:21-34`). It is bound per operand form with
  `DEF_ISEL_RnW_Rn_Rn(ADD_GPRv_GPRv_01, ADD)` and similar (`:83-94`). XED supplies the ISEL names (`ADD_GPRv_GPRv_01`).
- The lifter finds `ISEL_<function>` as a global in the semantics module (`lib/BC/InstructionLifter.cpp:23-31`). If it is
  missing, the lifter calls the `UNSUPPORTED_INSTRUCTION` semantics and returns `kLiftedUnsupportedInstruction`. Invalid
  bytes call the invalid-instruction semantics (`:104-116`). This is the same as the reference recompiler's
  "trap, don't fail".
- Per instruction, the lifter stores `PC = NEXT_PC` and `NEXT_PC += size`, then emits a call to the ISEL with
  `(memory, state, operands...)`. Atomic RMW instructions are bracketed with `__remill_atomic_begin/end`, and delay
  slots with `__remill_delay_slot_begin/end` (`InstructionLifter.cpp:118-226`) **[code]**. Delay slots (SPARC) are a
  first-class concept in the lifter (`TraceLifter.cpp` `try_add_delay_slot`).
- Undefined flag results return `__remill_undefined_N()` (`Intrinsics.h:66-80`), so a client can choose any value.
  The tests do so in `tests/X86/Run.cpp:470-494`.

**remill, spec path (SLEIGH).** `lib/BC/SleighLifter.cpp` (1,926 lines) uses Ghidra's SLEIGH processor specifications to
get **P-code** per instruction and emits it into the same `State`/`Memory` function shape. It is the only path for AArch32,
Thumb2 and PPC, and there are `_SLEIGH` variants for x86, amd64, AArch64 and SPARC32 (`lib/Arch/Arch.cpp:112-118`,
`:163-200`) **[code]**. remill therefore has both answers in one tree: hand-written where accuracy is worth the effort
(x86 flags, AVX), generated from a spec where coverage matters more.

**rev.ng: semantics borrowed from an emulator.** It writes no instruction semantics. `LibTcg::get` `dlopen`s
`libtcg-<arch>.so` (rev.ng's QEMU fork with the frontends exposed as a library), creates a context, and reads the arch's
TCG globals with their offsets into `env` (`lib/Lift/LibTcg.cpp:12-56`) **[code]**. `CodeGenerator::translate` calls
`translateBlock(bytes, size, pc, flags)`, with a Thumb flag when `MetaAddress` says so (`CodeGenerator.cpp:368-376`).
Each TCG op becomes LLVM IR. TCG `call` ops become calls to `helper_<name>` (`InstructionTranslator.cpp:572`), whose
bodies are QEMU's C helpers compiled to bitcode and linked in (`CodeGenerator.cpp:202-205`). Endianness is handled per
memory op: if guest and host differ, every load or store wider than a byte goes through `llvm.bswap`
(`InstructionTranslator.cpp:873-879`) **[code]**.

**Reference**: hand-written semantics per AArch64 form, differential-tested against Unicorn. **Difference**: remill
and the reference recompiler both hand-write. rev.ng reuses an emulator that is already correct across many
architectures, at the cost of IR shaped for a JIT (helper calls, `cc_op` lazy flags, `exit_tb`).

### 3.4 IR and passes

Neither has its own mid IR, and both go straight to LLVM.
- remill: one LLVM function per *trace*, with the signature `Memory *(State *, addr_t pc, Memory *)`. The threaded
  `Memory *` token orders memory side effects. The doc says it "enforce[s] a total order across all memory writes"
  (`docs/LIFE_OF_AN_INSTRUCTION.md:222`) **[docs]**. Optimisation is the client's job (`lib/BC/Optimizer.cpp`, 92 lines).
- rev.ng: one giant `root` function first, then a *pipeline* of LLVM passes that restructure it: `FunctionCallIdentification`,
  `PruneRetSuccessors`, GlobalDCE (`CodeGenerator.cpp:674-677`), then EarlyFunctionAnalysis (`lib/EarlyFunctionAnalysis/`:
  CFG collection, ABI detection, register usage), `IsolateFunctions`, and `EnforceABI`, which "promotes global variables
  CSV to function arguments or local variables, according to the ABI analysis" (`lib/FunctionIsolation/EnforceABI.cpp:1-2`).
  It ends in the decompiler's own MLIR dialect (`lib/Clift*`) **[code]**.
- **Reference**: an own SSA-within-block mid IR, a verifier, and hook edits before LLVM. That is possible because hook
  sites and passes are guest-aware. A general lifter cannot know which guest-level rewrites are safe, so it uses LLVM's.

### 3.5 Code generation and ABI

- remill: lifted traces take three arguments, `(State&, pc, Memory*)`, and control-flow intrinsics have the same shape,
  so any unknown edge is a *tail call* to an intrinsic (`Intrinsics.h:112-126`) **[code]**. The convention is the same
  as the reference recompiler's `void f(Ctx*)` plus musttail. The difference is that the PC and memory token are explicit.
- rev.ng: before isolation, the whole program is `void root(i64 stack)`, called from `support.c` `main`
  (`CodeGenerator.cpp:254-261`, `support.c:519`). Registers are globals, so calls and returns are just branches through
  the dispatcher. After isolation, functions get real arguments from the detected ABI **[code]**. The docs warn that
  register allocation on the huge `root` can be "prohibitively costly", so use `-regalloc=fast`
  (`docs/FromIRToExecutable.rst`) **[docs]**.

### 3.6 Runtime and guest model: how state and memory are represented

**remill `State`.** It is a packed C struct, identical in size across feature levels. x86 `X86State` is ArchState (16 B:
hypercall id and vector) + 32 × 64 B `VectorReg` (always AVX512 width) + `ArithFlags` 16 B + `Flags` 8 B + segments +
`AddressSpace` 96 B + `GPR` 272 B + x87, MMX, FPU 512 B, seg caches, and `k_reg`. A static assert fixes the total at
`96+3264+16+128` bytes (`include/remill/Arch/X86/Runtime/State.h:751-775`, `include/remill/Arch/Runtime/State.h:21-38`)
**[code]**. Two design rules worth copying:
- **Tear fields**: a `volatile uint64_t _N` sits between every GPR and a `volatile uint8_t` between every flag
  (`State.h:425-444`, `:678-717`). The comment says this "Prevents LLVM from casting a `GPR` into an `i64`" and
  "Prevents load/store coalescing", which keeps each logical register a separate memory object for analysis.
- **One layout everywhere**: no pointers, no `long double`, explicit padding, `-Wpadded` fatal, and "Trust but verify the
  static_asserts ... Clang will LIE to you" when a DataLayout is swapped (`State.h:20-35`). This lets 32- and 64-bit or
  AVX and non-AVX bitcode be mixed (`docs/DESIGN.md`) **[docs]**.
- **Memory is abstract**: every guest access is `__remill_read_memory_N(Memory*, addr_t)` or
  `__remill_write_memory_N(...)` returning a new `Memory*`. There are also barriers (`load_load`, `store_store`, ...),
  compare-exchange, fetch-and-op, FPU exception and rounding, and I/O ports (`Intrinsics.h:25-295`). Guest memory and
  "runtime memory" (State, allocas) are kept distinct for transparency (`docs/DESIGN.md`) **[docs]**.

**rev.ng CSVs.** CPU state is a set of *LLVM globals* ("CPU State Variables"), one per TCG global, named (`@rax`,
`@cc_op`) or by env offset (`state_0x123`), and created on demand (`docs/GeneratedIRReference.rst`,
`lib/Lift/VariableManager.cpp`). Helpers still expect a QEMU `CPUArchState *env`, so `@env` is a constant global holding
the env offset (`VariableManager.cpp:176-184`). Helper loads and stores at env offsets are mapped onto CSVs
(`storeToCPUStateOffset`/`loadFromCPUStateOffset`, `:187-312`), and `lib/HelperArgumentsAnalysis/CPUStateUsage.*`
analyses which parts of the state each helper touches **[code]**. Guest memory is accessed by `inttoptr` of the guest
address with no window and no base add (`InstructionTranslator.cpp:890`, `:910`) **[code]**. This works only because of
the identity-mapped link (§3.1).

**Reference**: `Ctx*` with a static-asserted layout shared by lifted code and host, a guest memory window, an exclusive
monitor, and LSE atomics. **Difference**: remill leaves memory entirely to the client. rev.ng uses the host address
space directly. The reference recompiler chooses the window because the Switch's address layout and the host's cannot
coincide.

### 3.7 Floating point

- remill: host float operations (`FAdd`, `FAddV32`, ... in `BINARY.cpp:46-77`). Rounding and exceptions go through
  `__remill_fpu_*` intrinsics (`Intrinsics.h:264-288`). The test harness resets `MXCSR` with `fesetenv(FE_DFL_ENV)`
  (`tests/X86/Run.cpp:830-846`) **[code]**. There is no explicit NaN or FZ model beyond what the host does **[inferred]**.
- rev.ng: whatever QEMU does. QEMU implements guest FP in softfloat helpers, so it is bit-exact but slow
  (`docs/Overview.rst`, "Helper Functions") **[docs]**.
- **Reference**: an explicit float model with a fast path and an exact slow path. That is the middle ground neither
  general tool takes.

### 3.8 OS / HLE

- remill: none. `int 0x80` becomes `state.hyper_call = kX86IntN; interrupt_vector = 0x80` plus
  `__remill_async_hyper_call` (`docs/LIFE_OF_AN_INSTRUCTION.md:173-179`, `HyperCall.h`) **[docs]**.
- rev.ng: QEMU **linux-user** syscall emulation is compiled in. `support.c` `main` maps a 16×256-page stack and a `brk`,
  builds the Linux initial stack (argv, env, auxv) in `prepare_stack`, calls `syscall_init()`, installs the SIGSEGV
  handler, and calls `root(stack)` (`share/revng/support.c:466-519`) **[code]**. The boundary is the *syscall*.
- **Reference**: the boundary is the *SDK* (`nn::`). Cutting lower (SVC) would mean emulating Horizon's IPC services.
  Cutting at syscalls is cheap for Linux only because QEMU already did the work.

### 3.9 GPU and shaders

Not applicable to either tool.

### 3.10 Hooks, patches, mods

- remill: client-defined. Intrinsic bodies are the hook points, and `newpc`-style per-instruction callbacks are up to the
  client.
- rev.ng: each guest instruction is delimited by a `newpc(pc, size, isJT, ...)` call, which `support.c` can implement
  for PC tracing (`support.c:396-430`, `REVNG_TRACE_PATH`). Recompiled IR can be instrumented with stock LLVM
  sanitizers for fuzzing (`docs/Overview.rst`) **[code]/[docs]**. Neither has hook sites as data.

### 3.11 Build and caching

- remill: semantics bitcode is built once per arch with clang (`cmake/BCCompiler.cmake`). There is no per-binary cache.
- rev.ng: a pipeline system (`lib/Pipebox`, `revng` CLI with `revng translate`) over a serialisable `Model`
  (TupleTree). The helper analysis sorts `DenseSet` output so artefacts do not depend on iteration order
  (`lib/HelperArgumentsAnalysis/*.cpp`, comment "Sort, so that what gets written out does not depend on either") **[code]**.

### 3.12 Testing and verification

- remill: per-instruction **native-versus-lifted differential testing**. Each test is assembled in `tests/X86/*/*.S`
  (`TEST_BEGIN(ADDal, 1)` with `TEST_INPUTS(...)`). The harness runs it natively and saves the machine state before and
  after into `gLiftedState`/`gNativeState`, runs the lifted bitcode from the "before" state, and requires the two
  `State`s to match (`tests/X86/Run.cpp:94-106`, `:860-910`) **[code]**. It is the same idea as the reference
  recompiler's Unicorn tests, but the oracle is the real CPU, so the tests run only on a matching host.
- rev.ng: FileCheck tests on IR (`tests/filecheck`), ABI tests, unit tests. `PostLiftVerifyPass` asserts IR invariants.
  The docs say recompilation is done "for ensuring the accuracy of the lifting process" **[docs]**.

### 3.13 Distribution, legal, and the classic literature

Both are open-source tools that take a binary the user owns. Nothing is shipped, so there is no distribution model.

**Brief notes on the related tools and literature:**
- **McSema** (Trail of Bits, archived 2022): IDA Pro recovers the CFG and writes `CFG.proto`, then `mcsema-lift`
  uses remill to emit bitcode. **anvill** is its successor: it takes function and variable *specs* (from a Ghidra plugin,
  or a Binary Ninja one at the `binja-final-version` tag), lifts with remill, and aims at high-quality bitcode for Rellic
  to decompile to C **[docs]**. Lesson: the lifter and CFG recovery are separate products, and CFG recovery is the
  part bought from a disassembler.
- **Ghidra P-code / SLEIGH**: a declarative processor spec language (tokens, constructors, a semantic section in P-code).
  Ghidra compiles it to a decoder that emits about 60 P-code ops over *varnodes* (space, offset, size). Registers,
  RAM and temporaries are all address spaces. This is the "generated from a spec" answer, and remill reuses it
  (§3.3) **[docs]/[inferred]**.
- **QEMU TCG**: a JIT IR of simple, side-effect-free ops with helpers for complex semantics and `exit_tb`/`goto_tb` for
  block chaining (`docs/Overview.rst`) **[docs]**. rev.ng's bet is that TCG is good enough semantics for 17 ISAs.
- **Why fully static translation is undecidable in general.** Telling code from data in a von Neumann image is
  equivalent to the halting problem: whether a byte is ever executed depends on arbitrary computation
  (Horspool & Marovac 1980). Specific obstacles are indirect jumps whose target set depends on run-time values,
  computed or encrypted code, self-modifying code and code loaded into RAM, variable-length overlapping instructions
  (x86), and data embedded in text (ARM literal pools). Every practical static translator therefore has a run-time
  fallback: rev.ng's dispatcher plus `unknown_pc` abort, remill's `__remill_jump`/`__remill_missing_block`, and DEC's
  FX!32 and VEST/mx, which fall back to an emulator **[inferred]/[docs]**.
- **Static recompilation for games**: Andrew Kelley's *Jamulator* (2013) statically recompiled NES 6502 games through
  LLVM. He hit code/data ambiguity, indirect stores to memory-mapped PPU/APU registers needing run-time checks, PPU timing
  needing a runtime call after every instruction, interrupts and mappers. He concluded it has no practical use for
  emulation and that a JIT is better, because only at run time can you see which memory is executed. He ended up
  embedding an interpreter (https://andrewkelley.me/post/jamulator.html) **[docs]**. Modern console recompilers succeed
  where Jamulator failed because they target later platforms with compiled C/C++ code, an OS with a loader, and no
  cycle-coupled hardware **[inferred]**.
- **rev.ng paper**: Di Federico, Payer, Agosta, CC 2017. It recovers CFGs and function boundaries on LLVM IR with no
  architecture-specific heuristics, handling tail calls, noreturn functions and hand-written asm, and reports results
  comparable to or better than IDA Pro, BAP/ByteWeight and angr on MIPS, ARM and x86-64 **[docs]**.

## 4. What is unique here (ideas worth stealing)

1. **Semantics as C++ compiled to bitcode, bound by name** (`DEF_SEM`/`DEF_ISEL` → `ISEL_<name>` globals). You write
   semantics in a real language with templates and test them natively, and the lifter is just "call this function and
   inline it". A recompiler could write its AArch64 semantics this way instead of in an IR builder.
2. **Tear fields in the state struct.** They stop LLVM from merging adjacent registers into one wide load or store, which
   would create false dependencies and hide register identity from later analyses. This is cheap and applies to any
   `Ctx` layout fed to LLVM.
3. **Escalating harvest.** Run cheap analyses first and the whole-program optimise-and-value-range pass only when the
   cheap ones find nothing new (`JumpTargetManager::harvest`). Any discovery pass that iterates to a fixpoint can use
   this pattern.
4. **A threaded memory token** (`Memory *` in and out of every access) makes memory order explicit in SSA without
   `volatile`. It also gives a later lowering one place to choose plain loads, a window add, or checked MMIO.
5. **Reuse an emulator frontend for semantics** (libtcg). If the target ISA is obscure and QEMU, MAME or another
   emulator already models it, lifting its IR beats writing semantics from scratch. Keep its helpers for the hard
   cases (FP, SIMD).
6. **Identity-mapped segments through the linker** (`--section-start`). When the guest layout fits the host, guest
   pointers need no translation at all.

## 5. Comparison with the reference recompiler

| Aspect | remill / rev.ng | Reference | Why they differ |
|---|---|---|---|
| Input scope | Any binary of a supported ISA | One game build, by hash | Generality versus exactness |
| Discovery | remill: trace recursive descent, unknown edges to intrinsics. rev.ng: fixpoint plus LLVM value analysis | Symbols, unwind, relocations, jump tables by symbolic execution, 2.9 s | A known toolchain makes patterns sufficient |
| Indirect jumps | `__remill_jump` (client) / dispatcher `switch` plus `unknown_pc` abort | Per-site cache plus global lookup table, with all functions known | The reference can enumerate every target ahead of time |
| Semantics | remill: hand-written C++ (x86, A64) plus SLEIGH. rev.ng: QEMU TCG plus helpers | Hand-written per form | Accuracy and control versus coverage |
| IR | LLVM directly | Own mid IR, then LLVM | The reference needs guest-aware edits (hooks) |
| CPU state | remill: packed `State` with tear fields. rev.ng: one LLVM global per register (CSV) | `Ctx*` with static-asserted layout, shared header | Similar, but rev.ng uses globals for QEMU helpers |
| Memory | remill: intrinsics. rev.ng: `inttoptr` identity map | Memory window plus base | The guest layout cannot be mapped 1:1 on the host |
| Flags | remill: eager per instruction. rev.ng: QEMU lazy `cc_op` | NZCV as locations, synced by dataflow | Different ISAs |
| FP | Host floats (remill) / softfloat (rev.ng) | Fast path plus exact slow path | The reference must be both fast and exact for a game |
| OS | None / Linux syscalls via QEMU linux-user | HLE at the `nn::` SDK boundary | The target OS decides the cut |
| Unknown code at run time | Abort (`unknown_pc`) or client intrinsic | Trap at the address | Same idea |
| Testing | remill: native versus lifted per instruction | Unicorn differential per form | Same idea, different oracle |
| Output goal | Analysis and decompilation first, recompilation second | A shippable, fast native game | Different users |

**What a console recompiler gains by knowing its one binary and OS** **[inferred]**:
- *A closed world*: every function is known, so indirect calls go through a complete table instead of an aborting
  dispatcher. One build hash means discovery can be checked against an expected count.
- *A known toolchain*: jump-table shapes, PLT stubs and setjmp patterns are fixed, so a pattern matcher beats generic
  value analysis.
- *No self-modifying code* (the Horizon NX/W^X policy) and no data in text beyond known literal pools.
- *A known OS ABI*: HLE can cut at the SDK, not at syscalls, so most OS code never has to be lifted or emulated.
- *Targeted hooks and mods* as IR edits at known sites, which a general lifter cannot offer.
- *A floating-point model tuned to the game's actual needs* instead of softfloat everywhere.

## 6. Pitfalls and lessons

- **The lifter is the easy half.** remill punts CFG recovery to IDA or Ghidra, and rev.ng spends most of `lib/Lift` on it.
  Budget for discovery accordingly.
- **LLVM will merge your registers** unless you stop it (remill's tear fields), and **clang will lie about struct sizes**
  after a DataLayout swap (`State.h:29-32`).
- **One giant function does not scale in the backend**: rev.ng's own docs recommend `-regalloc=fast` for `root`. Isolate
  functions before codegen.
- **Phis in the dispatcher signal a lifting bug**, an uninitialised TCG temporary (asserted at `CodeGenerator.cpp:668-669`).

- **`cpu_loop_exiting`**: QEMU helpers that would leave the JIT loop must be patched. rev.ng resets the flag after every
  call to a function tagged `revng.cpu_loop_exits` (`CodeGenerator.cpp:610-631`). Emulator semantics carry emulator
  assumptions.
- **Pointer scanning of data only works for non-PIC code**. PIC needs relocations (`JumpTargetManager.cpp:564-566`).
- **Static recompilation of cycle-coupled consoles fails** (Jamulator). It works when the platform looks like a PC:
  compiled code, an OS, asynchronous GPU.
- **Docs rot**: rev.ng's `docs/*.rst` describe `libtinycode`, but the code now loads `libtcg-<arch>.so`
  (`LibTcg.cpp:15`). Trust the source.

## 7. Sources

- remill repo https://github.com/lifting-bits/remill @ 66c488c: `README.md`, `docs/DESIGN.md`,
  `docs/LIFE_OF_AN_INSTRUCTION.md`, `include/remill/Arch/X86/Runtime/State.h`, `include/remill/Arch/Runtime/State.h`,
  `include/remill/Arch/Runtime/Intrinsics.h`, `include/remill/Arch/Runtime/Definitions.h`,
  `lib/Arch/X86/Semantics/BINARY.cpp`, `lib/BC/InstructionLifter.cpp`, `lib/BC/TraceLifter.cpp`,
  `include/remill/BC/TraceLifter.h`, `lib/BC/SleighLifter.cpp`, `lib/Arch/Arch.cpp`, `cmake/BCCompiler.cmake`,
  `tests/X86/Run.cpp`, `tests/X86/BINARY/ADD.S`.
- rev.ng repo https://github.com/revng/revng @ 9b6db40: `README.md`, `docs/Overview.rst`, `docs/FromIRToExecutable.rst`,
  `docs/GeneratedIRReference.rst`, `lib/Lift/LibTcg.cpp`, `lib/Lift/CodeGenerator.cpp`, `lib/Lift/JumpTargetManager.cpp`,
  `lib/Lift/RootAnalyzer.cpp`, `lib/Lift/InstructionTranslator.cpp`, `lib/Lift/VariableManager.cpp`,
  `lib/Lift/ExternalJumpsHandler.cpp`, `lib/FunctionIsolation/EnforceABI.cpp`, `lib/FunctionIsolation/IsolateFunctions.cpp`,
  `lib/Recompile/LinkForTranslation.cpp`, `lib/HelperArgumentsAnalysis/CPUStateUsage.h`, `share/revng/support.c`.
- McSema https://github.com/lifting-bits/mcsema (archived 2022-08-23). anvill https://github.com/lifting-bits/anvill.
- rev.ng paper: Di Federico, Payer, Agosta, "rev.ng: A Unified Binary Analysis Framework to Recover CFGs and Function
  Boundaries", CC 2017, https://www.nebelwelt.net/files/17CC.pdf and
  https://conf.researchr.org/details/CC-2017/CC-2017-papers/2/rev-ng-A-Unified-Binary-Analysis-Framework-to-Recover-CFGs-and-Function-Boundaries.
  LLVM dev meeting 2016 slides: https://llvm.org/devmtg/2016-11/Slides/DiFederico-rev.ng.pdf.
- Andrew Kelley, "Statically Recompiling NES Games into Native Executables with LLVM and Go",
  https://andrewkelley.me/post/jamulator.html.
- Horspool & Marovac, "An approach to the problem of detranslation of computer programs", Computer Journal 1980
  (cited from memory, not fetched).
