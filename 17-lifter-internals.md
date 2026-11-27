# Lifter internals: semantics, sync, splitting, hook resolution (verified in source)

Read from the reference recompiler's source on 2026-11-27. Complements 15-code-walkthrough (control flow, ABI) and 07-floating-point.

## Integer semantics (`builder/crates/sem/src/int.rs`)

- Written from the Arm ARM pseudocode per form; widths: `sf` selects X (i64) or W (i32).
- **Flags**: `add_with_carry(a, b, carry, setflags)` (int.rs:198): result = a + b + carry; when setting flags, C comes
  from the carry-out of the sum computed at **double width** (i64 -> i128), V = sign of `(a ^ r) & (b ^ r)` (operands
  had one sign, result the other), N = sign bit, Z = result == 0. Subtraction is addition of the inverted operand with
  carry 1 (C = no borrow = `a >= b` unsigned). Flags are SSA values written to the `Flag` locations; a later read in the
  same block is forwarded by `simplify`, so most flag computations vanish.
- Logical immediates: `DecodeBitMasks` implemented exactly (int.rs:15), tested against the manual's definition.
- Conditions (`Sem::cond`, lib.rs:307): the 16 condition codes as boolean expressions over N, Z, C, V.

## Memory semantics (`builder/crates/sem/src/mem.rs`)

- Every access computes an `Address { at, writeback, stack }`; pre/post-index writebacks update the base register.
  `stack` (base is SP) means the store emits **no page mark** (the GPU never reads the stack).
- Plain loads/stores -> `Op::Load` / `Op::Store` + `Op::Mark` for guest stores.
- **Ordered** (LDAR, STLR, LDLAR, STLLR) -> seq_cst loads/stores; a release store marks its page even through SP.
  `LDAPR` -> acquire load.
- **Exclusives** (LDXR/STXR/LDXP/STXP) -> `Op::Ldxr` etc. -> runtime `recomp_ldxr/stxr` (value-based CAS, see
  15-code-walkthrough §3). `CLREX` -> `Op::Clrex`.
- **LSE atomics** (LDADD, LDCLR, LDEOR, LDSET, LDSMAX/MIN, LDUMAX/MIN, SWP) -> `Op::AtomicRmw{op, SeqCst}` (CLR is AND
  with the inverted value) + mark; CAS/CASP -> compare-exchange.
- Barriers DMB/DSB/ISB -> `Op::Fence` (seq_cst fence). Pointer-authenticated loads (LDRAA/LDRAB) ignore the PAC.
- System (`sys.rs`): CFINV inverts C; SSBS no-op; DAIF/SPSel/PAN/UAO undefined at EL0; NZCV, FPCR, FPSR, TPIDR_EL0,
  counters, DCZID_EL0 readable; DC ZVA zeroes a 64-byte block as eight 8-byte stores.

## Register sync (`builder/crates/llvm/src/sync.rs`)

Guest state lives in the context between functions and in one `alloca` slot per location inside one (LLVM promotes
slots to registers). Syncing every location at every call is correct but costly, so two dataflow passes decide:
- **dirty** (forward, may): slots that may hold a value the context does not, written since the last sync. Only these
  are **spilled** before a call, SVC, return, tail call, trap or indirect jump.
- **read** (backward, may): slots read before being written (by a `Get` or a later spill). Only these are **reloaded**
  at entry and after a call.
- A guest call preserves the callee-saved X19-X29 and SP (AAPCS64), so only X0-X18 and X30 are reloaded after it; an
  SVC or a host call with the context preserves nothing. Fast-path float helpers are pure and sync nothing.

## Function splitting (`builder/crates/passes/src/split.rs`)

- Why: clang's time grows super-linearly with one function's size (a single 25 MB guest function took longer than
  every other unit together).
- Cost model: instructions + blocks + `SYNC_WEIGHT` (40) per state-exposing op.
- Cuts: blocks in address order cut into runs of about a target piece cost, each cut moved (within half a piece) to
  where the fewest edges cross; a back edge counts `BACK_WEIGHT` (8) times a forward one, so loops stay whole.
- An edge between pieces is a tail call: spill what may differ, put the target entry block's index in `Ctx.piece`,
  `musttail` into the piece, which reloads what it reads. The original symbol becomes a trampoline; pieces are
  `<symbol>.p<n>`. Exact because no SSA value crosses a block (only guest state does).

## Hook site resolution (`builder/crates/sites/src/resolve.rs`)

- **Never placed by guess**: each site must be found **exactly once** or the lift stops naming it (and, for a
  signature found nowhere, its nearest misses).
- `resolve`: from the module's code alone - a signature (a few instruction words with masked bits/nibbles) or an
  offset into another site's function.
- `locate`: with the lift plan - a function by another site's (`in`) or by a fingerprint; a point inside it by an
  anchor (instruction words, a call target, a vtable call, a referenced string), each unique.
- Placed sites become per-function `FunctionEdits` (see 10-hooks-and-mods), each with its own cache key.
