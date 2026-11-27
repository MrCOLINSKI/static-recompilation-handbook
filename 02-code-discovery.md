# Code discovery: finding every function and its control flow

**Problem.** Static recompilation must translate all code before it runs, but machine code does not say where
functions start, which bytes are code, or where indirect branches go. Missing a function means a crash when the game
calls it; treating data as code wastes work (and must never fail the build).

## Techniques

- **Entry candidates from metadata**: module code start, init/fini, the init array, exported symbols, relocated
  code addresses (function pointers in data), unwind tables (`.eh_frame_hdr` FDE starts: an excellent source, since the
  compiler emits one per function), BL (call) targets, ADR/ADRP+ADD address computations that land in code, the host's
  HLE hooks.
- **Recursive descent walk**: from each entry, follow fall-through and direct branches. The reference recompiler's function model
  (from a64-kit): a function is an entry plus every instruction reachable from it **without crossing another entry**.
  Code shared by two functions is duplicated into both.
- **Jump tables** (switch statements, the main source of indirect jumps): found by **symbolically executing** the
  straight-line code before a `BR` and recognising the compiler's form (LLVM AArch64: `base + (entry << k)` from a
  constant table). Bounds come from the compare that guards the index, or a mask (`and w, #3` bounds it at 4); an
  unbounded table is read until a target leaves the function. Tables are retried once every function's are known.
- **PLT stubs**: recognised and seen through to the function they jump to via the GOT slot.
- **setjmp owners**: a call to setjmp returns twice; the return address after each such call becomes an entry of its
  own so `longjmp` can land there.
- **Devirtualisation (optional)**: known indirect calls resolved to direct ones.
- **Deterministic order**: entries in address order, each function's walk in order, then missed tables retried.
  Results must not depend on hash ordering, or caches break.

## What is left to run time

Anything discovery cannot resolve (an indirect call through a computed pointer) goes through the runtime's
**function lookup**: a table of every lifted function by guest address (`gen/table.c`, searched by `a64_lookup`).
If an address has no lifted function, it is a miss: logged, and the guest stops (`a64_call_miss`). There is no JIT
fallback in the reference recompiler; discovery must be complete enough.

## In the reference recompiler

Crate `cfg`: `discover(&image, inputs) -> Plan`. The plan is plain data: functions by entry (instruction runs and
labels), jump tables by BR address, PLT stubs, setjmp owners. On the real game: 294,517 functions, 1,474 jump tables,
2.9 seconds.
