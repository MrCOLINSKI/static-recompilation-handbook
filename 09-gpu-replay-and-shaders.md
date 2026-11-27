# Graphics: reimplementing the GPU API, replaying command streams, recompiling shaders

**Problem.** The game drives a console GPU through a console API (NVN2 on Switch 2, an NVIDIA Ampere-class GPU) and
ships GPU machine code shaders (SM86). The host has a different GPU and a different API (Vulkan).

## Architecture

- **API reimplemented over guest memory in place** (`host/nvn_native.c`): API objects live wherever the game allocated
  them; command buffers record an **op stream** (`gpu/render/rx_nvn.h`) instead of GPU commands.
- **Replay on the host API**: at each queue submit, the op stream goes to the renderer (`gpu/vk`, a separate library)
  which replays it on Vulkan 1.3. Interface `VkHost`/`VkRenderer` with a version that both sides must match.
- **Memory sharing**: guest memory pools imported into Vulkan (`VK_EXT_external_memory_host`) and mirrored in VRAM;
  CPU writes are tracked by **page marks** from the lifted code, so only dirty pages are re-uploaded.
- **Shaders**: guest SM86 programs translated to SPIR-V by Eden's shader recompiler (decode guest shader ISA -> IR ->
  SPIR-V via Sirit). Mesh/task programs use `VK_EXT_mesh_shader` (or a compute fallback). Warp-size assumptions (32
  lanes) handled per vendor. Pipelines are cached and pre-compiled ("shader preparation") from recorded pipeline lists.
- **Threads**: the game's threads record; a render thread replays every command buffer; a recorder thread makes the
  driver calls; a presenter thread presents.

## Rules learned the hard way (from an earlier recompiler)

1. Honour cross-queue event waits; replay each submission only as far as its waits allow (else flashes).
2. **Nothing the replay reads comes from live guest memory**: games write next frame's data ahead of the GPU, so the
   replay reads submit-time captures of the written pages.
3. Texture/sampler registrations are queued in order with submits, never applied out of band.
4. GPU timestamps (counter reports) drive the game's dynamic resolution, scaled to the guest's 19.2 MHz ticks, or the
   controller sees replay lag and drops resolution to its floor.
5. Clears after draws, and draws that sample a target their pass wrote, get their own render passes (hazards).
6. The CPU saturates first; never add helper threads by default without measuring.

## Frame pipeline

Game submits -> present held until CPU signal -> game waits on previous present's fence -> signal -> render thread
replays in parts (120-512 draws), recorder submits -> presenter presents. A frame is a ring: G(k-1) releases the
frame wait.

## Extras built on top

Any resolution and aspect ratio (HUD kept in place), high frame rates (game-side hooks), upscalers (DLSS, FSR 3.1/4,
XeSS) and frame generation, device policy per GPU vendor/driver (`gpu/vk/device_policy.h`), a memory budget arbiter.
