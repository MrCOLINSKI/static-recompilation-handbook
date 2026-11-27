# The mid-level IR and its passes

**Problem.** Going straight from machine code to C or LLVM gives no good place to insert game changes, no guest-aware
optimisation, and output that changes whenever anything changes. A recompiler wants its own IR between the two.

## The IR (the reference recompiler's `mir`)

- One guest function = blocks of **typed SSA values over guest-state locations** (`Loc`: X0-X30, SP, NZCV flags,
  V registers, FPCR...). `Op::Get`/`Op::Set` read and write locations; `Load`/`Store` touch guest memory.
- **Key rule: no value crosses a block.** Anything flowing between blocks or between instructions is guest state in
  locations. Consequences: no phi nodes needed; inserting an edit (hook) or splitting a function can never break SSA.
  LLVM's mem2reg/SROA later turns the location traffic back into registers.
- **Guest memory is one flat window**; a store the GPU may read emits an explicit `Op::Mark` (page dirty mark), so a
  pass can merge marks. Stores through SP mark nothing (the stack is never GPU memory).
- **Backward edges poll** (`A64_POLL`): every loop back-edge checks a flag, so the host can preempt or stop a guest
  thread (cooperative scheduling for virtual cores).
- **Fast paths** are `Op::Checked`: a fast inline value plus a condition under which the exact answer comes from a pure
  out-of-line helper (used for floating point; see 07-floating-point).
- A **verifier** checks every rule and refuses anything LLVM would reject or turn into poison.

## Passes (in order)

1. **share_marks**: page marks of stores through one base register at constant offsets within one straight run
   (no call/SVC/fence/atomic between) spanning <= 4 KB merge into one mark.
2. **simplify**: forwarding (a location read after a write in the block is that value), sharing pure ops, removing dead
   writes and dead values. Forwarding stops at calls and SVCs (a call reads and writes everything).
3. **split**: a function too big for the compiler is cut at block boundaries into pieces (each its own function, edges
   between pieces become tail calls). Exact, because only guest state crosses a cut.

Rule: **a pass changes no behaviour**. Each can be switched off (`--no-simplify`, `--mark-each`) to compare.

## The function builder

Crate `lift`: turns one discovered function into mir, writing the planned **edits** (hooks, patches) in at the exact
instruction while it builds, so nothing ever matches lifted text. Then passes, then the LLVM writer.
