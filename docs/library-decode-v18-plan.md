# V18 development screen

Baseline: `e709816` (same decoder source as the frozen v17 `4ac77c2`).
The v16 validation and final release test partitions are spent. They may
describe existing gaps but cannot supply independent promotion evidence.

First screen: specialize small dynamic blocks using an 8-, 9- or 10-bit
literal/length root, retaining the 11-bit path for blocks with at least
1024 compressed bytes remaining. Keep allocations for both shapes so mixed
calls do not discard reusable tables. Code-length/distance tables and public
Huffman behavior remain unchanged; long codes keep checked subtables.

Use only the restored v11 four-file training pool and v15 13-case small pool.
For each width, build identical Rust 1.88 release workers, preserve the source
patch and binary hashes, then screen against the fixed v17 binary. Use the
batched timer, three rotated sessions, three encoder lineages at level 6,
raw and gzip, reused state/output. Minimum sample time: 50 ms. Run identical
binary A/A controls before selection. Evaluate paired ratios and per-file
results, not just pooled throughput.

Keep a candidate only if small-pool raw median improves by at least 3%, with
no bulk raw/gzip median regression over 3% on either architecture. Investigate
per-file regressions over 5%; tiny-call changes also need absolute ns/call
because ratios there have a noisy denominator. A retained candidate receives
five-session final measurements on both architectures, exact scalar state
tests, full Lean differentials and bounded core/accelerator fuzzing.

The second candidate is multi-literal packed actions in the bulk loop, screened
separately against whichever small-table candidate is retained. Its table
construction cost and per-file regressions must be counted.

The initial small-root screen rejected every width (small raw medians
-0.11%, +1.17%, +0.82% for 8/9/10 bits). Root 8 regressed `inter-1k` raw by
8.7%. Restore the v17 table widths. Next screen reuse of the real 64-bit
lookahead across multiple code-length symbols, preserving each scalar cursor
commit and using a conservative 14-bit guard. Apply the same small-pool and
bulk screening rules, without changing corpus membership or weighting.

Before changing packed-table format, screen two 16-byte safe copies for
distances >=16, keeping eight-byte copies for shorter distances and the same
264-byte initialized guard. Compare against the cached-header candidate so
its contribution is isolated. Keep a bulk change if real-pool raw paired
median improves >=2% or pooled throughput >=3%, with no small median regression
over 2% and investigation of any file regression over 5%, on both hosts.

The copy candidate failed the ARM screen: real raw paired +0.84%, pooled
-0.17%; gzip paired -0.50%, pooled -0.82%. Restore the original copy path.
The cached-header candidate passes the ARM small screen (+5.58% raw, +4.95%
gzip), with positive bulk medians. The x86 screen is +2.78% raw / +3.33% gzip
on small inputs and no bulk regression. Carry only cached headers into the
five-session development final and correctness/fuzz gates.

Before a new independent evaluation, lock new upstream source identities,
licenses, derivations, workload bands and a frozen candidate. Do not reuse
the spent test partition for an independent claim or change the existing
both-reference decision rule to turn a failed result into a pass.
