# Loading: from the dump to a memory image

**Problem.** The game ships as a package (Switch: `.nup`/NSP-like container holding `exefs` code modules and a `romfs`
data filesystem). Code modules are compressed (LZ4, ZBIC segments) and position-independent; they import each other's
symbols and the OS's. The lifter needs one flat, final memory image so that every address it reads is what the CPU
would see at run time.

## Techniques

- **Parse the container, verify the version.** Identify the exact build (the reference recompiler checks program id
  `0400486024DEC000`, update v131072, main's build id `e0f3ccfa...`). A recompiler supports exact builds: hooks and
  patches are per build.
- **Decompress code segments** (LZ4/ZBIC) into a work folder (`exefs/`).
- **Lay out modules as the real loader does.** The reference recompiler copies Eden's layout: rtld, main, subsdk0..9, sdk back to back
  from a code base (0x80000000 plus an ASLR offset), each module's .data end plus bss, page aligned. Matching an
  emulator's layout means addresses agree with emulator traces and with mods made for emulators.
- **Apply relocations** (RELATIVE, RELR, ABS64, GLOB_DAT, JUMP_SLOT; anything else stops the build) and **bind symbol
  imports** in module order, first definition wins.
- **HLE binding**: a symbol the host implements natively is hooked at its definition (an *HLE hook*); an unresolved
  import binds to a *trampoline* that stops with the symbol's name instead of jumping to 0.
- **Apply mods' code patches before relocation** (as emulators do: IPS-style ExeFS patches into main).
- **Code vs data**: an address is code only if 4-aligned and inside a module's `.text`. Everything else is data.
- Output: `image.bin` (the memory) + `image.json` (modules, segments, hooks, exports, init functions). The game
  loads `image.bin` whole at run time, so data addresses are identical to the console's.

## The romfs, read in place

The data filesystem (assets) is never copied: the builder writes an index of the user's package; at run time the
host's file system reads files straight out of the package (verified by size and SHA-256 of its table of contents),
with mod overlays taking precedence. Keeps disk use low and keeps copyrighted assets inside the user's own file.

## In the reference recompiler

Crates `game-files` (read stage: the .nup, romfs index, code modules, checks, mod patches) and `image` (layout,
patching, relocation, binding; reader for the lift). Rules: a read outside memory is `None`, never a panic; a
data-only patch needs no recompile, only a new `image.bin`.
