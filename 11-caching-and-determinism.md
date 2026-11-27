# Build system: caching, determinism and profile-guided optimisation

**Problem.** A full build lifts ~300k functions and compiles gigabytes of IR. Users rebuild on updates and mod changes;
developers rebuild constantly. Without exact caching it is unusable.

## Content-keyed caches at every stage

| Cache | Keyed by |
|---|---|
| The lift (`gen/lift.key`, lifts' store) | lifter sources, edits' data, image, options, site tables, the host sources the lift reads, the program header (`main.npdm`), the guest profile |
| A lifted unit (`units.txt`) | lifter, IR options, each function's key (its instructions, labels, tables, edits, profile counts) |
| An object (object store) | compiler identity, flags, source content, every header it read |
| A link | what it reads and writes |
| Assets | exactly the romfs files and repo assets they come from |
| Shader caches | the shader translator's stamp (its sources), the driver and GPU |

- **No path, builder version or build-wide option is in a key**, so caches are shared across folders and survive
  builder releases; one mod change rebuilds only what it changes.
- A crate the lift depends on must be listed in the key (`key_crates.rs`) or the test fails: no silent stale cache.
- **Determinism**: lifting twice gives identical bytes; files are written whole by rename, only when bytes change;
  the key file is written last; a store entry counts only with its `complete` marker.

## Guest profile (PGO keyed by guest code)

- Counts of how often each function, block and branch ran, recorded from an instrumented build in play.
- Keyed by **function entry + hash of its instruction words**, a block by its first address: a changed function
  (update, patch) loses its counts rather than mis-applying them. No game code in it, so it can be committed.
- Used for: branch weights and entry counts in the IR, hot units at -O2, cold units at -O0, cold attribute and layout.

## Resource gates

A compiler memory gate holds back big compiles (units up to hundreds of MB); jobs = CPU threads - 1.
