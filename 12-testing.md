# Testing a recompiler

**Principle.** Playing the game is the last check, not the first. Each layer gets a game-free test that compares it to
an independent reference.

## Layers and their references

- **Decoder vs a reference disassembler**: every random word in every encoding group must agree with llvm-mc on
  validity and exact text.
- **Structural IR checks**: every word the decoder accepts lowers to IR the verifier accepts (or a named fault);
  random sweeps of ~1 million words; the verifier refuses anything LLVM would reject or make poison.
- **Differential testing of semantics against an emulator** (Unicorn, its "max" CPU): random words lifted one per
  function (`builder dev words`), compiled with clang, run from random register/flag/vector/FPCR/memory
  states rich in NaNs, infinities, zeros and subnormals; Unicorn runs the same word from the same state; every
  register, flag, vector register, FPSR.QC and the memory page must match, and written pages must be marked. Plus
  fixed edge cases (divide by zero and by -1, compares at extremes, table lookups past the end) and **random sequences**
  lifted as one function so passes see more than one instruction. Fast and slow float paths must both be exercised.
  Known, documented exceptions only (host-model choices, emulator bugs).
- **Exact maths checks**: for numeric tricks (round-to-odd), compare against exact rational arithmetic, including
  constructed hard cases (products exactly halfway between representable values).
- **Synthetic game end to end**: the whole builder on a made-up program, run on the runtime.
- **Pass tests**: each pass on assembled (not game) functions; passes can be switched off to compare outputs.
- **Boundary tests**: no host file names a game symbol; menu ini keys frozen; key lists complete.
- **In-game**: input recordings replayed for reproducible routes; performance measured A/B against main; a memory
  check counting live reads, late pages; crash and bug reports from players.

## Rule

A fix lands as two commits: a game-free test that fails on main for the bug's reason, then the fix.
