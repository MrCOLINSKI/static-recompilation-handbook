# Graph Report - recomp-fundamentals  (2026-11-27)

## Corpus Check
- Corpus is ~35,096 words - fits in a single context window. You may not need a graph.

## Summary
- 827 nodes · 4016 edges · 14 communities
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 416 edges (avg confidence: 0.83)
- Token cost: 1,714,227 input · 0 output

## Community Hubs (Navigation)
- 00 Overview and design decisions
- 01 Loading: package, modules, image
- 02 Code discovery
- 03 Decoding and instruction semantics
- 04 Mid IR and passes
- 05 Code generation and ABI
- 06 Runtime and guest model
- 07 Floating point
- 08 OS reimplementation (HLE)
- 09 GPU and shaders
- 10 Hooks, patches and mods
- 11 Build, caching and PGO
- 12 Testing and verification
- 13 Distribution and launcher

## God Nodes (most connected - your core abstractions)
1. `Reference recompiler` - 336 edges
2. `XenonRecomp / XenosRecomp / UnleashedRecomp note` - 162 edges
3. `XenonRecomp` - 132 edges
4. `22 Recompilation frameworks and other console recompilers` - 125 edges
5. `N64Recomp` - 113 edges
6. `PS2Recomp` - 99 edges
7. `Comparing static recompilers` - 98 edges
8. `ReXGlue / PSXRecomp / GB Recompiled` - 91 edges
9. `23 General-purpose binary lifters (remill, rev.ng)` - 82 edges
10. `19 N64: Recompiled (N64Recomp + N64ModernRuntime + RT64 + Zelda64Recomp)` - 77 edges

## Surprising Connections (you probably didn't know these)
- `Escalating harvest` --semantically_similar_to--> `Fast path + exact slow path (Op::Checked)`  [INFERRED] [semantically similar]
  23-binary_lifters.md → 04-ir-and-passes.md
- `The reference recompiler scale numbers` --rationale_for--> `Rebuild cost problem`  [INFERRED]
  14-replication-checklist.md → 11-caching-and-determinism.md
- `ps2xRecomp (recompiler)` --alternative_to--> `The reference recompiler`  [INFERRED]
  21-ps2recomp.md → 00-overview.md
- `12-stage pipeline order` --feeds_into--> `Loader / memory image`  [INFERRED]
  00-overview.md → 01-loading-and-image.md
- `Step 1: pick the target exactly` --references--> `Unicorn`  [INFERRED]
  14-replication-checklist.md → 12-testing.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Boot flow from image to nnMain** — 15_walkthrough_reserve_guest, concept_boot_sequence, 15_walkthrough_call_guest, 15_walkthrough_lookup, 15_walkthrough_skip_sdk_init [EXTRACTED 1.00]
- **Four contracts the system rests on** — 15_walkthrough_contract_ctx, 15_walkthrough_contract_sig, 15_walkthrough_contract_addr, 15_walkthrough_contract_stack, concept_four_contracts [EXTRACTED 1.00]
- **NVN record -> submit -> replay** — concept_gpu_api_reimplementation, concept_nvn_command_record, concept_submit_time_capture, concept_command_stream_replay, concept_page_marks [EXTRACTED 1.00]
- **Function-boundary patching relies on out-of-line functions** — 19_n64recomp_recomp_func_noipa, 19_n64recomp_base_patches_link_override, 19_n64recomp_patch_func_entry_jump, 19_n64recomp_hook_regeneration, 19_n64recomp_mod_live_recompile [EXTRACTED 1.00]
- **Overlay handling without run-time code relocation** — 19_n64recomp_reloc_hi16_macro, 19_n64recomp_recomp_overlays_inl, 19_n64recomp_overlay_load_patch, 19_n64recomp_load_overlays, 19_n64recomp_section_addresses, concept_overlays [EXTRACTED 1.00]
- **N64Recomp pipeline from symbols to running port** — 19_n64recomp_symbol_input, 19_n64recomp_hi16_lo16_pairing, 19_n64recomp_jump_table_scan, 19_n64recomp_delay_slot_duplication, 19_n64recomp_cgenerator, 19_n64recomp_output_file_modes, 19_n64recomp_cmake_glob_build, 19_n64recomp_boot_init, 19_n64recomp_host_thread_per_osthread, 19_n64recomp_send_dl_plugin_core [EXTRACTED 1.00]
- **Parts relying on the Xbox compiler ABI** — 20_xenonrecomp_abi_assumption, 20_xenonrecomp_reg_promotion, 20_xenonrecomp_save_restore_ladders, 20_xenonrecomp_branch_lowering, 20_xenonrecomp_midasm_hooks, 20_xenonrecomp_config_header [EXTRACTED 1.00]
- **XenonRecomp build flow** — 20_xenonrecomp_xex_patcher, 20_xenonrecomp_xex_loader, 20_xenonrecomp_jump_table_patterns, 20_xenonrecomp_analyse, 20_xenonrecomp_instruction_switch, 20_xenonrecomp_output_files, 20_xenonrecomp_skip_write, 20_xenonrecomp_cmake_custom [EXTRACTED 1.00]
- **Shader and GPU translation flow** — 20_xenonrecomp_xenosrecomp, 20_xenonrecomp_shader_cache, 20_xenonrecomp_shader_lookup, 20_xenonrecomp_d3d_hooks, 20_xenonrecomp_render_queue, 20_xenonrecomp_plume, 20_xenonrecomp_pipeline_precompile [EXTRACTED 1.00]
- **PS2Recomp call/unwind/redispatch flow** — 21_ps2recomp_dispatch_guest_branch, 21_ps2recomp_resume_switch, 21_ps2recomp_dense_function_table, 21_ps2recomp_ee_scheduler, 21_ps2recomp_ee_dispatcher_transfer [EXTRACTED 1.00]
- **PS2 non-IEEE float model** — 21_ps2recomp_ps2_float_fast_slow, 21_ps2recomp_ps2_vfinish, 21_ps2recomp_denormal_operand_gap, 21_ps2recomp_ps2autotests_vectors, concept_non_ieee_float [EXTRACTED 1.00]
- **PS2 DMA -> VIF/VU -> GIF -> GS pipeline in the runtime** — 21_ps2recomp_gif_dma_kick_fusion, 21_ps2recomp_kick_gif_dma_runtime, 21_ps2recomp_vif1_interpreter, 21_ps2recomp_vu_interpreter, 21_ps2recomp_gs_cpu_backend [EXTRACTED 1.00]
- **PSXRecomp execution tiers: static -> captured overlay DLL -> interpreter, validated by content** — 22_frameworks_psx_three_tiers, 22_frameworks_psx_overlay_compile, 22_frameworks_psx_overlay_validation, 22_frameworks_psx_stale_guard, concept_overlays, concept_interpreter_fallback [EXTRACTED 1.00]
- **ReXGlue codegen flow: runtime loader + manifest + hook scan -> phases -> weak-symbol C++ -> stamp** — 22_frameworks_rex_tool_runtime, 22_frameworks_rex_manifest, 22_frameworks_rex_midasm_scan, 22_frameworks_rex_pipeline, 22_frameworks_rex_func_macro, 22_frameworks_rex_stamp [EXTRACTED 1.00]
- **remill instruction lifting flow** — 23_binary_lifters_bc_compiler, 23_binary_lifters_def_sem_isel, 23_binary_lifters_instruction_lifter, 23_binary_lifters_trace_lifter, 23_binary_lifters_cf_intrinsics [EXTRACTED 1.00]
- **rev.ng discovery fixpoint** — 23_binary_lifters_harvest_global_data, 23_binary_lifters_libtcg, 23_binary_lifters_instruction_translator, 23_binary_lifters_simple_literals, 23_binary_lifters_escalating_harvest, 23_binary_lifters_root_analyzer, 23_binary_lifters_dispatcher [EXTRACTED 1.00]
- **Decision guide for a new target** — 24_comparison_rule_32bit, 24_comparison_rule_64bit, 24_comparison_rule_symbols, 24_comparison_rule_stripped, 24_comparison_rule_overlays, 24_comparison_rule_delay, 24_comparison_rule_bigendian, 24_comparison_rule_sdk, 24_comparison_rule_gfxapi, 24_comparison_rule_microcode, 24_comparison_rule_cores, 24_comparison_rule_nonieee, 24_comparison_rule_many [EXTRACTED 1.00]
- **Where recompilers differ** — 24_comparison_diff_ir, 24_comparison_diff_endian, 24_comparison_diff_moving, 24_comparison_diff_coproc, 24_comparison_diff_fp [EXTRACTED 1.00]
- **Seven invariants of the craft** — 24_comparison_ctx_pattern, 24_comparison_window_pattern, 24_comparison_lookup_pattern, 24_comparison_hle_pattern, 24_comparison_data_pattern, 24_comparison_fail_pattern, 24_comparison_closed_pattern [EXTRACTED 1.00]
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
- **Recurring framework boundary: manifest data + weak-symbol overrides + expected-bytes patches** — 22_frameworks_rule_data_plus_weak_symbols, 22_frameworks_rex_manifest, 22_frameworks_psx_game_toml, 22_frameworks_gb_native_patch, 22_frameworks_rex_func_macro, 22_frameworks_gb_weak_dispatch, 22_frameworks_psx_patch_expected [INFERRED 0.85]
- **Undecidability forces run-time fallbacks** — concept_indirect_jump_undecidable, concept_code_data_ambiguity, concept_self_modifying_code, concept_runtime_fallback_dispatch, 23_binary_lifters_dispatcher, 23_binary_lifters_cf_intrinsics [INFERRED 0.85]

## Communities (14 total, 0 thin omitted)

### Community 0 - "00 Overview and design decisions"
Cohesion: 0.16
Nodes (29): The reference recompiler lineage, Scale of the real case, The reference recompiler scale numbers, The reference recompiler, Static recompilation: overview and pipeline map, Replicating it: checklist for a new static recompiler, 19 N64: Recompiled (N64Recomp + N64ModernRuntime + RT64 + Zelda64Recomp), Zelda64Recomp (Majora's Mask: Recompiled) (+21 more)

### Community 1 - "01 Loading: package, modules, image"
Cohesion: 0.10
Nodes (24): crate game-files, crate image, image.bin + image.json, AArch64 ELF dynamic section, MOD0 header, NSO header layout, NUP header layout, NUP TOC layout (+16 more)

### Community 2 - "02 Code discovery"
Cohesion: 0.07
Nodes (32): cfg walk.rs run(), cfg walk(entry) worklist, crate cfg: discover(&image, inputs) -> Plan, Lift plan, Insn and Flow, Jump table cap 4096, Unwind table (.eh_frame_hdr), Code discovery: finding every function and its control flow (+24 more)

### Community 3 - "03 Decoding and instruction semantics"
Cohesion: 0.06
Nodes (41): lift instruction() by Flow, add_with_carry, DecodeBitMasks, Sem::cond, Crates a64 and sem, Fault::Undefined / Fault::Unsupported, int.rs integer semantics, mem.rs memory semantics (+33 more)

### Community 4 - "04 Mid IR and passes"
Cohesion: 0.13
Nodes (12): split.rs function splitting, Marks merge limit 4 KB, Core ops: Get/Set/Load/Store/Mark/Checked, BACK_WEIGHT = 8, SYNC_WEIGHT = 40, Function builder (crate lift), Guest-state location (Loc), IR verifier (+4 more)

### Community 5 - "05 Code generation and ABI"
Cohesion: 0.07
Nodes (24): sync.rs register sync, table.c, imports.c, image.c, Hot set limits 95% / 4000, Compile unit, LLVM IR writer, N64Recomp recompiler, Generator interface (CGenerator / LiveGenerator), CGenerator (+16 more)

### Community 6 - "06 Runtime and guest model"
Cohesion: 0.04
Nodes (45): A64_PTR(a) = A64_HOST_BASE + a, call_guest, a64_call_miss, LDXR/STXR value-based CAS, a64_lookup, recomp_store* + A64_MARK, A64_POLL macro, reserve_guest 512 GB window (+37 more)

### Community 7 - "07 Floating point"
Cohesion: 0.14
Nodes (6): FPU keeps denormals, vector unit flushes, PPCFPSCRRegister, Non-IEEE guest float (no Inf/NaN/denormals), PS2 float fast/slow path, ps2_vfinish SIMD lane check, ReXGlue lazy host FP control switching (FPU vs VMX)

### Community 8 - "08 OS reimplementation (HLE)"
Cohesion: 0.07
Nodes (34): a64_svc switch, HLE(mangled) macro, thread_main, hos_vcore_away, game_call(), Real-case HLE counts, The reference recompiler host/ modules, nn_fs.c file system HLE (+26 more)

### Community 9 - "09 GPU and shaders"
Cohesion: 0.05
Nodes (50): draw, memory_capture_submit, mirror_sync(pool), program_for(state,kind,color_types), replay(cmd,state,p,end), replay op switch, nvnQueueSubmitCommands, submit_job (+42 more)

### Community 10 - "10 Hooks, patches and mods"
Cohesion: 0.08
Nodes (20): Edits around instruction (edited), resolve.rs hook site resolution, edits crate (Stmt/Expr), In-game Mods tab, Real case metric, Hook site definition, Hook site location per build, 10_hooks_and_mods (+12 more)

### Community 11 - "11 Build, caching and PGO"
Cohesion: 0.11
Nodes (19): key_crates.rs, 7.9 GB of IR, Final link, Pinned clang/lld toolchain, Asset cache, Lift cache (gen/lift.key), Link cache, Object store (+11 more)

### Community 12 - "12 Testing and verification"
Cohesion: 0.12
Nodes (12): The reference recompiler-builder dev words, Random-word sweep test, ~1 million word random sweep, llvm-mc decoder check, Unicorn, Testing a recompiler, Live recompiler output-compare tests, ps2xTest suite (+4 more)

### Community 13 - "13 Distribution and launcher"
Cohesion: 0.24
Nodes (8): recomplauncher.json, Release builder, tools.lock, The reference recompiler builder, the launcher, Distribution: build on the user's machine, Installer with XXH3 hash verification, rexglue_project CMake function and rexglue init

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Reference recompiler` connect `00 Overview and design decisions` to `01 Loading: package, modules, image`, `02 Code discovery`, `03 Decoding and instruction semantics`, `04 Mid IR and passes`, `05 Code generation and ABI`, `06 Runtime and guest model`, `07 Floating point`, `08 OS reimplementation (HLE)`, `09 GPU and shaders`, `10 Hooks, patches and mods`, `11 Build, caching and PGO`, `12 Testing and verification`, `13 Distribution and launcher`?**
  _High betweenness centrality (0.336) - this node is a cross-community bridge._
- **Are the 39 inferred relationships involving `Reference recompiler` (e.g. with `Recurring: guest context struct passed to every function` and `Recurring: game specifics as data, not code`) actually correct?**
  _`Reference recompiler` has 39 INFERRED edges - model-reasoned connections that need verification._
- **Should `01 Loading: package, modules, image` be split into smaller, more focused modules?**
  _Cohesion score 0.09653092006033183 - nodes in this community are weakly interconnected._
- **Why does `XenonRecomp / XenosRecomp / UnleashedRecomp note` connect `00 Overview and design decisions` to `01 Loading: package, modules, image`, `02 Code discovery`, `03 Decoding and instruction semantics`, `04 Mid IR and passes`, `05 Code generation and ABI`, `06 Runtime and guest model`, `07 Floating point`, `08 OS reimplementation (HLE)`, `09 GPU and shaders`, `10 Hooks, patches and mods`, `11 Build, caching and PGO`, `12 Testing and verification`, `13 Distribution and launcher`?**
  _High betweenness centrality (0.130) - this node is a cross-community bridge._
- **Are the 34 inferred relationships involving `XenonRecomp` (e.g. with `Recurring: closed world` and `Recurring: game specifics as data, not code`) actually correct?**
  _`XenonRecomp` has 34 INFERRED edges - model-reasoned connections that need verification._
- **Should `02 Code discovery` be split into smaller, more focused modules?**
  _Cohesion score 0.06621004566210045 - nodes in this community are weakly interconnected._
- **Why does `22 Recompilation frameworks and other console recompilers` connect `00 Overview and design decisions` to `01 Loading: package, modules, image`, `02 Code discovery`, `03 Decoding and instruction semantics`, `04 Mid IR and passes`, `05 Code generation and ABI`, `06 Runtime and guest model`, `07 Floating point`, `08 OS reimplementation (HLE)`, `09 GPU and shaders`, `10 Hooks, patches and mods`, `11 Build, caching and PGO`, `12 Testing and verification`, `13 Distribution and launcher`?**
  _High betweenness centrality (0.075) - this node is a cross-community bridge._