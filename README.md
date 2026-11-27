# Static recompilation handbook

How to build a static recompiler: translate a console game's machine code ahead of time into a native PC program,
then reimplement the console's operating system and GPU around it, so nothing is emulated at run time.

Six projects are covered, each read from its source code:
- **The reference recompiler** (files 00-18, the running example): AArch64 + Horizon OS + NVN2 on a Nintendo Switch 2
  title, lifted through its own IR to LLVM, native x86-64 + Vulkan. Files 15-18 have file:line references.
- **N64Recomp** (19): N64 MIPS to C, with RT64's display-list HLE renderer and mods recompiled at load time.
- **XenonRecomp** (20): Xbox 360 PowerPC to C++, with XenosRecomp's shader translation and a D3D-level GPU cut.
- **PS2Recomp** (21): PS2 Emotion Engine to C++, with interpreted vector units and IOP and a non-IEEE float model.
- **Frameworks and other consoles** (22): ReXGlue (Xbox 360 SDK), PSXRecomp (PS1), GB Recompiled (Game Boy), and a
  survey of a dozen more.
- **General binary lifters** (23): remill and rev.ng, the academic and industry contrast.

## Start here

| If you want to... | Read |
|---|---|
| See the whole pipeline and the key design decisions | `00-overview.md` |
| Compare how different recompilers solve each problem, and choose for a new target | `24-comparison.md` |
| Build your own recompiler, step by step | `14-replication-checklist.md` |
| Know exactly how the reference recompiler's code works | `15-code-walkthrough.md` (runtime, control flow, boot, HLE, threads), `16-gpu-walkthrough.md` (GPU command replay, shaders), `17-lifter-internals.md` (semantics, sync, splitting, hooks), `18-loader-and-host-internals.md` (package and module formats, setjmp, sync objects) |
| Learn one other recompiler | `19-n64recomp.md`, `20-xenonrecomp.md`, `21-ps2recomp.md`, `22-frameworks.md`, `23-binary_lifters.md` |
| Understand one stage | `01`-`13` (one file per stage, listed below) |
| Explore connections | `graphify-out/graph.html` (open in a browser) |
| Ask a question | `graphify query "<question>"` from this folder |

## The graph (`graphify-out/`)

- **Two axes.** A **stage backbone**: 14 stage nodes (`stage_loading`, `stage_gpu`, ...) chained in pipeline order by
  `feeds_into`, every node `part_of` its stage; the communities *are* the stages, so the HTML colours by stage. And a
  **project axis**: a hub per recompiler (`project_n64recomp`, `project_xenonrecomp`, ...), every node `part_of` its
  project.
- Every node has a **`kind`** (`mechanism`, `data_structure`, `contract`, `rule`, `code_location`, `component`,
  `problem`, `metric`, `tool`, `document`, `stage`, `project`), a **`project`**, and a **`rationale`** with the facts
  (sizes, layouts, why). `source_location` gives the file:line in that project's repository where known.
- **Shared concepts** use canonical ids (`concept_guest_memory_window`, `concept_delay_slots`,
  `concept_big_endian_memory`, ...), so every project's view of a problem meets in one node. Projects link their
  mechanisms to them with `implements` (same idea) or **`alternative_to`** (same problem, solved another way).
- Edges are EXTRACTED (stated in the text) or INFERRED (with a confidence score); treat INFERRED as leads.
- `GRAPH_REPORT.md`: the most connected nodes, surprising connections, suggested questions, every stage's members.

| # | Stage | Notes file |
|---|---|---|
| 00 | Overview and design decisions | 00-overview, 14-replication-checklist, 24-comparison |
| 01 | Loading: package, modules, image | 01-loading-and-image, 18-loader-and-host-internals |
| 02 | Code discovery | 02-code-discovery |
| 03 | Decoding and instruction semantics | 03-decoding-and-semantics, 17-lifter-internals |
| 04 | Mid IR and passes | 04-ir-and-passes |
| 05 | Code generation and ABI | 05-codegen-and-abi |
| 06 | Runtime and guest model | 06-runtime-and-guest-model, 15-code-walkthrough |
| 07 | Floating point | 07-floating-point |
| 08 | OS reimplementation (HLE) | 08-os-hle |
| 09 | GPU and shaders | 09-gpu-replay-and-shaders, 16-gpu-walkthrough |
| 10 | Hooks, patches and mods | 10-hooks-and-mods |
| 11 | Build, caching and PGO | 11-caching-and-determinism |
| 12 | Testing and verification | 12-testing |
| 13 | Distribution and launcher | 13-distribution-and-legal |

Files 19-23 each cover all stages for one project; their nodes carry their own stage.

## Commands

```powershell
graphify query "how do recompilers handle big-endian memory"   # answer from the graph
graphify path "Delay slots" "Code discovery"                    # how two concepts connect
graphify explain "Exclusive monitor"                            # one node in plain language
graphify export html                                            # redraw graph.html
```

To add knowledge: write a new numbered `.md` here, extract it into `graphify-out/.graphify_chunk_NN.json` following
`tools/extract_spec.md` (every node needs `stage`, `kind` and `project`), then run `python tools/build_graph.py` and
`graphify export html`. `build_graph.py` rebuilds from the chunk files present, merges duplicate concept ids listed
in its `ALIASES`, and adds the stage and project hubs.

## Known gaps

- Static reading only: none of the projects was built or run, and no game was booted.
- Each project note says which claims come from code, docs or inference ([code] / [docs] / [inferred]).
- Large subsystems were read at their entry points and main loops, not line by line (the reference recompiler's GPU
  replay, RT64's shader generator, XenonRecomp's 13,000-line switch-table configuration).
- Not covered in depth: GameCube/Wii (DolRecomp, gcrecomp), SNES, and newer consoles beyond the survey in 22.
