# Static recompilation handbook

How to build a static recompiler: translate a console game's machine code ahead of time into a native PC program,
then reimplement the console's operating system and GPU around it, so nothing is emulated at run time.

The notes are general, with one working open-source recompiler as the running example ("the reference recompiler":
AArch64 + Horizon OS + NVN2 on a Nintendo Switch 2 title, lifted to native x86-64 + Vulkan). Files 15-18 were written
from reading its source code directly, with file:line references into its repository.

## Start here

| If you want to... | Read |
|---|---|
| See the whole pipeline and the key design decisions | `00-overview.md` |
| Build your own recompiler, step by step | `14-replication-checklist.md` |
| Know exactly how the code works (mechanisms, layouts, file:line) | `15-code-walkthrough.md` (runtime, control flow, boot, HLE, threads), `16-gpu-walkthrough.md` (NVN -> Vulkan, shaders), `17-lifter-internals.md` (semantics, sync, splitting, hooks), `18-loader-and-host-internals.md` (.nup/NSO formats, setjmp, sync objects) |
| Understand one stage | `01`-`13` (one file per stage, listed below) |
| Explore connections | `graphify-out/graph.html` (open in a browser) |
| Ask a question | `graphify query "<question>"` from this folder |

## The graph (`graphify-out/`)

- **395 nodes, 1,377 edges.** Organised on a **stage backbone**: 14 stage nodes (`stage_loading`, `stage_gpu`, ...)
  chained in pipeline order by `feeds_into`, and every other node linked `part_of` its stage. The graph's communities
  *are* the stages, so the HTML colours by pipeline stage.
- Every node has a **`kind`**: `mechanism`, `data_structure`, `contract`, `rule`, `code_location`, `component`,
  `problem`, `metric`, `tool`, `document`, `stage`. Its **`rationale`** holds the facts (sizes, layouts, why).
  `source_location` gives the reference recompiler's file:line where known.
- Shared concepts use canonical ids (`concept_page_marks`, `concept_round_to_odd`, ...) so every file's view of a
  concept meets in one node. `concept_four_contracts` is the core: one context struct, one function signature, guest
  address = host address - constant, host stack = guest stack.
- Edges are marked EXTRACTED (stated in the text) or INFERRED (with a confidence score); treat INFERRED as leads.
- `GRAPH_REPORT.md`: the most connected nodes, surprising connections, suggested questions, every stage's members.

| # | Stage | Notes file |
|---|---|---|
| 00 | Overview and design decisions | 00-overview, 14-replication-checklist |
| 01 | Loading: package, modules, image | 01-loading-and-image, 18-loader-and-host-internals |
| 02 | Code discovery | 02-code-discovery |
| 03 | Decoding and instruction semantics | 03-decoding-and-semantics, 17-lifter-internals |
| 04 | Mid IR and passes | 04-ir-and-passes |
| 05 | Code generation and ABI | 05-codegen-and-abi |
| 06 | Runtime and guest model | 06-runtime-and-guest-model, 15-code-walkthrough |
| 07 | Floating point | 07-floating-point |
| 08 | OS reimplementation (HLE) | 08-os-hle |
| 09 | GPU: NVN replay and shaders | 09-gpu-replay-and-shaders, 16-gpu-walkthrough |
| 10 | Hooks, patches and mods | 10-hooks-and-mods |
| 11 | Build, caching and PGO | 11-caching-and-determinism |
| 12 | Testing and verification | 12-testing |
| 13 | Distribution and launcher | 13-distribution-and-legal |

## Commands

```powershell
graphify query "how does an indirect call find its target"     # answer from the graph
graphify path "Code discovery" "Vulkan"                         # how two concepts connect
graphify explain "Exclusive monitor"                            # one node in plain language
graphify export html                                            # redraw graph.html
```

To add knowledge: write a new numbered `.md` here, extract it into `graphify-out/.graphify_chunk_NN.json` following
`tools/extract_spec.md` (every node needs a `stage` and a `kind`), then run `python tools/build_graph.py` and
`graphify export html`. (`build_graph.py` rebuilds from the chunk files present, so keep or regenerate the others.)

## Known gaps

- Nothing here was observed running: the game was never booted, so this is static reading (docs + code).
- GPU code (`vk_replay.cpp`, `vk_draw.cpp`, `vk_memory.cpp`, Eden) was read at its entry points and main loops, not
  line by line; same for the 543 HLE functions as a set.
- The reference recompiler-specific: other targets (MIPS/N64, PowerPC, x86 consoles) bring problems not covered (delay slots,
  self-modifying code, overlays, endianness).
