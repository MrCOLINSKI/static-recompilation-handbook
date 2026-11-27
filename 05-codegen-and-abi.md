# Code generation: LLVM IR, the ABI, units and the compile

## The ABI between lifted functions

- Every guest function becomes `void f_<entry>(Ctx *)` taking the guest **context** (all registers) by pointer.
- A **direct call** is a C call; a **tail call** (guest B to another function) is `musttail`, so deep guest tail-call
  chains do not grow the host stack.
- An **indirect call or jump** goes through a **per-site two-slot cache** (`A64_ICALL`/`A64_IJUMP`): compare the target
  with the cached guest addresses, call the cached host function, else fall back to the global lookup
  (`a64_lookup`, a sorted table of all functions).
- Return: the guest's RET returns to the host caller (the call stack is the host's). Unusual returns (longjmp,
  exceptions) are handled by setjmp-owner entries.
- The context parameter is `noalias`: LLVM may keep registers in host registers between the points that must sync.

## Register sync

Locations live in LLVM locals (SSA after mem2reg); they are written back to the context only where needed (calls,
SVCs, exits to the host), computed by two dataflow passes, so a call doesn't spill and reload all 31 registers.
Callee-saved guest registers can be kept in host registers.

## Units and the compile

- Functions are grouped into **units** (one `.ll` text each) by estimated compile cost, at stable boundaries, so one
  function's change moves at most its neighbours' boundaries.
- **Profile-guided levels**: from a recorded guest profile, hot functions (95% of runs, max 4,000) go in
  `lifted_hot_*` units at -O2, never-run functions in `lifted_cold_*` units at -O0, the rest at -O1. Branch weights and
  entry counts are emitted in the IR so any clang can use them.
- Unit texts are generated on demand when the compiler asks (7.9 GB of IR is never written to disk at once); clang
  reads them as `-x ir -`.
- Output is **deterministic**: same functions and options give the same bytes, so objects are keyed by text content.
- Toolchain: pinned clang/lld (llvm-mingw on Windows, so no Visual Studio is needed); the game is built for the host
  CPU (`-march` of the PC).

## Linking

`game(.exe)` = lifted units + generated files (`table.c` function table, `imports.c` import stubs, `image.c` boot
constants) + runtime (`gen/rt`) + host (`host/`, the OS) + game-specific C/Rust. The renderer is a separate DLL
(`renderer.dll`) loaded by the host. Linked with lld.
