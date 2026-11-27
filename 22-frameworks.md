# Recompilation frameworks and other console recompilers

Main question: **what does it take to turn a one-off recompiler into a reusable framework, and which design choices
recur across consoles?** Three projects are read in depth from source: **ReXGlue** (Xbox 360, the most complete SDK),
**PSXRecomp** (PlayStation 1, the most complete answer to streamed overlays), and **GB Recompiled** (Game Boy, the
smallest complete framework, with an IR). The rest of the field is in a table. Repos were shallow-cloned on
2026-11-27 as shallow clones, read only. Paths below are relative to each repo. Tags: **[code]** read in
source, **[docs]** README/docs, **[inferred]** my conclusion.

## 1. Identity

### Survey (brief)

| Project | Target (CPU / OS / GPU) | Output | Status, licence | Notes |
|---|---|---|---|---|
| **ReXGlue** (rexglue/rexglue-sdk) | Xbox 360: PowerPC Xenon (VMX128), xboxkrnl, Xenos | C++ | early development; BSD-3 plus Xenia portions; ~1.3k stars | in depth below |
| **PSXRecomp** (mstan/psxrecomp, now RetroPortingToolKit/psxrecomp) | PS1: MIPS R3000A + GTE, BIOS, GPU FIFO | C | "beta framework"; PolyForm Noncommercial 1.0.0 | in depth below; ~16 game repos listed in README |
| **GB Recompiled** (arcanite24/gb-recompiled) | Game Boy / GBC: Sharp LR35902, no OS, PPU | C | experimental, v0.1.0; MIT | in depth below |
| XenonRecomp (hedge-dev) | Xbox 360 | C++ | MIT, ~6.8k stars, last push 2025-08 | ReXGlue's codegen ancestor ("much of the codegen analysis logic and instruction translations are based on their work", ReXGlue README) [docs]; covered by its own note |
| rexdex/recompiler | Xbox 360 -> Windows | C++ | MIT, unmaintained since 2022 | the first X360 static recompiler, credited by ReXGlue [docs] |
| N64Recomp | N64 MIPS | C | MIT | covered by its own note |
| PS2Recomp (ran-j) | PS2 EE (MIPS R5900) | C++ | GPL-3.0 | covered by its own note |
| DolRecomp (ExpansionPak) | GameCube / Wii (Gekko/Broadway), experimental Wii U | C | GPL-3.0, ~200 stars | a GBAtemp post says the decoder covers 236 opcodes and that it is not a drop-in port tool [docs, web] |
| gcrecomp (sp00nznet) | GameCube | C++ | 10 stars | "shared GameCube recompilation toolkit"; used by sp00nznet's Ikaruga / Wind Waker repos [docs, web] |
| snesrecomp (mstan, now RetroPortingToolKit) | SNES 65816 | C (Python recompiler) | alpha; differential fuzzer against an embedded snes9x [web] | same author as PSXRecomp |
| RecompOne (BlackLabelHQ/flafmg) | PS1 | C# | MIT, ~640 stars | WIP; README says interrupts and overlays are unsolved [web] |
| jamulator (andrewrk, 2013) | NES 6502 | LLVM via Go | unmaintained | the author's write-up concludes static recompilation of NES is not worth it (self-modifying RAM code, code/data ambiguity); Rosenzweig's "Solving BIT Magic" answers one of its blockers [web] |
| NESgen (Xenomega, 2017) | NES | C | course project | [web] |
| Kirikae (Cor3Duo) | Switch 1 (AArch64, Horizon) | Rust | Apache-2.0 | a Switch-1 recompiler with an `a64` crate [web] |
| totk-pc-recomp (valentderah) | Switch 1 TotK 1.4.3 | C | MIT, ~8.4k stars | Windows/Vulkan port [web]. The "a64-kit / TOTKPort" lineage named in 00-overview could **not be found** under those names in public search. |

### The three in depth

- **ReXGlue** - "recompiles Xbox 360 PowerPC code into C++ ahead of time" and builds on Xenia (kernel, GPU) and
  XenonRecomp (codegen) [docs, README]. Hosts: Windows, Linux x64/arm64, macOS x64/arm64 (CI badges) [docs]. Requires
  Clang 20+ [docs, getting-started.md]. Games reported built on it: Tony Hawk's Project 8, X-Men Destiny, Skate 3,
  AC6, Blue Dragon (community repos and press) [web]. Shape: an installed **SDK package** + a `rexglue` CLI
  (`init`, `codegen`) + CMake function `rexglue_project` (`cmake/rexglue_project.cmake:2`) [code].
- **PSXRecomp** - "translates MIPS R3000A programs into C and builds native applications around a shared PS1 hardware
  runtime"; overlays captured, compiled and cached; interpreter fallback [docs, README]. Game repos hold only
  `game.toml`, seeds and CMake, with `psxrecomp/` as a submodule [docs, ARCHITECTURE.md].
- **GB Recompiled** - "turns Game Boy and Game Boy Color ROMs into portable C projects ... links that code with a shared
  SDL2 runtime" [docs, README]. One command produces a self-contained CMake project including a copy of the runtime.

## 2. Pipeline at a glance

ReXGlue [docs codegen-pipeline.md; code `src/codegen/pipeline.h:75`]:
1. `rexglue init` writes a TOML manifest, CMake files, `main.cpp`, a hooks `.cpp`.
2. The project build runs `rexglue codegen`: parse manifest + includes, scan hook sources for mid-function hooks,
   load XEX images **with the SDK's own runtime loader**.
3. Per binary, if the content stamp changed: Register -> Scan -> Discover (fixed point, plus vtable scan) -> Gap fill
   -> Merge -> Validate. Any validation error stops the run.
4. Write `DEFINE_REX_FUNC` C++ bodies, partitioned into ~1 MiB files, plus init/register/pch files from templates.
5. Clang compiles them; link with hooks (object library) and `rex::sdk` (kernel, Xenos GPU, audio, input, UI).

PSXRecomp [docs ARCHITECTURE.md, EXECUTION_MODEL.md]:
1. Recompile the BIOS ROM (OpenBIOS bundled, or a retail BIOS) and the disc's PS-X EXE to `_full.c` + `_dispatch.c`.
2. Link with the C runtime (memory, MMIO hardware models, GTE, renderers).
3. At run time, overlays loaded from disc are captured, recompiled by the same recompiler, compiled by gcc or bundled
   tcc into DLLs, content-hash cached, and dispatched; an interpreter runs what is not native yet.

GB Recompiled [docs README]: ROM -> decoder + analyzer (banked) -> IR + metadata -> C emitter -> generated project
with an embedded runtime snapshot -> host compiler -> executable; interpreter fallback in the runtime.

## Loading

- **ReXGlue**: XEX (with DLL "modules" as separate binaries). The codegen tool does not have its own loader: `ToolApp::Open`
  builds a `rex::kernel::TitleRuntime`, sets the game root, entry and imports, and calls `runtime->Load()`
  (`src/codegen/tool_runtime.cpp:66-79`) [code]. So the tool sees the image exactly as the running program will.
  Imports become `__imp__<Export>` thunks [docs]. The reference recompiler has a separate loader written to match an
  emulator's layout; ReXGlue reuses the runtime loader instead.
- **PSXRecomp**: PS-X EXE from the disc, BIOS ROM at `0xBFC00000` (`src/main_bios.cpp`, `src/main_psx.cpp`) [docs].
  Overlays do not exist at build time; see Runtime. `game.text_size` can narrow analysis below the header size
  [docs config_schema.md].
- **GB Recompiled**: a flat banked ROM; there is nothing to relocate, but every address in `0x4000-0x7FFF` is ambiguous
  until the bank is known. `BankTracker` records bank switches and cross-bank calls, marking dynamic ones
  (`recompiler/include/recompiler/bank_tracker.h:17-56`) [code].

## Code discovery

- **ReXGlue**: seeds from import thunks, millicode patterns (`__savegprlr_14` ...), manifest `[functions]`, `.pdata`, and
  C++/SEH exception tables; `bl` targets create functions; an unconditional `bctr` is read as a jump table unless
  `[[switch_tables]]` overrides; **MSVC RTTI vtable scan** makes every vtable slot a function; gap fill; merge turns
  out-of-function `b` into tail calls and marks register-sharing funclets [docs codegen-pipeline.md; code
  `src/codegen/pipeline.h:75-83`, `src/codegen/config.h:60-71,213`]. **Validate** fails the build on any direct
  branch into unknown code; the fix is a manifest entry (`[entrypoint.functions] 0x82001234 = {}`) [docs
  getting-started.md]. This is "fail closed at build time".
- **PSXRecomp**: seeds exported from Ghidra (`recompiler/seeds/phase2_ghidra_seeds*.json`) [code, file list];
  `discovery = "whole-image"` (sweep + pointer-table heuristics) or `"reachable"` (entry + seeds + direct `jal`, unresolved
  `jalr` "fail closed to runtime interpretation") [docs config_schema.md:198-235]. Misses at run time are logged
  for re-seeding. "Fail closed at run time" - to the interpreter.
- **GB Recompiled**: static analysis, optionally seeded by a **trace** of PCs sampled from PyBoy at frame boundaries; the
  doc says this is "a low-fidelity discovery hint, not literal ground truth" [docs GROUND_TRUTH_WORKFLOW.md].

## Decoding and semantics

- **ReXGlue**: big-endian PowerPC with VMX128 (`v0..v127`), CR fields as separate structs with `lt/gt/eq/so` bits
  (`include/rex/ppc/context.h:387-470`) [code]. Reservations: `lwarx` stores the raw loaded value in `ctx.reserved`;
  `stwcx.` becomes a `std::atomic::compare_exchange_strong` against it, setting `cr0.eq`
  (`src/codegen/builder/memory.cpp:59-86`) [code]. That is a value-compare monitor, like the reference's exclusive
  monitor without address tracking. `mtmsrd`-from-`r13` is a global lock unless `skip_msr` [docs].
- **PSXRecomp**: MIPS-I branch delay slots and the load delay slot. Delay slots are emitted at their own address, not
  folded into the branch, because other branches can target a delay slot; the branch resolves after it
  (`recompiler/src/full_function_emitter.cpp:326-345`) [code]. The load delay is modelled for values
  (`recompiler/src/code_generator.cpp:35`) and for **timing**: `CPUState` carries Beetle-derived pipeline interlock
  fields (`read_absorb`, `ld_absorb`) and mult/div and GTE completion deadlines (`runtime/include/cpu_state.h:24-68`)
  [code]. The reference recompiler counts no guest cycles; PS1 games depend on them.
- **GB Recompiled**: 8-bit CPU, flags Z/N/H/C. Each IR instruction carries its `FlagEffects` and its cycle cost
  (`recompiler/include/recompiler/ir/ir.h:182-235`) [code].

## IR and passes

- **ReXGlue**: no IR. Builders print C++ text per instruction directly (`src/codegen/builder/*.cpp`, ~5,200 lines) [code].
  Optimisation is left to Clang, steered by flags that move registers into C++ locals (`*_as_local`), drop LR/MSR, and
  forward stack stores in a block (`src/codegen/config.h:151-194`) [code].
- **PSXRecomp**: no separate IR either; a CFG (`control_flow.cpp`, `basic_block.cpp`) feeds the C emitter [docs].
- **GB Recompiled**: has a real IR (`Program`/`Function`/`BasicBlock`/`IRInstruction`, `ir.h:212-329`) and passes
  `ConstantPropagation`, `DeadCodeElimination`, `UnreachableBlockElimination`, `FlagElimination`
  (`ir/ir_optimizer.h:40-78`) [code]. Flag elimination is the one that pays on an 8-bit CPU where nearly every ALU op
  writes flags. This is the same reason the reference has a mid IR with dataflow before LLVM.

## Code generation and ABI

- **ReXGlue**: `void name(PPCContext& ctx, u8* base)`. `DEFINE_REX_FUNC` emits the body as `__imp__name` and `name` as a
  **weak alias** (or, on Mach-O, a weak one-jump thunk because ld64 has no overridable alias)
  (`resources/templates/codegen/pch_h.inja:60-80`) [code]. `REX_FUNC_PROLOGUE` tells Clang `base` is 32-byte aligned
  (`pch_h.inja:86`). Out-of-function branches are `REX_MUSTTAIL return f(ctx, base);` (`include/rex/platform.h:155`).
  Indirect calls index a table in guest memory at `IMAGE_BASE + IMAGE_SIZE`, slot `(addr - CODE_BASE) * 2` (8-byte host
  pointer per 4-byte instruction), and fall back to `rex::ppc::ResolveFunction` across all modules
  (`resources/templates/codegen/_indirect_call.inja:15-45`); an unknown target returns `InvalidFunctionTrap`
  (`src/ppc/kernel_hook.cpp:39-46`) [code]. Very close to the reference's `void f(Ctx*)` + musttail + lookup table, but
  without per-site caches.
- **PSXRecomp**: `void fn(CPUState* cpu)` (`recompiler/src/full_function_emitter.cpp:1729`) [code]. Anything not a
  direct in-function branch goes through `call_by_address(cpu, addr)` -> `psx_dispatch_call(cpu, addr, $ra)`
  (`runtime/include/psx_runtime.h:16-18`), which forwards to whichever BIOS backend is active
  (`runtime/src/psx_bios_backend.c:102-112`) [code]. Static `jal`s carry a "stale-static guard" that re-dispatches when
  the target RAM no longer holds the compiled code (`recompiler/src/code_generator.cpp:3480`) [code].
- **GB Recompiled**: `GBContext*` with unpacked flags (`runtime/include/gbrt.h:259-300`). A direct call into switchable ROM
  is guarded by `if (gb_resolve_rom_bank(ctx, target) == bank)`; on failure the generated code returns to
  `gb_dispatch`, which resolves the bank at run time (`recompiler/src/codegen/c_emitter.cpp:1243-1258`) [code].

## Runtime and guest model

- **ReXGlue**: the whole 4 GiB guest space at one host base; guest `A` at `base + A`; physical RAM also at
  `base + 0x100000000`; Xbox heaps reproduced (`v00000000` ... `ve0000000`) [docs runtime/memory.md]. The `0xE0000000`
  view starts at physical `0x1000`; on 16 KiB-page hosts that cannot be mapped, so generated code adds `0x1000`
  through `REX_PHYS_HOST_OFFSET`, a build-time choice checked at load (`pch_h.inja:102-107`) [code, docs]. Every load
  and store byte-swaps (`pch_h.inja:110-127`). MMIO (GPU at `0x7FC80000`, APU at `0x7FEA0000`) is classified **at
  codegen time**: proven accesses call the block handler, uncertain ones get a runtime address test (`REX_MM_*`,
  `pch_h.inja:201`), and `codegen.mmio.json` reports all sites [code, docs]. Guest threads are host threads; fibers are
  host fibers [docs shims.md].
- **PSXRecomp**: memory through function pointers in `CPUState` (`cpu_state.h:33-38`) because every access may hit MMIO
  [code]. The overlay system is the core: each compiled entry has its exact code byte ranges, their CRC and a
  page-generation snapshot; a write to a watched page bumps its generation and dispatch re-hashes lazily; several
  candidates can share one PC (Tomba loads village and overworld code at the same addresses) and dispatch picks the
  one whose hash matches live RAM (`runtime/src/overlay_loader.c:60-110`, `ov_ranges_crc` at `:625`) [code]. Order:
  static compiled overlays, then DLL overlays, then the dirty-RAM interpreter
  (`runtime/src/dirty_ram_interp.c:3527-3537`) [code]. New fields are "appended at END so prior field offsets are
  unchanged (precompiled overlay DLLs bake offsets)" (`cpu_state.h:54-62`): the context layout is an ABI shared
  with DLLs compiled later.
- **GB Recompiled**: one `GBContext` holds CPU and hardware state; generated code calls `gb_tick()` with cycles. The
  runtime defines `gb_dispatch` as a **weak** symbol that interprets (`runtime/src/gbrt.c:4539-4543`); the generated
  project's strong `gb_dispatch` overrides it [code]. Same weak-symbol trick as ReXGlue, used for the dispatcher.

## Floating point

- **ReXGlue**: scalar FPU and VMX need different host flush modes. `FPSCRRegister` keeps the host control word (`csr`)
  (`context.h:239-250`); the builder tracks per function whether the host is in FPU or VMX mode and only emits
  `SetFlushMode(vscr.nj)` / `DisableFlushMode()` at transitions (`src/codegen/builder/context.cpp:401-413`) [code].
  `[vector_math]` selects fast (host SIMD) or exact (bit-exact) for FMA, dot products and estimates
  (`src/codegen/config.h:101`) [code, docs]. This is the reference's fast-path/slow-path split, chosen per
  instruction family in config rather than per operand at run time.
- **PSXRecomp / GB**: no FPU. The PS1 GTE is fixed-point and is emitted inline [docs]. Not applicable for GB.

## OS / HLE

- **ReXGlue**: HLE of xboxkrnl/XAM/XBDM exports, bound by symbol:
  `REX_EXPORT(__imp__NtCreateFile, rex::kernel::xboxkrnl::NtCreateFile_entry)` (`src/kernel/xboxkrnl/xboxkrnl_io.cpp:789`)
  [code]. Above that, **shims** replace statically linked CRT/Win32 routines (`memcpy`, `CreateFileA`, the heap group)
  at manifest-given addresses, 69 shims in seven groups [docs shims.md]. That is a second, opt-in HLE boundary inside
  the game image, like the reference's SDK-boundary choice but per title.
- **PSXRecomp**: the opposite. The **recompiled BIOS is the kernel** (LLE) and "the correctness oracle"; an optional HLE
  tier skips boot and services a few calls, falling through to the recompiled BIOS for everything else; the plan is
  decided in one tested function `psx_bios_hle_plan()` [docs ARCHITECTURE.md]. Two BIOS backends link at once.
- **GB Recompiled**: no OS. Not applicable.

## GPU and shaders

- **ReXGlue**: Xenia's Xenos implementation: command processor reading PM4 packets from the guest ring buffer
  (`src/gpu/xenos/command_processor.cpp:704` `ExecutePacketType3`), D3D12 / Vulkan / null drivers as loadable modules,
  Xenos microcode to DXBC and SPIR-V translators (`src/gpu/xenos/pipeline/shader/`) [code, docs devices/graphics.md].
  This is the reference's "command-stream replay + shader recompiler" pattern, inherited from an emulator.
- **PSXRecomp**: GP0/GP1 FIFO state machine (`runtime/src/gpu.c:74`) behind one interface with software, OpenGL
  (default) and experimental Vulkan renderers; no guest shaders exist [code, docs].
- **GB Recompiled**: PPU emulation (`runtime/src/ppu.c`) [code].

## Hooks, patches, mods

- **ReXGlue**: three kinds [docs hooks.md]. Function hooks replace the weak `name`; `__imp__name` stays the original; hooks
  must be in an OBJECT library or the linker never pulls them in. `REX_HOOK` marshals host-typed arguments from
  `r3..r10`/`f1..f13`/stack. Detours call `original`. **Mid-function hooks** are written in C++
  (`REX_MIDASM_HOOK` + `REX_MIDASM_AT(name, addr, before|after, regs...)`) and codegen **lexes the hook sources** to
  find them (`src/codegen/hook_scan.cpp:484-534`) and splices calls into generated code; a macro inside a preprocessor
  conditional is an error [code]. Manifest `[[midasm_hook]]` is the TOML alternative (`config.h:31-48,218`).
- **PSXRecomp**: `[[recompiler.patch]]` replaces one 32-bit word **with an `expected` value**; generation fails if the word
  differs, catching a wrong disc revision; "The framework does not contain title IDs or title-specific addresses"
  [docs config_schema.md:214-265]. Native function replacements via a bounded registry of 64 addresses
  (`runtime/src/func_override.c:32,109`) [code]; mod packages, widescreen cull-site tables [docs].
- **GB Recompiled**: native patch manifests bind `pre` / `replace` / `post` C functions to a stable function id
  `gbfn:v1:BBBB:AAAA` (bank:address) and must name the ROM's SHA-256 and size; mismatch is an error
  (`recompiler/src/native_patch.cpp:382,657-675`) [code]. A "source ABI" compiled into the project, not plugins [docs].

## Build, caching

- **ReXGlue**: `codegen.stamp` = hash of **content, not mtime** of SDK version, templates, limits, hooks, XEX, manifest
  and includes (`src/codegen/output_stamp.cpp:71`) [code]; stable function-to-file placement in
  `codegen.partition.json`; only changed files rewritten [docs]. CMake reruns codegen from `codegen.d`.
- **PSXRecomp**: overlay DLL cache content-addressed and namespaced by compiler and target ABI (`gcc/<arch-abi>`, `tcc`);
  a bundled tcc toolchain so players need no compiler [docs ARCHITECTURE.md].
- **GB Recompiled**: the generated project embeds a copy of the runtime (`copy_runtime_snapshot`,
  `recompiler/src/main.cpp:333`) [code], so a project builds without the tool installed and is pinned to that runtime.

## Testing and verification

- **ReXGlue**: 190 per-instruction assembly tests (`tests/ppc/asm/instr_*.s`) with `#_ REGISTER_IN` / `REGISTER_OUT`
  annotations, recompiled by the real pipeline (`tests/ppc/CMakeLists.txt:13-25`) [code]; unit tests per subsystem.
  No emulator differential [inferred from tree].
- **PSXRecomp**: Beetle PSX as a separate-process oracle speaking the same TCP JSON debug protocol (ports 4370/4380);
  a co-sim build locksteps compiled code against the interpreter [docs ARCHITECTURE.md].
- **GB Recompiled**: differential mode runs generated code against the in-tree interpreter and compares state regions
  (`runtime/src/differential.c:304`) [code]; the README warns both share devices, so it "is not an independent
  hardware oracle"; SameBoy and external test ROMs cover that [docs].

## Distribution and legal model

- **ReXGlue**: the developer builds a title project; generated files need not be committed; game files are supplied
  at run time via `--title.game_root` [docs]. Ports are separate repos.
- **PSXRecomp**: title repos **commit the generated C** and CI ships a compiled bundle; players supply their disc,
  verified per game [docs GAME_PROJECT_SETUP.md]. That distributes translated game code, unlike the reference's
  build-on-user-machine model.
- **GB Recompiled**: no ROMs; the Crystal port verifies the exact ROM before any ROM-derived output is written [docs].

## 4. What is unique here (and what a framework must provide)

1. **The game/framework boundary is data plus weak symbols.** All three keep title specifics out of the framework:
   ReXGlue's TOML manifest + hooks `.cpp`, PSXRecomp's `game.toml` + seeds ("the framework does not contain title IDs"),
   GB's patch manifest. Default behaviour lives in weak symbols that a game overrides at link time (ReXGlue
   functions, GB `gb_dispatch`). Why: a framework is only reusable if adding a game never edits it.
2. **One loader for tool and runtime** (ReXGlue `ToolApp::Open`). Why: discovery and execution can never disagree about
   layout, relocations or imports.
3. **Every patch names what it expects.** PSX `expected` word, GB ROM SHA-256, reference masked signatures. Why: with
   many games and revisions, a patch that silently applies to the wrong bytes is the common failure.
4. **Pick where to fail closed.** ReXGlue fails the build on unresolved branches and makes the user add a manifest
   line; PSX and GB fail to an interpreter at run time and log the miss for the next build. Consoles that stream or
   bank code (PS1, GB, NES) need the run-time path; consoles with a fixed image (360, Switch) can afford the build-time
   one.
5. **Content-validated native code for code that changes in RAM** (PSX byte-range CRC + page generations + candidate
   chains). Why: overlays reuse addresses; matching on content is the only correct key.
6. **The context struct is an ABI.** ReXGlue static-asserts offsets (`context.h:712`), PSX appends fields only because
   DLLs bake offsets. Why: once code is compiled separately (DLL modules, overlays, hooks), layout changes break it.

What a framework must provide, from all three: a context type and memory window shared by generated code and host;
a dispatcher for indirect targets with a defined miss path; an OS layer at a declared boundary (HLE exports, or LLE
BIOS); a GPU front end consuming the guest's command format behind a driver interface; a hook ABI with argument
marshalling; a project generator/CMake function; and a test harness that runs the real codegen.

## 5. Comparison with the reference recompiler

| Aspect | ReXGlue | PSXRecomp | GB Recompiled | Reference | Why they differ |
|---|---|---|---|---|---|
| Output | C++ text | C text | C via own IR | LLVM IR via own mid IR | C/C++ is portable and readable; the reference wanted precise IR edits and determinism |
| Discovery failure | build error, manifest fix | interpreter + log | interpreter + trace seeds | trap at address | static image vs streamed/banked code |
| Indirect calls | table in guest memory + global resolve | dispatch function, content guards | bank-resolving dispatch | per-site cache + global table | same idea; PSX/GB must check bytes or banks |
| OS | HLE kernel exports + optional CRT shims | LLE recompiled BIOS, HLE optional | none | HLE at SDK boundary | PS1 BIOS is small enough to recompile and becomes an oracle |
| Timing | none | cycle-accurate-ish | cycle counted | none | old consoles are timed by cycles |
| Hooks | weak symbols, C++-declared mid hooks lexed by codegen | word patches + replacement registry | hash-bound manifests | IR edits at signature sites | C output allows link-time replacement |
| Verification | asm instruction tests | Beetle oracle, co-sim | interpreter differential, SameBoy | Unicorn differential | each reuses the best emulator for its console |
| Game boundary | manifest + hooks lib | game.toml + submodule | manifest + source patches | two headers | all thin; the reference's is code, these are mostly data |

## 6. Pitfalls and lessons

- Hooks in a static library are silently ignored because the weak symbol already satisfies the linker
  [docs ReXGlue hooks.md].
- Mach-O has no overridable alias; ReXGlue needs a separate weak thunk, so `&name != &__imp__name` on macOS
  (`pch_h.inja:61-68`) [code].
- Host page size leaks into generated code (`REX_PHYS_HOST_OFFSET` on 16 KiB pages) [code, docs].
- `skip_lr`, `skip_msr` and fast vector math can change game behaviour [docs ReXGlue].
- PSX: delay slots that are also branch targets force emitting the slot at its own address [code]; deriving boot-skip
  from kernel-call HLE availability was a real bug ("fixed in 2026-07") [docs].
- PSX: a stale-static guard is needed even for direct `jal`s because RAM under a compiled function can be replaced [code].
- GB: trace seeding samples one PC per frame; high coverage numbers do not mean correct semantics [docs].
- GB: an in-tree interpreter used as oracle shares device code with the compiled path, so it misses shared bugs [docs].
- NES (jamulator): self-modifying code and code/data ambiguity made a pure AOT approach fail without a fallback [web].

## 7. Sources

- https://github.com/rexglue/rexglue-sdk (commit ebac1cf0); docs `docs/site/pages/{codegen,runtime,devices,reference}/*.md`;
  https://docs.rexglue.com ; files cited above.
- https://github.com/mstan/psxrecomp (commit 83709c69; redirects to RetroPortingToolKit/psxrecomp); `docs/ARCHITECTURE.md`,
  `docs/EXECUTION_MODEL.md`, `docs/config_schema.md`, `docs/GAME_PROJECT_SETUP.md`, `docs/MOD_FUNCTION_REPLACEMENTS.md`;
  https://1379.tech/i-built-a-ps1-static-recompiler-with-no-prior-experience-and-claude-code/ (not opened).
- https://github.com/arcanite24/gb-recompiled (commit 9150f87d); `README.md`, `GROUND_TRUTH_WORKFLOW.md`, `NATIVE_PATCHES.md`.
- Table entries verified via GitHub API (2026-11-27): hedge-dev/XenonRecomp, rexdex/recompiler, N64Recomp/N64Recomp,
  ran-j/PS2Recomp, ExpansionPak/DolRecomp, sp00nznet/gcrecomp, RetroPortingToolKit/snesrecomp, BlackLabelHQ/RecompOne,
  andrewrk/jamulator, Xenomega/NESgen, Cor3Duo/kirikae, valentderah/totk-pc-recomp.
- https://andrewkelley.me/post/jamulator.html ; https://rosenzweig.io/blog/solving-bit-magic.html ;
  https://gbatemp.net/posts/10875886/ ; https://www.notebookcheck.net/ReXGlue-SDK-debut-sparks-Xbox-360-to-PC-ports-for-Blue-Dragon-more.1231442.0.html
  (search snippets only, pages not opened).
