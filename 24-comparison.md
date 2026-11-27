# Comparing static recompilers: what recurs, what differs, and how to choose

Synthesis of the project notes (00-18: the reference recompiler; 19 N64Recomp; 20 XenonRecomp; 21 PS2Recomp;
22 frameworks: ReXGlue, PSXRecomp, GB Recompiled and a survey; 23 general binary lifters: remill, rev.ng). Each claim
here is detailed, with code references, in the project's own note.

## The projects at a glance

| | Reference | N64Recomp | XenonRecomp | PS2Recomp | ReXGlue / PSXRecomp / GB Recompiled | remill / rev.ng |
|---|---|---|---|---|---|---|
| Guest CPU | AArch64 (A78C) | MIPS III VR4300, big-endian | PowerPC Xenon + VMX128, big-endian | MIPS R5900 (128-bit GPRs, MMI) | Xenon / R3000A / LR35902 | any (x86, ARM, ... / QEMU's 17) |
| Guest OS | Horizon | libultra (in the game) | xboxkrnl + XAM | EE kernel + IOP modules | xboxkrnl / BIOS / none | none / Linux user |
| Output | **own mid IR -> LLVM IR** | **C** | **C++** | **C++** | C++ / C / C (GB: own IR) | **LLVM bitcode** |
| Discovery | unwind tables, symbols, relocs, symbolic jump tables | **symbols / ELF**, or ROM heuristics | analysis + **user TOML** (switch tables) | ELF + Ghidra export + analyzer TOML | manifest-driven; run-time interpreter fallback (PS1, GB) | trace lifting (remill); iterative analyses (rev.ng) |
| Unknown code at run time | trap | trap / lookup | build stops, fix in TOML | dispatcher switch on `ctx->pc` | **interpreter fallback**, logged for next build | `__remill_jump` / `unknown_pc` abort |
| Calls / returns | host call = guest call, musttail | C call / `return` | C++ call / return | nested C++ call + re-entry switch | C/C++ calls | intrinsics / switch dispatch |
| Memory | guest = host + constant (16 TB window) | word-swapped LE words (`^2`, `^3`) | **4 GiB window, 32-bit pointers, no bounds checks** | flat window | window + MMIO handlers | `Memory*` token (remill); pinned segments (rev.ng) |
| Endianness | LE guest: none | no per-access swap: word-swapped storage | swap per access; vectors reversed whole | LE guest: none | per target | n/a |
| Atomics | value-based LDXR/STXR CAS | n/a (single core) | lwarx/stwcx emulation | n/a | per target | intrinsics |
| Threads | host threads on 3 virtual cores | libultra threads on host threads | host threads | cooperative on one host thread, virtual 294.9 MHz clock | per target | n/a |
| Floating point | Arm model: fast path + exact slow path | host IEEE | denormal split, strict flags | **PS2 non-IEEE floats**, fast/slow path checked vs real hardware | per target | not modelled |
| OS boundary | SDK `nn::` HLE | libultra replaced (ultramodern) | kernel + XAM HLE, D3D API hooks | syscalls HLE; IOP **interpreted** | runtime per console | none |
| GPU | NVN2 command records replayed on Vulkan; Ampere -> Maxwell -> SPIR-V | **display-list HLE** in RT64 (D3D12/Vulkan/Metal) | **D3D API cut**: 42 hooks; Xenos shaders -> HLSL -> DXIL/SPIR-V | GS **software rasterizer** (raylib) | per console | n/a |
| Hooks / mods | data-defined hook sites as IR edits | function replacement, **mods recompiled at load (sljit)** | weak-symbol overrides + mid-asm hooks from TOML | patches in config | weak symbols + manifests naming expected bytes | n/a |
| Testing | decoder vs llvm-mc; semantics vs Unicorn | output compare of the live recompiler | game-tuned, little automated | **177 results from a real PS2** (ps2autotests) | differential fuzzer (snesrecomp) | per-instruction native tests (remill) |

## What recurs everywhere (the invariants of the craft)

1. **A guest context struct passed to every function** (`void f(Ctx*)` or equivalent), its layout treated as a frozen
   ABI: static-asserted offsets (reference, ReXGlue), append-only fields because later-compiled overlay code bakes
   offsets in (PSXRecomp).
2. **Guest memory as one window at a host base**, so guest pointers need no translation. A 32-bit guest makes this
   free of bounds checks (4 GiB window, XenonRecomp); a 64-bit guest needs a reserved huge range (reference).
3. **A function lookup table for indirect calls**, made cheap: per-site caches + hashed cache + binary search
   (reference) or one load from a table indexed by guest address inside the window (XenonRecomp).
4. **High-level emulation at the highest boundary the game exposes**: the SDK (`nn::`), the OS library linked into the
   game (libultra), the graphics API (D3D), or the kernel's syscalls. The higher the cut, the less hardware to emulate.
5. **Game specifics as data, not code**: hook tables keyed by build (reference), TOML/JSON manifests (XenonRecomp,
   ReXGlue, PSXRecomp, GB Recompiled), with weak symbols as the default-override mechanism. Every patch names the
   bytes it expects, so a different build fails loudly.
6. **Fail visibly**: a trap, a logged stub, a build error naming the address, or a logged interpreter fallback - never
   silent wrong code.
7. **Closed world**: unlike general lifters (23), a console recompiler knows its one binary and its one OS, which is
   what makes discovery complete enough and HLE possible. General lifters must leave indirect jumps to run time.

## Where they differ, and why

- **IR or not.** Most console recompilers print C/C++ per instruction and let the C compiler optimise (N64Recomp,
  XenonRecomp, PS2Recomp, ReXGlue, PSXRecomp). It is the fastest way to a working port and keeps generated code
  readable. An own IR (reference; GB Recompiled for flags) pays off when you need exact edits at instruction level,
  guest-aware passes (register sync, page-mark merging, function splitting) and deterministic, cacheable output at
  scale (300k functions, gigabytes of IR). XenonRecomp gets much of the IR's benefit from **ABI knowledge** instead: it
  keeps CR, CTR, XER and scratch registers as C++ locals because the Xbox compiler's conventions guarantee them dead
  across calls.
- **Endianness.** Big-endian guests either swap on every access (XenonRecomp, with whole-vector reversal for VMX) or
  store memory word-swapped so word access is native and sub-word access flips address bits (N64Recomp, as N64
  emulators do, which lets an emulator-derived renderer read the same memory).
- **Code that moves.** Fixed images (Switch, Xbox 360) can be lifted once. Overlays (N64, PS1) need either relocation
  tables read at run time (N64Recomp's `section_addresses[]`, updated by a patch to the game's own overlay loader) or
  checksummed native code with an interpreter fallback (PSXRecomp). Bank switching and RAM code (Game Boy, NES) push
  towards run-time fallback; jamulator's write-up concluded fully static NES recompilation is not worth it.
- **Extra processors.** A GPU with an API (NVN, D3D) is reimplemented at the API. Programmable coprocessors with
  microcode (N64 RSP, PS2 VUs and IOP) are either HLE'd by recognising the microcode (RT64's display-list HLE) or
  interpreted (PS2Recomp's VU and IOP interpreters). Recompiling them too is rarely worth it.
- **Floating point.** IEEE guests need only NaN/flush details (reference's exact slow path, XenonRecomp's denormal
  handling). Non-IEEE guests (PS2: no Inf/NaN/denormals, saturation) need their own arithmetic on a fast/slow path,
  checked against results recorded on real hardware.

## Decision guide for a new target

| If your target has... | Do this | Seen in |
|---|---|---|
| A 32-bit address space | a 4 GiB window at a host base; index tables by guest address; no bounds checks | XenonRecomp |
| A 64-bit address space | reserve a huge range (e.g. 512 GB) and commit on touch | reference |
| Symbols or an ELF with function info | symbol-driven discovery; use unwind tables if present | N64Recomp, reference |
| A stripped ROM | heuristics + a disassembler export (Ghidra) + a per-game config; plan a run-time fallback | PS2Recomp, PSXRecomp |
| Overlays / code loaded into reused RAM | relocation via run-time section tables, or CRC-checked native code with interpreter fallback | N64Recomp, PSXRecomp |
| Delay slots | copy the delay-slot instruction into the branch body; branch-likely skips it on fall-through | N64Recomp, PS2Recomp |
| Big-endian memory | word-swapped storage (cheap, emulator-compatible) or per-access swaps (simple) | N64Recomp, XenonRecomp |
| An OS SDK linked into the game | HLE at the SDK's OS-facing functions, lift the rest | reference, N64Recomp |
| A graphics API in the game (D3D, NVN, GX) | cut at the API: hook its functions or record its commands; translate shaders offline | XenonRecomp, reference |
| Microcoded coprocessors | HLE the microcode by recognising it, or interpret it | RT64, PS2Recomp |
| Multiple cores the game relies on | host threads plus a virtual-core scheduler matching the console's core count | reference |
| Non-IEEE floats | your own float model on a fast/slow path; test against real-hardware results | PS2Recomp |
| Many games to support | a framework: runtime + OS layer + renderer interface, game data in manifests, weak-symbol overrides | ReXGlue, PSXRecomp |

## What the general lifters teach console recompilers

remill and rev.ng show the cost of generality: semantics written once for many CPUs (hand-written C++ templates, or
QEMU's TCG reused wholesale), state as a struct with padding to stop LLVM merging registers, and indirect jumps left
to run time (`__remill_jump`, a switch over known targets with an `unknown_pc` abort). A console recompiler trades
that generality for a closed world: one binary, one OS, one build - and with it complete discovery, HLE, and
data-defined per-build patches.
