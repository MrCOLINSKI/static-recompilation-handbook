# GPU walkthrough: from an NVN call to a Vulkan draw (verified in source)

Read from the reference recompiler's source on 2026-11-27. Paths relative to the repository. This is the Switch 2-specific half: the
game drives an NVIDIA Ampere-class GPU through NVN2; the PC has some Vulkan 1.3 GPU.

## 1. Recording: NVN calls become a host-side command stream (`host/nvn_native.c`, `gpu/render/rx_nvn.h`)

- The game gets NVN entry points from `nvnBootstrapLoader` / `nvnDeviceGetProcAddress`; each returned proc is a
  **host call** (a fake guest address at 0x06000000+16*i, see 15-code-walkthrough §8), so the game's indirect calls
  through its proc table land in `NV(name)` host functions. Arguments come from guest registers (x0-x7, floats v0-v7);
  pointers are guest addresses.
- **Objects with semantics live in place** in the game's object memory, tagged with magic numbers
  (`NVN_MAGIC('Q','U','E','U')`): device, memory pools, buffers, textures, samplers, descriptor pools, queues,
  windows, syncs, events, command-buffer memory.
- **State and GPU work are recorded**: each command-buffer call appends a record `{u32 op, u32 size}` + payload to
  host memory. The opcode set (`rx_nvn.h:151`, about 50 ops): control (END, JUMP, BEGIN, CALL), CPU-visible side
  effects (SIGNAL_EVENT, REPORT_COUNTER, COPY_B2B, UPDATE_UB, CLEAR_BUF), render targets/clears, viewport/scissor/depth
  range, BIND_PROGRAM/STATE/VATTR/VSTREAM/VBUF/UBO/SSBO/TEX/SAMP/IMG/BUFS, DRAW, DRAW_IDX, DRAW_INDIRECT, DRAW_MESH,
  DISPATCH(_INDIRECT), BARRIER, copies buffer<->texture<->texture, WAIT_EVENT (cross-queue), PUSH_CONST.
- **Deferred binds**: some binds keep the game's handle array address (`src`) and are read at submit, because games
  fill texture tables and constant pools for a frame just before its submit and rewrite them just after.
- A function never seen called **stops the game with its name** (no silent wrong result).
- GPU addresses: identity with guest addresses for ordinary pools; sparse (virtual) pools get addresses above 4 GB
  with a 64 KiB page table (`nvn_gpu_host/guest/read/write`).
- Texture storage is Tegra block-linear (`host/nvn_layout.c`, after deko3d): GOBs, block height/depth per level.

## 2. Submit (`nvnQueueSubmitCommands`, nvn_native.c:2513 -> `submit_q`, gpu/vk/vk_replay.cpp:7900)

1. Copy the command-buffer handles; resolve deferred texture tables now (`resolve_deferred`).
2. Give up the virtual core (`hos_vcore_away`) - nothing in the replay runs guest code.
3. `submit_q`: on the game's thread, **`memory_capture_submit()`** copies every page the CPU wrote (the lifted code's
   `a64_dirty` marks, collected by `host->collect_written_in`) within the GPU-relevant ranges into a capture buffer.
   This is the console's view of memory at the moment of submit.
4. With threaded rendering (`RX_VK_ASYNC`): queue a `JOB_SUBMIT` (handles, queue, capture seq) for the render thread.
   Without: run it on this thread.

## 3. Replay (`submit_job`, vk_replay.cpp:3080; `replay`, vk_replay.cpp:1736)

- **Queues order each other with events.** If the submission's queue is blocked on a `WAIT_EVENT` not yet signalled,
  its **memory work runs now in submit order** (`submit_memory_work`) but its draws are queued in `later` and run when
  the signal comes (`schedule`). Otherwise `run_submit` replays it (rule 1: replaying in arrival order on one Vulkan
  queue causes flashes).
- `replay(cmd, state, p, end)`: a loop over records, a `switch (h.op)` (vk_replay.cpp:1754) that updates an `NvnState`
  (bound program, state blocks, buffers, textures, targets) and, for work ops, calls `draw()` / dispatch / copy.
  Writes the stream makes to memory happen **on the GPU timeline** (a CPU write at replay time would reach draws
  recorded before it). Uniform updates are written at the end of their recording and later draws bind a copy with
  the update (`ub_overlay`), so passes don't break for them.
- **Parts**: a submission's draws are cut into parts (first at 32 draws, then at the first pass end past 120, at most
  512) so the recorder thread can submit one part while the replay records the next.
- Each recording has two command buffers: one for texture uploads/layout changes submitted just before, one for the
  replay, so no render pass must end for uploads. Fences: one **timeline semaphore** value per submit = the NVN fence.

## 4. Draws (`draw`, gpu/vk/vk_draw.cpp:9050)

- Map NVN primitive to Vulkan topology (patches/unsupported logged and skipped).
- Resolve the render targets (`targets(s)`); a zero-sized target skips the draw.
- Feed temporal upscalers: the scene's color+depth+camera uniform (vertex UBO 0) are noted for DLSS / FSR / XeSS.
- **`program_for(state, kind, color_types)`** (vk_shader.cpp:2217) returns the translated program: a two-entry
  thread-local fast cache of the last picks (valid while the program serial, stage signature, binds, registrations and
  uniform generations, vertex attributes and target types match), else a keyed pick map, else translate.
- Pipelines: everything Vulkan 1.3 + `VK_EXT_extended_dynamic_state3` can take as dynamic state is dynamic; the rest
  is the pipeline key. Persisted in a `VkPipelineCache` file in the game folder's `cache/`.
- Descriptors: one push-descriptor set per program when it fits, in Eden's binding order; driver banks (c0, c2) and c1
  from the stream; user uniform/storage buffers point into the imported guest pools; textures are views of
  `vk_texture.cpp`'s images.
- Render passes stay open while the targets stay; clears after draws and read-after-write hazards get passes of their
  own (rule 5).

## 5. Memory: the GPU reads the game's memory in place (`gpu/vk/vk_memory.cpp`)

- Each NVN memory pool is **imported as host memory** (`VK_EXT_external_memory_host`) with one buffer over it, lazily
  on first GPU use (another title has ~2,400 pools; importing all at once took tens of seconds). A GPU address maps to (buffer,
  offset). GPU writes land in guest memory directly.
- Hot pools are **mirrored in VRAM** for speed. `mirror_sync(pool)` (vk_memory.cpp:4939) copies only pages written
  since the pool's last sync: per-page generation counters (`page_gen`), with whole clean 2 MB regions skipped by a
  region generation. Copies come **from the submit's capture**, not live memory (rule 2): games write next frame's data
  ahead of the GPU; reading live memory made the game's GPU-culled foliage vanish every other frame.
- Write-backs: render targets the CPU reads back (`nvnBufferInvalidateMappedRange`) wait for the part that writes
  them, then copy back. A memory check (`RX_VK_MEM_CHECK`) counts live reads, late pages and sync-over-GPU candidates.

## 6. Shaders: Ampere machine code to SPIR-V (`gpu/vk/vk_shader.cpp`, `gpu/vk/eden/shader_recompiler`)

- A stage's package: a **control section** in guest memory (0xd8 bytes; magic 0x98761234; code length +0x38; c1
  constants +0x40..+0x44; stage +0x56; workgroup size +0x58) and a **code area** in GPU memory (a 128-byte graphics
  header, the Ampere/SM86 instructions, then c1 constants).
- Pipeline: Ampere instructions **lowered to Maxwell** (`frontend/ampere/lower_to_maxwell`) -> Eden's
  `Maxwell::TranslateProgram` (control flow, IR) -> IR optimisation passes (Eden's + the reference recompiler's: fragment output guard,
  scene tonemap, simulated-turf pool) -> `Backend::SPIRV::EmitSPIRV` (via Sirit) -> `vkCreateShaderModule`.
- The translator's questions are answered from NVN state (an `Environment`): c0/c2 from the driver banks, c1 from the
  code area, user uniform buffers c3-c18 from guest memory, texture types from registered textures.
- All stages of a program share one `Backend::Bindings`, so descriptors share one set in Eden's order (per stage:
  uniform buffers, storage buffers, texture buffers, image buffers, textures, images).
- Mesh/task stages: `VK_EXT_mesh_shader`, or a compute fallback holding 32-lane warps (subgroup or workgroup memory
  per vendor/driver: `device_policy.h`). WMMA tiles where the GPU supports them.
- Shader caches keyed by the translator's source stamp + driver + GPU; a "shader preparation" pass pre-builds pipelines
  from recorded pipeline lists.

## 7. Presentation and frame pacing

Game threads: submit -> present held until the CPU's signal -> the game's frame wait (`nvnSyncWait` on the previous
present's fence) -> signal -> the render thread replays the frame in parts, recorder thread submits, presenter thread
waits the copy's fence and calls `vkQueuePresentKHR`. GPU timestamps (counter reports) are scaled to the guest's
19.2 MHz so the game's dynamic-resolution controller measures GPU time, not replay lag (rule 4).
