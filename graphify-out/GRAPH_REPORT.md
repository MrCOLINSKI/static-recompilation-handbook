# Graph Report - recomp-fundamentals  (2026-11-27)

## Corpus Check
- 25 files · ~60,660 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 3 file(s) not represented in the graph (top: (none) 3)

## Summary
- 395 nodes · 1377 edges · 14 communities (13 shown, 1 thin omitted)
- Extraction: 89% EXTRACTED · 11% INFERRED · 0% AMBIGUOUS · INFERRED: 153 edges (avg confidence: 0.82)
- Token cost: 476,124 input · 0 output

## Community Hubs (Navigation)
- 00 Overview and design decisions
- 01 Loading: package, modules, image
- 02 Code discovery
- 03 Decoding and instruction semantics
- 04 Mid IR and passes
- 05 Code generation and ABI
- 06 Runtime and guest model
- 08 OS reimplementation (HLE)
- 09 GPU: NVN replay and shaders
- 10 Hooks, patches and mods
- 11 Build, caching and PGO
- 12 Testing and verification
- 13 Distribution and launcher

## God Nodes (most connected - your core abstractions)
1. `Code walkthrough: what the reference recompiler code does` - 66 edges
2. `16_gpu_walkthrough` - 49 edges
3. `Replicating it: checklist for a new static recompiler` - 31 edges
4. `09_gpu_replay_and_shaders` - 26 edges
5. `Static recompilation: overview and pipeline map` - 25 edges
6. `Instruction semantics` - 25 edges
7. `Testing a recompiler` - 25 edges
8. `10_hooks_and_mods` - 24 edges
9. `Loader formats and host internals (verified in source)` - 22 edges
10. `Build system: caching, determinism and PGO` - 22 edges

## Surprising Connections (you probably didn't know these)
- `12-stage pipeline order` --feeds_into--> `Loader / memory image`  [INFERRED]
  00-overview.md → 01-loading-and-image.md
- `Guest memory map` --depends_on--> `Loader / memory image`  [INFERRED]
  18-loader-and-host-internals.md → 01-loading-and-image.md
- `GPU extras` --depends_on--> `HLE hook binding`  [INFERRED]
  09-gpu-replay-and-shaders.md → 08-os-hle.md
- `Entry hooks (ENTRY_HOOK_SYM)` --implements--> `HLE hook binding`  [INFERRED]
  10-hooks-and-mods.md → 08-os-hle.md
- `Step 2: Loader` --references--> `HLE hook binding`  [INFERRED]
  14-replication-checklist.md → 08-os-hle.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Boot flow from image to nnMain** — 15_walkthrough_reserve_guest, concept_boot_sequence, 15_walkthrough_call_guest, 15_walkthrough_lookup, 15_walkthrough_skip_sdk_init [EXTRACTED 1.00]
- **Four contracts the system rests on** — 15_walkthrough_contract_ctx, 15_walkthrough_contract_sig, 15_walkthrough_contract_addr, 15_walkthrough_contract_stack, concept_four_contracts [EXTRACTED 1.00]
- **NVN record -> submit -> replay** — concept_gpu_api_reimplementation, concept_nvn_command_record, concept_submit_time_capture, concept_command_stream_replay, concept_page_marks [EXTRACTED 1.00]
- **Content-keyed cache stack** — 11_cache_lift, 11_cache_unit, 11_cache_object, 11_cache_link, 11_cache_assets, 11_cache_shader [EXTRACTED 1.00]
- **Code discovery flow** — 02_discovery_entry_candidates, concept_recursive_descent, concept_jump_table, concept_plt_stub, concept_setjmp_owner, 02_discovery_plan [EXTRACTED 1.00]
- **FP16 exactness: Figueroa, round-to-odd, TwoSum** — concept_double_rounding, concept_round_to_odd, concept_twosum, concept_fp16 [EXTRACTED 1.00]
- **NVN submit to Vulkan draw flow** — 16_submit_cmds, 16_submit_q, 16_memory_capture_submit, 16_submit_job, 16_replay_fn, 16_draw_fn, 16_program_for [EXTRACTED 1.00]
- **Hook site definition+location to IR edits** — 10_site_definition, 10_site_location, 10_site_finding, 10_site_forms, 10_edits_crate, 10_edit_cache_key [EXTRACTED 1.00]
- **Lift pipeline: builder, share_marks, simplify, split, LLVM writer** — concept_function_builder, concept_share_marks_pass, concept_simplify_pass, concept_split_pass, concept_llvm_ir_writer [EXTRACTED 1.00]
- **Loading pipeline: dump to image** — 01_loading_container_version_check, 01_loading_decompress_segments, 01_loading_patches_before_reloc, 01_loading_module_layout, concept_relocation, concept_import_binding, 01_loading_image_outputs [EXTRACTED 1.00]
- **Replication step order** — 14_step1_target, 14_step2_loader, 14_step3_decoder, 14_step4_discovery, 14_step5_mid_ir, 14_step6_semantics, 14_step7_codegen, 14_step8_runtime, 14_step9_host_os, 14_step10_graphics, 14_step11_changes, 14_step12_build_system, 14_step13_ship [EXTRACTED 1.00]
- **setjmp/longjmp handling across discovery and host** — 18_loader_setjmp_problem, concept_setjmp_owner, 18_loader_setjmp_wrapper, 18_loader_setjmp_asm [EXTRACTED 1.00]
- **No-value-crosses-block contract and what relies on it** — concept_ssa_within_block, concept_split_pass, concept_ir_edits, concept_register_sync, 17_lifter_internals_piece_tailcall [EXTRACTED 1.00]
- **Submit-time capture contract and dependents** — 09_rule_no_live_memory, concept_submit_time_capture, 16_mirror_sync, 16_foliage_bug, 16_memory_capture_submit [EXTRACTED 1.00]
- **Testing layers vs references** — 12_decoder_test, 12_ir_structural, 12_diff_test, 12_exact_math, 12_synthetic_game, 12_pass_tests, 12_boundary_tests, 12_ingame [EXTRACTED 1.00]

## Communities (14 total, 1 thin omitted)

### Community 0 - "00 Overview and design decisions"
Cohesion: 0.38
Nodes (6): Static recompilation: overview and pipeline map, the reference recompiler, Scale of the real case, the reference recompiler lineage, Replicating it: checklist for a new static recompiler, the reference recompiler scale numbers

### Community 1 - "01 Loading: package, modules, image"
Cohesion: 0.20
Nodes (14): Loading: from the dump to a memory image, Loader formats and host internals (verified in source), Loader / memory image, NUP package, NSO code module, DT_RELR relocations, image.bin + image.json, crate game-files (+6 more)

### Community 2 - "02 Code discovery"
Cohesion: 0.25
Nodes (8): Code discovery: finding every function and its control flow, Unwind table (.eh_frame_hdr), crate cfg: discover(&image, inputs) -> Plan, Lift plan, Insn and Flow, cfg walk.rs run(), cfg walk(entry) worklist, Jump table cap 4096

### Community 3 - "03 Decoding and instruction semantics"
Cohesion: 0.21
Nodes (11): Decoder, NZCV flags, Fault::Undefined / Fault::Unsupported, Crates a64 and sem, int.rs integer semantics, add_with_carry, DecodeBitMasks, Sem::cond (+3 more)

### Community 4 - "04 Mid IR and passes"
Cohesion: 0.20
Nodes (9): Mid-level IR (mir), IR verifier, Guest-state location (Loc), Function builder (crate lift), Core ops: Get/Set/Load/Store/Mark/Checked, Marks merge limit 4 KB, split.rs function splitting, SYNC_WEIGHT = 40 (+1 more)

### Community 5 - "05 Code generation and ABI"
Cohesion: 0.23
Nodes (5): Compile unit, LLVM IR writer, Hot set limits 95% / 4000, table.c, imports.c, image.c, sync.rs register sync

### Community 6 - "06 Runtime and guest model"
Cohesion: 0.13
Nodes (19): Function lookup table, Hand-written asm setjmp/longjmp, Guest memory map, The runtime and the guest model, Code walkthrough: what the reference recompiler code does, GuestContext, Runtime entry points called by IR, GuestContext layout (864 bytes) (+11 more)

### Community 8 - "08 OS reimplementation (HLE)"
Cohesion: 0.16
Nodes (13): Sync object monitor, Reimplementing the operating system (HLE), Problem: game calls non-existent guest OS, Real-case HLE counts, the reference recompiler host/ modules, nn_fs.c file system HLE, POSIX/Win32 portability, crash records, input replay, HLE(mangled) macro (+5 more)

### Community 9 - "09 GPU: NVN replay and shaders"
Cohesion: 0.08
Nodes (34): Eden, NVN command record, nvnQueueSubmitCommands submit-time resolve, Block-linear texture layout (nvn_layout.c), 09_gpu_replay_and_shaders, 16_gpu_walkthrough, Shader recompiler, SPIR-V (+26 more)

### Community 10 - "10 Hooks, patches and mods"
Cohesion: 0.20
Nodes (8): resolve.rs hook site resolution, Edits around instruction (edited), 10_hooks_and_mods, Hook site definition, Hook site location per build, edits crate (Stmt/Expr), In-game Mods tab, Real case metric

### Community 11 - "11 Build, caching and PGO"
Cohesion: 0.19
Nodes (14): Guest profile (PGO), 7.9 GB of IR, Pinned clang/lld toolchain, Final link, Build system: caching, determinism and PGO, Lift cache (gen/lift.key), Lifted unit cache (units.txt), Object store (+6 more)

### Community 12 - "12 Testing and verification"
Cohesion: 0.21
Nodes (6): Unicorn, llvm-mc decoder check, Random-word sweep test, Testing a recompiler, the reference recompiler-builder dev words, ~1 million word random sweep

### Community 13 - "13 Distribution and launcher"
Cohesion: 0.32
Nodes (6): the launcher, Distribution: build on the user's machine, the reference recompiler builder, recomplauncher.json, Release builder, tools.lock

## Knowledge Gaps
- **1 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Code walkthrough: what the reference recompiler code does` connect `06 Runtime and guest model` to `00 Overview and design decisions`, `02 Code discovery`, `03 Decoding and instruction semantics`, `04 Mid IR and passes`, `05 Code generation and ABI`, `07 Floating point`, `08 OS reimplementation (HLE)`, `09 GPU: NVN replay and shaders`, `10 Hooks, patches and mods`?**
  _High betweenness centrality (0.183) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `Code walkthrough: what the reference recompiler code does` (e.g. with `Reimplementing the operating system (HLE)` and `The runtime and the guest model`) actually correct?**
  _`Code walkthrough: what the reference recompiler code does` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Should `06 Runtime and guest model` be split into smaller, more focused modules?**
  _Cohesion score 0.1282051282051282 - nodes in this community are weakly interconnected._
- **Why does `Replicating it: checklist for a new static recompiler` connect `00 Overview and design decisions` to `01 Loading: package, modules, image`, `02 Code discovery`, `03 Decoding and instruction semantics`, `04 Mid IR and passes`, `05 Code generation and ABI`, `06 Runtime and guest model`, `07 Floating point`, `08 OS reimplementation (HLE)`, `09 GPU: NVN replay and shaders`, `10 Hooks, patches and mods`, `11 Build, caching and PGO`, `13 Distribution and launcher`?**
  _High betweenness centrality (0.082) - this node is a cross-community bridge._
- **Should `09 GPU: NVN replay and shaders` be split into smaller, more focused modules?**
  _Cohesion score 0.08441318030359127 - nodes in this community are weakly interconnected._
- **Why does `16_gpu_walkthrough` connect `09 GPU: NVN replay and shaders` to `08 OS reimplementation (HLE)`, `00 Overview and design decisions`, `06 Runtime and guest model`?**
  _High betweenness centrality (0.070) - this node is a cross-community bridge._