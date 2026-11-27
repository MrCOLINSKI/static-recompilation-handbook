# Reimplementing the operating system (high-level emulation)

**Problem.** The lifted game calls into the guest OS (Horizon on Switch): system calls (`SVC`), IPC to services (file
system, input, audio, display, time, account), threads and synchronisation, memory mapping. None of that exists on
the host.

## Where to cut: the SDK boundary

- **Low-level** (implement every SVC and every IPC service): faithful but enormous.
- **High-level, at the SDK boundary** (the reference recompiler's choice): replace the SDK's OS-facing functions (`nn::fs`, `nn::hid`,
  `nn::os`, `nn::audio`, `nn::vi`...) with native `HLE(<mangled name>)` functions. The rest of the SDK - libc,
  `nn::util`, `nn::mem`, the graphics API's front end - is lifted like game code. Fewer, higher-level functions; the
  game's own allocators and containers keep working unchanged.
- **Binding**: at load, a symbol the host implements is hooked at its definition in the image (an HLE hook); the lifter
  emits a call to the host function there. An OS-facing import with no implementation gets a **generated stub that logs
  its first call**, so gaps show up in the log rather than as crashes. (Real case: 543 HLE functions, 22 NVN functions
  routed, 188 OS-facing imports stubbed.)
- Game-specific host hooks are gated on the game's **build id**, never on guest addresses alone.

## What the host provides (the reference recompiler `host/`)

- `hos_svc.c` (SVCs), `hos_thread.c` (threads on virtual cores), `hos_mem.c` (the 512 GB reservation and heap),
  `nn_os_sync.c` (mutexes, events, condition variables, with Horizon's semantics), `nn_fs.c` (files: dev overlay ->
  mods -> romfs read in place; saves to the user's profile folder), `nn_hid.c` / `pad_sdl.c` (input through SDL:
  controllers, keyboard, mouse, motion, rumble), `nn_audio.c` (audio output), `nn_vi.c` / `display.c` (window and
  display), `nn_nfp.c` (figure tags/NFC), `nn_applet.c`, `nn_codec.c` (Opus), `nvn_native.c` (the graphics API).
- POSIX/Win32 portability layer (`host/posix/`), crash records and reports, input recording/replay for reproducible
  testing, an in-game options menu.

## Game boundary

`host/` and `gpu/` know nothing about the game; everything game-specific lives in `game/` behind two headers:
`host/game_host.h` (what the host gives the game) and `game/game.h` (what the game gives the host). A test enforces
that no host file names a game symbol. This is what makes the OS layer reusable for the next title.
