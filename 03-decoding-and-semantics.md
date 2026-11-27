# Decoding and instruction semantics

**Problem.** Every guest instruction must be translated to host operations that give *bit-identical* results: the same
registers, flags, memory and exceptions the real CPU would produce. Approximate semantics cause bugs that surface
hours into a game.

## Decoder

- One 32-bit word to a typed instruction (`Insn`) following the architecture manual's encoding tables (Arm ARM C4.1).
- Decode **exactly the target CPU's feature set** (Cortex-A78C at EL0: Armv8.2-A + LSE atomics, RCpc, FlagM, PAuth,
  CRC32, FP16, RDM, dot product, AES, SHA, PMULL). Words needing absent features (SVE, MTE, SME...) are `None`.
- **Verify the decoder against a reference disassembler**: the reference recompiler's decoder prints exactly llvm-mc's text
  (`-M no-aliases`) and is checked word-for-word against it over random words in every encoding group.
- Each instruction reports its control-flow effect (`Flow`: next, jump, conditional jump, call, return, indirect) for
  discovery.

## Semantics

- Written **from the architecture manual's pseudocode**, as IR over the guest state (registers, flags NZCV, vector
  registers, FPCR/FPSR, TPIDR_EL0).
- Where the manual leaves a choice to the system, follow the **host model** and document it: pointer authentication is
  the identity (PAC/AUT/XPAC do nothing), counter frequency and cache/ZVA sizes are constants, the exclusive monitor is
  the runtime's.
- **Faults instead of failure**: `Fault::Undefined` (truly undefined at EL0) and `Fault::Unsupported` (not covered yet).
  Both become a **trap** at that address: the build succeeds, the guest stops only if it reaches the word. The lift
  log counts unsupported forms so coverage gaps are visible. After FP16 completion, the reference recompiler has no uncovered
  decodable instructions.
- **Flags as values**: NZCV is computed as SSA values and written back only when needed.
- **System registers**: MRS/MSR of what EL0 may touch (NZCV, FPCR, FPSR, TPIDR_EL0, counters, DCZID_EL0); DC ZVA as
  eight 8-byte stores of the 64-byte block.

## In the reference recompiler

Crates `a64` (decoder) and `sem` (semantics: `int.rs`, `mem.rs`, `simdmem.rs`, `sys.rs`, `fp.rs`, `fpscalar.rs`,
`fpfast.rs`, `simd.rs`, `crypto.rs`). Tests: every decoded word must lower to IR the verifier accepts (random sweeps
of ~1 million words); values are checked against Unicorn (see 12-testing).
