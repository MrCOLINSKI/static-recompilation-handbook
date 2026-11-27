# 19 - N64: Recompiled (N64Recomp + N64ModernRuntime + RT64 + Zelda64Recomp)

Repos (shallow clones read 2026-11-27, read only, nothing built):

| Repo | URL | HEAD read | Licence |
|---|---|---|---|
| N64Recomp (the recompiler) | https://github.com/N64Recomp/N64Recomp | 598ce20 | MIT |
| N64ModernRuntime (librecomp + ultramodern) | https://github.com/N64Recomp/N64ModernRuntime | e4342ae | GPL-3.0 |
| RT64 (renderer) | https://github.com/rt64/rt64 | d9817c6 | MIT |
| Zelda64Recomp (Majora's Mask port) | https://github.com/Zelda64Recomp/Zelda64Recomp | b65c482 | GPL-3.0 |

Paths below are relative to each repo; the repo is named first (`N64Recomp:`, `Runtime:`, `RT64:`, `Zelda:`).

## 1. Identity

- **What**: a static recompiler from N64 MIPS (VR4300, MIPS III, 64-bit registers, 32-bit addresses, big-endian) to
  **plain C**, plus a runtime that reimplements libultra (the N64 SDK OS) and the hardware around it, plus an HLE
  renderer. Author Mr-Wiseguy (Wiseguy); RT64 by Dario and contributors. **[docs]** N64Recomp README.
- **Guest**: N64: VR4300 CPU, libultra OS (threads, message queues, PI/SI/VI/AI managers), RCP = RSP (a MIPS core with a
  vector unit that runs microcode) + RDP (fixed-function rasteriser).
- **Host**: Windows, Linux, macOS on x86-64 and ARM64 (mod patching has both paths, Runtime:
  `librecomp/src/mods.cpp:570-590`). Graphics D3D12, Vulkan or Metal through RT64. **[code]**
- **Language**: recompiler C++20; output C, compiled by MSVC, GCC or Clang. **[docs]**
- **Users**: Zelda 64: Recompiled (Majora's Mask, NTSC-U 1.0 only, ROM SHA-1 checked), and others built on the same
  stack. Maturity: shipped, widely played, a large mod ecosystem. **[docs]** Zelda: `README.md`, `BUILDING.md:39`.
- **Inspiration**: IDO static recomp (decompals) and jamulator. **[docs]**

## 2. Pipeline at a glance

1. The user decompresses the ROM (Yaz0) for the build; the builder gets symbols from a decomp-derived symbol TOML or an
   ELF (Zelda: `us.rev1.toml:9`, `BUILDING.md:38-46`).
2. `N64Recomp us.rev1.toml`: reads sections, functions, relocations; per function: decode with rabbitizer, find jump
   tables, emit one C function; emit `funcs.h`, `lookup.cpp` and `recomp_overlays.inl` (section table with function and
   relocation lists).
3. `RSPRecomp aspMain.us.rev1.toml`: the audio microcode becomes one C++ function (Zelda: `aspMain.us.rev1.toml`).
4. Game patches (C written against the decomp's headers) are compiled by clang for **MIPS**, linked into `patches.elf`,
   and recompiled by N64Recomp in single-file mode (Zelda: `patches.toml`, `patches/Makefile:6-10`).
5. CMake compiles all of the generated C into the native executable together with librecomp, ultramodern, RT64 and the UI.
6. At run time the user picks their own ROM; the runtime checks its byte order and hash, reserves a 4 GB window, loads
   the boot segment, registers overlays, loads mods (live-recompiled with sljit), and runs the recompiled entry point.
7. Graphics tasks go to RT64, which interprets the display lists (HLE of F3DEX2); audio tasks run the recompiled RSP
   microcode.

## Loading (formats, relocation, overlays)

- **Input formats**: an ELF (`elf_path`) or a symbol TOML (`symbols_file_path`) together with the raw ROM
  (N64Recomp: `src/main.cpp:347-441`, `src/config.cpp:548` `Context::from_symbol_file`). Majora's Mask uses the TOML
  form. **[code]**
- **ROM byte order**: `.z64`, `.v64` and `.n64` dumps are told apart by their first bytes and normalised by XOR-swapping
  indices (Runtime: `librecomp/src/recomp.cpp:327-358`), then hash-checked (`:393`). **[code]**
- **Sections** carry `rom_addr`, `ram_addr`, `size`, `relocatable`, `got_ram_addr` (N64Recomp:
  `include/recompiler/context.h:96-111`). Relocatable sections are listed in a text file (`relocatable_sections_path`,
  Zelda `overlays.us.rev1.txt`) and their `.rel*` sections are read (`src/elf.cpp:296-316`). **[code]**
- **Relocation pairing**: HI16 relocations are buffered until their LO16 arrives (the System V MIPS rule); consecutive
  HI16s must name the same symbol, and orphan LO16s reuse the last HI16 (N64Recomp: `src/elf.cpp:470-545`).
  R_MIPS_32 to a reference symbol patches the ROM word in place (`:547-558`). **[code]**
- **Overlays (the N64-specific problem)**: Majora's Mask loads actor and scene code at run time into heap addresses
  that change from run to run, and several overlays share a link address. The recompiler does **not** relocate code at
  run time. Instead:
  1. Every `lui`/`addiu`/load/store immediate with a relocation into a relocatable section is emitted as
     `RELOC_HI16(section_index, offset)` / `RELOC_LO16(...)` (N64Recomp: `src/cgenerator.cpp:109-124`), which reads a
     run-time table `section_addresses[]` (`include/recomp.h:453-465`). The hardware's `HI16` carry (`+((x>>15)&1)`) is
     reproduced at `recomp.h:458-459`. **[code]**
  2. The generator emits `recomp_overlays.inl` with one `SectionTableEntry` per section, its `FuncEntry{func, offset,
     rom_size}` list and `RelocEntry` list (N64Recomp: `src/main.cpp:915-1050`). **[code]**
  3. The game's overlay loader is patched to tell the runtime: `Overlay_Load` calls `recomp_load_overlays(vromStart,
     allocatedRamAddr, size)` before its own DMA and `Overlay_Relocate` (Zelda: `patches/required_patches.c:55-77`).
     The runtime binary-searches the section table by ROM address, enters `ram + func.offset -> native func` into
     `func_map`, and writes the loaded address into `section_addresses[section.index]` (Runtime:
     `librecomp/src/overlays.cpp:157-209`). Unloading erases those map entries and resets the address (`:245-276`).
     **[code]**
  4. The game's own (lifted) relocator still patches the **data** copy in RDRAM, so data pointers in the overlay are
     correct; the **code** words in RDRAM are never run, so the C code gets its addresses from `section_addresses`
     instead. **[inferred]** from the two paths above.
- **Boot**: `init` registers overlays, enters the first 1 MB (ROM 0x1000) at the entry point and DMAs it (Runtime:
  `librecomp/src/recomp.cpp:494-505`).

Difference from the reference: the reference lays out NSO modules once and binds imports statically. Here, code
placement is a **run-time fact** that the generated code consults through a per-section base table.

## Code discovery (functions, jump tables, indirect calls)

- **Functions come from symbols**, not from scanning the ROM: every `STT_FUNC` symbol with its size becomes a
  `Function{vram, rom, words, name, section_index}` (N64Recomp: `src/elf.cpp:97-135`, struct at
  `context.h:25-39`). Local symbols get `_ROMADDR` suffixes so names stay unique (`elf.cpp:127-130`). Missing sizes can be
  given with `manual_funcs` / `function_sizes` in the config. **[code]**
- **Statics found by `jal`**: a `jal` into the current section that hits no known function makes a `static_<sec>_<vram>`
  function (`src/recompilation.cpp:24-102`, `:319-324`). After the pass each static is sized up to the next known
  function or static, and recompiled (`src/main.cpp:803-889`). This is the only discovery that does not come from
  symbols. **[code]**
- **`jal` resolution**: same section first; otherwise a unique non-relocatable match; several candidates (overlays that
  share a VRAM) -> `LOOKUP_FUNC(addr)` at run time (`recompilation.cpp:42-98`, `:325-334`). **[code]**
- **Jump tables**: a linear scan per function, not CFG-based (the comment says so at `src/analysis.cpp:283`). The scan
  tracks `lui`, `addiu`, `addu` with an addend, `lw`, plus spills to the stack (`sw`/`lw` at `$sp`), and the PIC form
  through `$gp`/GOT (`analysis.cpp:13-271`). At `jr rX` with a "loaded from lui+lo16+addend" state, it records a
  `JumpTable` (`:226-258`). Table size: entries are read until a word falls outside the function, capped at the next
  table's address (`:312-351`). **[code]**
- **Emission trick**: the table's `lw` is rewritten as `addiu`, so the register holds the *entry address* rather than its
  value, and the `switch` is on the saved addend (`jr_addend_XXXXXXXX >> 2`) with `case i: goto L_target`
  (`recompilation.cpp:147-158`, `cgenerator.cpp:441-477`). Out-of-range values call `switch_error`. **[code]**
- **Indirect calls**: `jalr` -> `LOOKUP_FUNC(ctx->rN)(rdram, ctx)`; `jr` that is not `$ra` and not a table -> an indirect
  tail call (`recompilation.cpp:486-494`, `:562-566`). `get_function` is a `std::unordered_map<int32_t, recomp_func_t*>`
  lookup that aborts on a miss (Runtime: `librecomp/src/overlays.cpp:368-376`). **[code]**
- **Tail calls**: `j`/`b` to a known function start -> call then `return` (`recompilation.cpp:495-531`, `:365-381`).
  `j` to itself -> `pause_self` (an idle loop) (`:499-501`). **[code]**

Difference: the reference discovers 294k functions from the image (recursive descent plus unwind tables) and solves
jump tables by symbolic execution. N64Recomp leans on the decomp community's symbol maps, which makes discovery a lookup
and puts correctness in the symbol file.

## Decoding and semantics (delay slots, endianness, registers, FPU)

- **Decoder**: rabbitizer (decompals). Words are byteswapped from the big-endian ROM as they are decoded
  (`recompilation.cpp:796`). Semantics are a **data table**: `unary_ops`, `binary_ops`, `conditional_branch_ops`,
  `store_ops` keyed by instruction id (N64Recomp: `src/operations.cpp:4-190`). **[code]**
- **Delay slots, by duplication**: for a branch, `process_instruction` emits `if (cond) {`, then **re-enters itself on
  instruction i+1** (the delay slot) inside the braces, then `goto L_target; }` (`recompilation.cpp:215-229`,
  `:365-399`, `:715-739`). The main loop then emits the delay-slot instruction again in the fall-through path. Calls do
  the same: delay slot first, then the call (`:340-360`). Returns: delay slot, then `return;` (`:238-246`).
  **Branch-likely** (`beql` and so on, which skip the delay slot when not taken): after the branch, the main loop
  emits `goto skip_N;` before the delay slot's fall-through copy and `skip_N:` after it (`:843-875`). **[code]**
- **Registers**: 32 x `uint64_t` GPRs; 32-bit ops are `ADD32(a,b) = (gpr)(int32_t)(a+b)`, i.e. sign-extended like MIPS
  III (`include/recomp.h:84-93`). `r0` is emitted as the literal `0` (`cgenerator.cpp:81-86`). `HI`/`LO` are **function
  locals** (`uint64_t hi, lo, result`), as is the FP condition flag `c1cs` (`cgenerator.cpp:395-403`). That is a
  deliberate bet that they never cross a call. **[code]**
- **Big-endian memory on a little-endian host**: RDRAM is stored as **little-endian 32-bit words**, the same layout
  N64 emulators use. Word access is native; halfwords XOR the address with 2, bytes with 3: `MEM_H` uses `^ 2`,
  `MEM_B` uses `^ 3` (`recomp.h:95-108`). 64-bit values are two word accesses with the high word at the lower address
  (`SD`/`LD`, `:110-124`). Unaligned `lwl/lwr/swl/swr/ldl/ldr/sdl/sdr` are helper functions over aligned words
  (`:126-262`). So no per-access bswap is ever needed, and RT64 (built for emulator plugins) can read the same RDRAM.
  **[code]** + **[inferred]** (the reason).
- **Host structs over guest memory** are declared with fields **pairwise reversed** inside each word, e.g.
  `uint16_t flags; uint16_t state; // swapped to reflect rdram byteswapping` (Runtime:
  `ultramodern/include/ultramodern/ultra64.h:97-108`). **[code]**
- **COP0**: only Status (`mfc0/mtc0` of the FR bit) is supported; anything else fails recompilation
  (`recompilation.cpp:423-451`). `syscall` calls the handler and returns; `break` calls `do_break`, which aborts
  (`:569-579`). An unknown opcode **fails the function**: "Unhandled instruction" (`:754-757`), not a trap. **[code]**

## IR and passes

There is **no IR**. Each instruction becomes one or a few C statements as it is visited ("very literal in order to keep
complexity low", README). The C compiler is the optimiser: register-to-local promotion, dead stores, constant folding.
There is, however, a **generator interface** (`include/recompiler/generator.h:28-109`) with two back ends: `CGenerator`
(text) and `LiveGenerator` (sljit machine code for mods, `LiveRecomp/live_generator.cpp`). Both are driven by the same
templated `recompile_function_impl` (`recompilation.cpp:768-895`). **[code]**

Difference: the reference insists on its own SSA mid-IR because patching C text was fragile. N64Recomp avoids text
patching by doing all changes at the **function** boundary (replacement by symbol, hooks at entry or return), so no
instruction-level IR edits are ever needed.

## Code generation and ABI

- **Signature**: `void f(uint8_t* rdram, recomp_context* ctx)` (`recomp.h:443`); emitted as
  `RECOMP_FUNC void name(uint8_t* rdram, recomp_context* ctx) {` (`cgenerator.cpp:395-403`). **[code]**
- **Context**: `recomp_context { gpr r0..r31; fpr f0..f31; uint64_t hi, lo; uint32_t* f_odd; uint32_t status_reg;
  uint8_t mips3_float_mode; }`, where `fpr` is a union of `double`, a pair of floats, a pair of u32s and a u64
  (`recomp.h:401-427`). **[code]**
- **Calls are native C calls**: `jal` -> `name(rdram, ctx);`; the MIPS return address is never modelled, and `jr $ra` ->
  `return;`. Arguments and results travel in `ctx->r4..r7`, `ctx->r2`, `f12/f14`, and stack args at `MEM_W(0x10, r29)`.
  The guest stack lives in RDRAM, driven by the lifted `addiu $sp` code. So guest call depth equals host call depth.
  **[code]**
- **`RECOMP_FUNC` disables inter-procedural optimisation** (`noipa` on GCC; `weak, noinline` on Clang;
  `__declspec(noinline)` on MSVC) (`recomp.h:10-36`). Reason given: many functions per file "without breaking
  interposition". In practice every recompiled function stays a real, separately patchable symbol, which the mod loader
  needs. **[code]** + **[inferred]**.
- **Output layout**: one `.c` per function by default, or `functions_per_output_file`, or `single_file_output`
  (`src/main.cpp:639-795`). **[code]**
- **Host-side wrappers**: reimplemented OS functions are `name_recomp(rdram, ctx)` and unpack registers, e.g.
  `osCreateThread_recomp` reads a4/a5 from `MEM_W(0x10/0x14, ctx->r29)` (Runtime:
  `librecomp/src/ultra_translation.cpp:14-17`). Typed helpers `_arg<i, T>` (`librecomp/include/librecomp/helpers.hpp:10-57`)
  turn guest pointers into host pointers and statically reject 64-bit or float args in unsupported slots. **[code]**

## Runtime and guest model

- **Memory window**: reserve **4 GB** `PAGE_NOACCESS`, commit **512 MB** read/write (Runtime:
  `librecomp/include/librecomp/addresses.hpp:9-12`, `src/recomp.cpp:934-959`). (The comment there says "512GB"; the
  constant is 512 MiB.) **[code]**
- **Address translation is one subtraction**: `rdram + (addr - 0xFFFFFFFF80000000)` (`recomp.h:95-96`). Guest
  addresses sit sign-extended in 64-bit GPRs, so KSEG0 `0x80000000` maps to offset 0. KSEG1 (`0xA0...`) would land at
  +512 MB inside the reserved, inaccessible part and fault. Zelda therefore **patches the one instruction** that builds a
  KSEG1 address: "This saves the recompiler from needing to handle checking for kseg1 addresses on every memory
  operation" (Zelda: `us.rev1.toml:28-33`). No TLB: `osMapTLB` is ignored, and TLB-mapped code is "planned" (README).
  **[code]**/**[docs]**
- **Extended RAM**: guest RAM is 8 MB, but the runtime puts PI handles at 0x80800000, patch data at 0x80801000, and mods
  and the mod heap at 0x81000000+ (`addresses.hpp:14-20`). Patches and mods get memory the game never sees. **[code]**
- **Pointers in host code**: `TO_PTR(type, v) = (type*)&rdram[(uint64_t)v - 0xFFFFFFFF80000000]` and `PTR(x) = int32_t`
  (`ultra64.h:37-45`). **[code]**
- **Threads = host threads, one at a time**: `osCreateThread` spawns a `std::thread` that waits on a semaphore
  (`ultramodern/src/threads.cpp:251-271`). `osStartThread` queues it by priority, and `run_next_thread_and_wait` signals
  the next thread and blocks the current one (`:167-187`, `:234-249`). This reproduces the N64's single-core,
  priority-preemptive libultra scheduler cooperatively: switches happen only at OS calls. The host pointer
  `UltraThreadContext*` is stored *inside* the guest `OSThread` (`ultra64.h:106`). Each thread gets its own
  `recomp_context` (`recomp.cpp:476-492`). **[code]**
- **Atomics**: none needed (one guest thread runs at a time, and the guest has no LL/SC use in practice). **[inferred]**
- **Hardware events**: a VI thread ticks at 60 Hz x speed multiplier (`ultramodern/src/events.cpp:187-215`); PI DMA
  is a byte copy through `MEM_B` from the byteswapped ROM, after which the completion message is queued at once
  (`librecomp/src/pi.cpp:64-75`, `:275-278`). **[code]**

## Floating point

- Single and double map to host `float`/`double`. Rounding mode: `ctc1 $31` -> `fesetround` (`recomp.h:264-306`), with
  per-compiler `FENV_ACCESS` / `rounding-math` so the C compiler does not constant-fold under the wrong mode
  (`recomp.h:15-33`). `cvt.w.*` uses `lrint` (mode-aware), while `trunc.*` uses C casts (`:350-394`). **[code]**
- **FR bit (MIPS II vs MIPS III register pairs)**: with FR=0 an odd single register is the upper half of the even
  double. `f_odd` points at `f0.u32h` (FR=0) or `f1.u32l` (FR=1), and odd accesses are `ctx->f_odd[(idx-1)*2]`
  (N64Recomp: `cgenerator.cpp:96-103`; Runtime: `recomp.cpp:421-454`). `CHECK_FR` asserts that odd registers are used
  only in MIPS III mode (`recomp.h:429-431`). **[code]**
- **NaN**: `NAN_CHECK` asserts operands are not NaN in debug builds (`recomp.h:396-397`). There is no model of N64
  NaN encodings, denormal flushing or exceptions, unlike the reference's explicit float model. **[code]**

## OS / HLE

- **Boundary = libultra by name.** N64Recomp ships fixed lists: `reimplemented_funcs` (osInitialize, VI/AI/PI/SI/
  controller/EEPROM, thread and message-queue calls, ...), and `ignored_funcs` (cache ops, TLB, low-level `__os*`
  internals that would touch hardware) (N64Recomp: `src/symbol_lists.cpp:3-142`, `:143-563`). Reimplemented functions
  become calls to `name_recomp`; ignored ones are not emitted. **[code]**
- **ultramodern** reimplements libultra semantics on the host: threads, message queues (`mesgqueue.cpp`), timers, VI,
  controller input via SDL, audio. **librecomp** adds the recompiler-specific glue: PI/DMA, saves (EEPROM, SRAM,
  flash), overlays, mods, RSP. **[code]**
- **RSP tasks**: `submit_rsp_task` routes `M_GFXTASK` to the renderer action queue and everything else to an SP task
  thread (`ultramodern/src/events.cpp:565-576`). That thread copies the `OSTask` into fake DMEM at 0xFC0, DMAs the
  ucode data, and calls a **statically recompiled RSP microcode function** (Runtime: `librecomp/src/rsp.cpp:36-62`).
  **[code]**
- **RSPRecomp** recompiles a whole microcode (`aspMain`: text at 0x04001000, size 0x1000) into one function. `jal` stores
  the return PC and `goto`s; `jr` goes to `do_indirect_jump`, a `switch` over every return-after-link address plus the
  `extra_indirect_branch_targets` listed in the TOML (N64Recomp: `RSPRecomp/src/rsp_recomp.cpp:187-198`, `:486-500`,
  `:576-593`; Zelda: `aspMain.us.rev1.toml`). Vector ops run against an `rsp.vpu` register file (`rsp_vu.hpp`).
  **[code]**

## GPU and shaders

- RT64 is an **HLE display-list interpreter**. The runtime calls `send_dl(task)` ->
  `app->processDisplayLists(RDRAM, data_ptr & 0x3FFFFFF, ...)` (Zelda: `src/main/rt64_render_context.cpp:321-325`). RT64
  is driven through an emulator-plugin-style core struct (`appCore.RDRAM`, `DMEM`, `MI_INTR_REG`, `:205-227`), so the
  port pretends to be an emulator. **[code]**
- **Microcode detection by hash**: RT64 hashes the ucode text and data segments in RDRAM with XXH3 and matches them
  against a table of known GBIs (F3D, F3DEX, F3DEX2 variants and their flags) (RT64: `src/gbi/rt64_gbi.cpp:95-170`,
  `:396-450`). **[code]**
- **Dispatch**: an opcode-indexed table `hleGBI->map[w0 >> 24]`, plus an "extended opcode" escape for RT64's own
  commands (RT64: `src/hle/rt64_interpreter.cpp:156-199`). The F3DEX2 setup fills the map (G_VTX, G_TRI1/2, G_MTX,
  G_DL, ...) (`src/gbi/rt64_gbi_f3dex2.cpp:164-210`). **[code]**
- **Deferred everything**: draws are logged per frame; RDP memory operations are deferred to sync points; RSP vertex
  transforms run in a compute shader (`RSPProcessCS.hlsl` and others); textures are decoded in a compute shader
  (RT64 README "Architecture"). **[docs]**
- **No guest shader recompilation**: there are no guest shaders. The RDP colour combiner and blender state becomes a
  `ShaderDescription`. An **ubershader** covers every state at once while specialised pipelines compile on idle-priority
  threads, keyed by `desc.hash()` (RT64: `src/render/rt64_raster_shader_cache.cpp:33-67`, `:114-170`). **[code]**
- **Extended GBI for enhancements**: opcode 0x64 commands such as `gEXMatrixGroup` tag transforms with ids so RT64 can
  interpolate frames (high frame rate) and fix widescreen (RT64: `include/rt64_extended_gbi.h:24-43`). Zelda's patches
  insert them into the game's display lists (Zelda: `patches/actor_transform_tagging.c:238-251`). **[code]**

## Hooks, patches, mods

Three layers, all at **function granularity**:

1. **Recompile-time config** (TOML): `stubs`, `ignored`, single-instruction `[[patches.instruction]]` (replace one word
   at a VRAM), text `[[patches.hook]]` inserted before instruction N (`func.function_hooks`, emitted at
   `recompilation.cpp:129-135`, `:788-791`) (N64Recomp: `src/config.cpp:61-204`; Zelda: `us.rev1.toml:13-64`). **[code]**
2. **Base patches** (Zelda's own changes): C against decomp headers, marked `RECOMP_PATCH`
   (`__attribute__((section(".recomp_patch")))`, Zelda: `patches/patches.h:4-5`), built with
   `clang -target mips -mips2` (`patches/Makefile:6-10`) and recompiled in single-file mode with reference symbols.
   They override originals at **link time**: the linker takes the first definition it sees, so patches linked first
   win (README "Single File Output Mode"). Calls from patches to the host use `DECLARE_FUNC`, which on MIPS has the
   recomp signature (`patches/patch_helpers.h:17-21`). **[code]**/**[docs]**
3. **Run-time mods** (`.nrm` zip: manifest, symbol file, MIPS binary): the MIPS code is **live-recompiled at load** by
   the same front end with `LiveGenerator` (sljit) (Runtime: `librecomp/src/mods.cpp:479-515`). A replacement overwrites
   the native function's first bytes with `movabs rax, imm64; jmp rax` (x86-64) or `ldr x2, #8; br x2` (ARM64)
   (`mods.cpp:558-593`); this only works because `RECOMP_FUNC` keeps every function out of line. **Hooks**
   (`RECOMP_HOOK`, `RECOMP_HOOK_RETURN`): the hooked *vanilla* functions are **regenerated from the ROM** with the live
   recompiler, with `run_hook(index)` calls inserted at entry or return (N64Recomp: `LiveRecomp/live_generator.cpp:1313-1321`,
   `:1670-1678`), then patched over the originals (`mods.cpp:2026-2073`). Exports, imports, events and callbacks are
   relocation targets in special sections (`.recomp_export`, `.recomp_import.*`, `.recomp_event`, `.recomp_callback.*`)
   (`context.h:83-90`). Events are emitted as `recomp_trigger_event(rdram, ctx, base_event_index + i)`
   (`cgenerator.cpp:557-558`). `.offline.nrm` mods load a prebuilt DLL instead, with no hooks allowed
   (`mods.cpp:2376-2392`). **[code]** Conflict rules (two replacements of one function are incompatible; hooks stack) are
   documented in the modding docs. **[docs]**

## Self-modifying and relocatable code

- **Relocatable code**: handled as described under Loading (per-section base table + `RELOC_HI16/LO16`). **[code]**
- **Self-modifying code / code in RAM**: not supported in general. Code is fixed at recompile time; `osInvalICache` is in
  the ignored list (`symbol_lists.cpp:122`, `:411`), so writes to code in RAM have no effect on what runs. Code a game
  generates at run time would have to be found and recompiled ahead of time, or patched out. The ROM-copied code in RDRAM
  is simply dead data. **[code]** + **[inferred]**

## Build, caching

CMake globs `RecompiledFuncs/*.c` into a static library built with `-fno-strict-aliasing` (Zelda: `CMakeLists.txt:68-88`).
The patches ELF is rebuilt and recompiled by a custom command (`:129-142`). There are no content keys: incremental builds
come from the C build system's per-file timestamps (hence one function per file). Patch iteration skips rerunning the
main recompile entirely (single-file mode). **[code]**/**[docs]**

## Testing and verification

`LiveRecomp/live_recompiler_test.cpp` runs test binaries through the live recompiler and **byte-compares an RDRAM region
against expected data** stored in the test file (`:85-101`, `:279-287`). CI builds on Windows, Linux and macOS
(`.github/workflows`). No instruction-level differential tests against an emulator were found; in practice the C
output is compared against emulators by playing. **[code]**; the last point **[inferred]**.

## Distribution and legal model

Releases ship the **compiled native executable with no game assets**. The user supplies the exact ROM at first run; it
is byte-order-normalised, hash-checked and stored (`recomp.cpp:360-411`), and assets (and DMA data) come from it at run
time, Yaz0-decompressed (Zelda: `src/game/rom_decompression.cpp:13`). Building from source needs a decompressed ROM
(`BUILDING.md`). Note the difference: the shipped binary *is* translated game code. The reference ships a builder and
translates on the user's machine. **[code]**/**[docs]**

## 4. What is unique here (ideas worth stealing)

1. **Word-swapped RAM + `^3`/`^2` addressing**: big-endian semantics with zero per-access byteswaps for words, and the
   layout every N64 emulator plugin (RT64) already expects. Any 32-bit big-endian guest with mostly word access can
   do this.
2. **Overlays without run-time relocation of code**: relocatable immediates become `RELOC_HI16(section, off)` against
   a run-time `section_addresses[]`, plus a `vram -> func` map updated by a one-line patch to the game's overlay
   loader. Code at shared, moving addresses is handled with no JIT and no per-access cost.
3. **Delay slots by duplication inside the branch**: no "delay-slot pending" state at run time. Branch-likely becomes a
   `goto skip_N` around the fall-through copy.
4. **Function-boundary patching with out-of-line guarantees**: `RECOMP_FUNC` (no IPO) makes every function a stable
   patch point, so mods replace functions by overwriting 12 bytes. Hooks regenerate only the hooked functions with a
   JIT that shares the AOT front end.
5. **Mods in the guest ISA**: mods are compiled to MIPS against the decomp headers, so one mod binary works on every
   host and can call game code natively. Live recompilation turns them into host code at load.
6. **HLE by symbol name lists**: discovery from decomp symbols makes "replace libultra" a set lookup on names.

## 5. Comparison with the reference recompiler

| Aspect | N64Recomp | Reference | Why they differ |
|---|---|---|---|
| Input | ROM + symbol TOML/ELF from decomp | NSP/NSO image only | N64 decomps exist and give exact symbols; Switch 2 binaries are stripped |
| Discovery | symbols + `jal`-created statics | recursive descent, unwind tables, 294k funcs | symbols are trusted, so no need to find functions |
| Jump tables | linear lui/addiu/addu/lw pattern scan | symbolic execution | MIPS compiler idioms are few and fixed |
| IR | none: instruction -> C text; generator interface | own SSA mid-IR -> LLVM IR | changes happen at function granularity, so no IR edits are needed |
| Codegen | C for any compiler; `noipa` functions | LLVM IR, musttail | portability; patchable functions |
| ABI | `void f(uint8_t* rdram, recomp_context*)`, native call/return | `void f(Ctx*)` + musttail, lookup caches | MIPS has a real link register; C call = `jal` |
| Delay slots | duplicated into the branch body | n/a (AArch64 has none) | MIPS ISA |
| Endianness | word-swapped RAM, `^3`/`^2` | little-endian guest = host | VR4300 is big-endian |
| Memory | 4 GB reserved, 512 MB RW, `addr - 0xFFFFFFFF80000000` | guest window + page marks | 32-bit sign-extended KSEG0 addresses |
| Relocatable code | per-section base table + overlay patch | static NSO layout | N64 overlays move at run time |
| Indirect calls | `unordered_map` `get_function` | per-site caches + global table | far fewer, cooler indirect calls |
| Threads | host thread per OSThread, one runs at a time | virtual cores, parallel | single-core guest |
| FP | host float + fesetround, FR-bit odd regs | explicit float model, slow paths | VR4300 FP is close to IEEE host FP |
| OS HLE | libultra by name (ultramodern) | `nn::` SDK boundary | same idea, different SDK |
| GPU | HLE display lists (RT64), ubershader + async specialisation | NVN command record/replay + shader recompiler | the N64 has no programmable shaders; the RSP microcode defines the "API" |
| Co-processor code | RSP microcode statically recompiled (audio) | not applicable | the RSP is a second MIPS core |
| Mods | MIPS mods, live-recompiled; entry patch + hooks | hook sites as IR edits | community mods at run time |
| Testing | RDRAM output compare for the live recompiler | Unicorn differential, per instruction | - |
| Distribution | prebuilt exe, user ROM at run time | builder on the user's machine | different legal choices |

## 6. Pitfalls and lessons

- **KSEG1 and odd address spaces**: one translation formula covers KSEG0 only; uncached-address code must be patched
  (Zelda `us.rev1.toml:28-33`). Hardware-poking functions are stubbed (`RcpUtils_*`, `CIC6105_Init`).
- **Compiler idioms matter**: the README warns that modern MIPS GCC "may trip up the recompiler" because of its
  optimisations. The jump-table scan is linear and ignores control flow (`analysis.cpp:283`). Table size is guessed
  ("TODO this assumes that the jump table is in the same section", `:323`).
- **HI/LO and the FP condition are function locals**: correct only if no compiler keeps them live across a call
  (`cgenerator.cpp:398-401`).
- **Hard failures, not traps**: an unsupported instruction, an unknown COP0 register or a `jalr` with a non-`$ra` link
  aborts recompilation of that function (`recompilation.cpp:433-447`, `:488-491`, `:754-757`). A `get_function` miss
  calls `exit` (`overlays.cpp:368-376`).
- **Partial overlay unload is fatal** (`overlays.cpp:252-259`). Ambiguous `jal` across relocatable sections falls back to
  a lookup, and the code warns that cross-relocatable-section jumps would need relocation (`recompilation.cpp:330-333`).
- **Endianness leaks into host structs**: every libultra struct the runtime touches must have its sub-word fields
  reversed by hand (`ultra64.h:102`, `:158`, `:175`), and `TODO: funky endianness` remains for byte arrays (`:224`).
- **Function-level patching needs non-inlined functions**; this is why `RECOMP_FUNC` differs per compiler
  (`recomp.h:10-36`).
- **RSP indirect jumps** need manually listed targets (`extra_indirect_branch_targets`) or they hit
  `UnhandledJumpTarget`.
- **Stale docs**: the README still calls TOML hooks "currently unimplemented" though `function_hooks` are emitted.

## 7. Sources

- https://github.com/N64Recomp/N64Recomp: `README.md`; `include/recomp.h`; `include/recompiler/context.h`,
  `generator.h`, `live_recompiler.h`, `operations.h`; `src/recompilation.cpp`, `analysis.cpp`, `cgenerator.cpp`,
  `elf.cpp`, `main.cpp`, `config.cpp`, `operations.cpp`, `symbol_lists.cpp`; `RSPRecomp/src/rsp_recomp.cpp`;
  `LiveRecomp/live_generator.cpp`, `live_recompiler_test.cpp`; `LICENSE`.
- https://github.com/N64Recomp/N64ModernRuntime: `librecomp/src/overlays.cpp`, `recomp.cpp`, `pi.cpp`, `rsp.cpp`,
  `mods.cpp`, `ultra_translation.cpp`; `librecomp/include/librecomp/addresses.hpp`, `helpers.hpp`, `rsp.hpp`;
  `ultramodern/src/threads.cpp`, `events.cpp`; `ultramodern/include/ultramodern/ultra64.h`; `COPYING`.
- https://github.com/rt64/rt64: `README.md`; `src/hle/rt64_interpreter.cpp`; `src/gbi/rt64_gbi.cpp`,
  `rt64_gbi_f3dex2.cpp`, `rt64_gbi_extended.cpp`; `src/render/rt64_raster_shader_cache.cpp`;
  `include/rt64_extended_gbi.h`; `LICENSE`.
- https://github.com/Zelda64Recomp/Zelda64Recomp: `README.md`, `BUILDING.md`, `us.rev1.toml`, `patches.toml`,
  `aspMain.us.rev1.toml`, `CMakeLists.txt`, `patches/Makefile`, `patches/patches.h`, `patches/patch_helpers.h`,
  `patches/required_patches.c`, `patches/misc_funcs.h`, `patches/actor_transform_tagging.c`,
  `src/game/recomp_api.cpp`, `src/game/rom_decompression.cpp`, `src/main/rt64_render_context.cpp`; `COPYING`.
- Modding documentation: https://hackmd.io/fMDiGEJ9TBSjomuZZOgzNg (`.nrm` format, hooks vs patches, conflict rules).
