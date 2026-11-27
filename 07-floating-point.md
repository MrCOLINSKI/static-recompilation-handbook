# Floating point: exact guest semantics on a different host FPU

**Problem.** ARM and x86 both do IEEE 754, but differ where it matters: NaN propagation and the default NaN (Arm
0x7fc00000 positive; x86 makes a negative one), flush-to-zero rules (Arm FPCR.FZ flushes inputs and outputs; x86
MXCSR's FTZ/DAZ differ in detail), half precision (FP16) support, estimate instructions (FRECPE/FRSQRTE are table-
defined), and fused multiply-add. Physics and animation diverge visibly if any of this is wrong.

## The float model (document what you do not model)

- Round to nearest-even always (FPCR.RMode not read); explicit roundings (FRINT*, FCVT* with rounding, FCVTXN's round
  to odd) are the instructions' own.
- FPCR.FZ and FPCR.DN read at each instruction from the context.
- Arm's NaN rules made explicitly: signalling NaN operand first (in operand order; a multiply-add's addend first),
  quieted, else the first quiet NaN; invalid operation without NaN gives the default NaN.
- FPSR cumulative exception flags not raised (QC, the saturation flag, is).
- FPCR.AHP and FZ16 not modelled: halves are IEEE and never flushed.

## Fast path + exact slow path

Each float op emits the host's IEEE op inline. Under the host's default MXCSR it is already the exact Arm result
unless the result is NaN or (with FZ) an operand/result is subnormal. A cheap check (`is.fpclass`) sends those rare
lanes to an out-of-line exact helper (`Op::Checked`, a helper per unit, `internal noinline cold`). Tests require both
paths to run.

## Narrow precision via wider precision (the double-rounding rule)

- **Theorem (Figueroa)**: for +, -, x, /, sqrt of p-bit inputs, computing in a q-bit format with q >= 2p+2 and
  rounding once more to p bits gives the correctly rounded result. Single (24 bits) >= 2x11+2, so FP16 arithmetic is
  done in single precision and narrowed. Exact.
- That theorem does **not** cover fused multiply-add or integer conversions. For those the reference recompiler uses
  **round-to-odd** (Boldo-Melquiond): compute in double (53 bits), make the result round-to-odd, then narrow to half once.
  Round-to-odd at q >= p+2 bits makes the final rounding correct.
  - FMA of halves: the product of two halves (22 bits) is exact in a double; the sum's error is exact by **TwoSum**
    (bv = s-p; av = s-bv; e = (p-av)+(q-bv)); if e != 0 and s is even, step s one ulp toward e. Then fptrunc to half.
  - Integer to half: <= 32-bit integers are exact in a double; a 64-bit integer >= 2^53 is cut to its top 53 bits with
    the dropped bits OR-ed into the lowest kept bit (a sticky bit = round to odd); scale by 2^-fbits (exact); narrow.
  - Half to fixed-point integer: half x 2^fbits computed in double (exact), then a saturating conversion.
- Pitfall: LLVM legalises an f16 `fma` on x86 (no AVX512-FP16) by promoting to f32, which rounds twice. Never emit a
  bare narrow fma; route it through a helper like `host_fma`.

## Estimates

FRECPE/FRSQRTE/FRECPX are defined bit-for-bit by the manual (8-bit tables, exponent arithmetic); implement them over a
generic format description (fraction width, bias) so one routine covers half, single and double.
