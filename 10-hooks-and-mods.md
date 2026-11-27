# Changing the game: hook sites, patches and mods

**Problem.** A port needs changes (widescreen, high frame rate, menus, skips, bug fixes). Patching the lifted output
text is fragile: when the lifter changes, a text patch silently stops matching.

## Hook sites as data, inserted as IR edits

- A **hook site** is written twice: its **definition** (what it is, its form, its callback's arguments; same in every
  game build: `game/sites/sites.toml`) and its **location** per game build (`game/sites/<build id>/locations.toml`).
  A new game build needs only a new locations file.
- **Found by instructions, never by guess**: a signature (a few instruction words with masked bits), an anchor, or a
  fingerprint, resolved against the module's code and the lift plan. Found nowhere or more than once: the build stops
  naming the site (and its nearest misses).
- **Forms**: code at function entry, before/after an instruction, replacing one, at a conditional branch, wrapping a
  function (return sites). Each form becomes **mid IR edits** (`edits` crate, a small statement language `Stmt`/`Expr`)
  written in by the function builder as it builds the function.
- **Callbacks** are plain C functions in `game/` (`hos_site_on_<ident>`), with a flag byte and callback slot per site
  (`game/sites.def`), so a feature can be switched at run time.
- Each function's edits have their own cache key: one site's change relifts only the functions it lands in.
- Tables hold only names, offsets and a few masked words: no game code, so they can be published.

## Other change mechanisms

- **Supported-build patches** for what no site form expresses (output size, HUD wrapper), each found by its instruction
  shapes.
- **Entry hooks** (`ENTRY_HOOK_SYM`): host replacements of SDK functions found by exported symbol.
- **Mods**: file mods (romfs overlay), ExeFS patches (IPS, applied before relocation, refused where they clash with a
  site), cheats; ordered on an in-game Mods tab.

## Real case

142 hook sites placed; 103 functions changed by edits in the supported game build.
