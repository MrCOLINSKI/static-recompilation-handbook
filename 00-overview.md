# Static recompilation: overview and pipeline map

Static recompilation is translating a program's machine code for one CPU and platform (the guest) into native code
for another (the host), **ahead of time**, then linking it with a reimplementation of the guest's operating system and
hardware services. Unlike an emulator (an interpreter or JIT that translates while the program runs), nothing
is translated at run time: the game runs as an ordinary native program.

Worked example throughout these notes: **the reference recompiler**, which recompiles the Nintendo Switch 2 release of *The Legend of
the game: the game (AArch64, Horizon OS, NVN2 graphics API, NVIDIA Ampere GPU) into a native x86-64 Windows/Linux
program (LLVM-compiled, Vulkan graphics). Lineage: an earlier recompiler (another title) -> an earlier fork -> the reference recompiler; the lifter
runtime comes from a64-kit (TOTKPort); the shader recompiler from Eden/suyu.

## The pipeline (the stages, in order)

1. **Input acquisition** - the user's own dump (never shipped). See 13-distribution-and-legal.
2. **Container parsing and loading** - unpack the package, decompress code segments, lay modules out in memory,
   apply relocations, bind imports. Output: a memory image. See 01-loading-and-image.
3. **Code discovery** - find every function and its control flow from the image alone (entries, branch targets, jump
   tables, PLT stubs, setjmp). Output: a lift plan. See 02-code-discovery.
4. **Decoding and instruction semantics** - each machine word to a typed instruction, each instruction to IR that
   computes exactly what the architecture manual says. See 03-decoding-and-semantics and 07-floating-point.
5. **Lifting to an intermediate representation** - each function as blocks of SSA values over guest state;
   game changes (hooks, patches) inserted as IR edits; optimisation passes. See 04-ir-and-passes and 10-hooks-and-mods.
6. **Code generation** - IR to LLVM IR with a fixed ABI; compiled by clang into objects. See 05-codegen-and-abi.
7. **Runtime / guest model** - the C runtime both the lifted code and the host compile against: CPU context, guest
   memory window, indirect-call lookup, atomics, polls, page marks. See 06-runtime-and-guest-model.
8. **OS reimplementation (HLE)** - the guest OS's system calls and SDK services rewritten natively. See 08-os-hle.
9. **GPU and shaders** - the guest graphics API reimplemented, command streams replayed on a host API, guest shaders
   recompiled. See 09-gpu-replay-and-shaders.
10. **Build system, caching, profile-guided optimisation** - content-keyed caches so changes rebuild only what they
    touch. See 11-caching-and-determinism.
11. **Verification** - differential testing against a reference emulator, structural IR checks. See 12-testing.
12. **Distribution** - a launcher that builds on the user's machine. See 13-distribution-and-legal.

## The key design decisions (why it works)

- **Own mid-level IR before LLVM**: lets the lifter place hooks precisely, run guest-aware passes, and keep LLVM output
  deterministic. Lifting straight to C text and patching that text proved fragile (patches silently fell out).
- **One shared runtime header** (`a64.h`) for lifted code and host: both agree on the guest-state layout by
  construction (static asserts on offsets).
- **High-level emulation at the SDK boundary**: replace the OS-facing SDK functions (`nn::` in Horizon), lift the rest
  of the SDK (libc, utilities, the graphics API's front end) like game code.
- **Trap, don't fail**: an instruction the lifter cannot translate becomes a trap at its address; the build goes on.
- **Game-specific code behind a thin boundary** (two headers), so the OS and GPU layers carry to the next title.
- **Everything content-keyed and deterministic**, so caches are exact and a builder update reuses unchanged work.
- **Verified against an emulator instruction by instruction** (Unicorn), never only by playing.

Scale of the real case (the reference recompiler, the supported game build): 4 modules, 96 MB image, 294,517 functions, 17.6 million
instructions, 1,474 jump tables, 142 hook sites, 386 compile units (~7.9 GB of LLVM IR text), discovery in 2.9 s.
