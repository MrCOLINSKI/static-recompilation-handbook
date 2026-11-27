# Distribution: build on the user's machine, from the user's copy

**Problem.** The recompiled program is a derivative of copyrighted code and assets. Distributing it is not an option.

## The model

- The repository holds **no game code, data, keys or executables**, and nothing derived from them (hook tables hold
  only names, offsets and masked instruction words; profiles only addresses, hashes and counts).
- The user supplies their own dump; the **builder runs locally**: reads the dump in place, lifts, compiles, writes a
  game folder. Generated code, shader caches and saves never leave the PC.
- A **launcher** (the launcher: .NET/Avalonia in v1.3, being rewritten in Rust/Slint) checks the dump's version,
  downloads the builder release, runs `prepare` (build) and `start` (play) as described by `recomplauncher.json`,
  handles updates (stable/nightly channels), profiles, saves (imports from emulators and an earlier fork), mods.
- **Release builder**: one self-contained file per platform carrying sources, assets, prebuilt objects (e.g. the Rust
  staticlib) and pinned build tools (llvm-mingw, SDL, headers), unpacked to a cache on first use. Tool archives are
  pinned by SHA-256 in `tools.lock`.
- Licence: GPL-3.0-or-later (inherits an earlier fork, Eden, suyu); vendor SDKs (DLSS, FSR 4, XeSS) are downloaded at build
  time only with the user's licence acceptance, never bundled.

## Practical lessons from running it on Windows

- Keep work paths short: Windows' 260-character limit breaks the MSVC linker in deep folders.
- The pinned Rust toolchain version must be the active one for every cargo call the builder makes
  (`RUSTUP_TOOLCHAIN`).
- The tool installer needs a `zstd` program (only `-dc --long=27` is used); a decompress-only one can be built from the
  vendored zstd decoder.
