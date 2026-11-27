# Replicating it: a checklist for a new static recompiler

Order matters: each step has a test before the next one starts.

1. **Pick the target exactly**: one game build (hash/build id), its CPU feature set, its OS and GPU API. Find a
   reference emulator for that platform (layout, behaviour) and a CPU emulator for differential tests (Unicorn).
2. **Loader**: parse the container, decompress, lay out modules as the reference emulator does, relocate, bind imports,
   HLE hooks, trampolines for unresolved symbols. Test on synthetic modules.
3. **Decoder**: typed instructions from the manual's tables; check against llvm-mc word for word.
4. **Discovery**: entries from symbols, unwind tables, relocations, call targets, ADR; recursive descent with the
   "function = entry + reachable without crossing another entry" model; jump tables by symbolic execution; PLT; setjmp.
   Deterministic order. Test on hand-assembled images.
5. **Mid IR**: SSA within blocks only, guest state in locations between blocks; verifier from day one.
6. **Semantics**: integer, memory, atomics/exclusives, system registers, then FP/SIMD with an explicit float model
   (NaNs, FZ, DN; fast path + exact slow path; double-rounding rules for narrow formats). Trap what is not covered,
   count it in the log. Differential-test every form against the emulator from random states.
7. **Codegen**: LLVM IR text, one ABI (`void f(Ctx*)`, musttail, per-site indirect caches, global lookup table),
   register sync by dataflow, noalias context. Deterministic text.
8. **Runtime**: one C header shared with the host: context layout (static-asserted), memory window, polls, page marks,
   exclusive monitor, counters, setjmp.
9. **Host OS**: cut at the SDK boundary; HLE the OS-facing functions; stub-and-log the rest; threads on virtual cores;
   file system with overlays; input/audio/display via SDL.
10. **Graphics**: reimplement the API over guest memory; record op streams; replay on Vulkan from submit-time captures;
    reuse an existing shader recompiler (Eden/yuzu-family for NVIDIA Maxwell/Ampere); pipeline caches.
11. **Changes**: hook sites as data found by masked instruction signatures, inserted as IR edits; callbacks in a
    game-specific layer behind a two-header boundary.
12. **Build system**: content keys for every stage, stores shared across folders, profile-guided hot/cold units.
13. **Ship**: a builder and a launcher, never the game; pinned tools by hash.

## The reference recompiler's numbers for scale

96 MB image, 294,517 functions, 17.6 M instructions, 386 units, ~7.9 GB IR text; ~10 minutes of summed compiler time
(572 s) on a 16-thread PC; 543 HLE functions; 142 hook sites.
