# V24: specialize literal fall-through by batch driver

Baseline `c0c4c3a` retains v22 runtime source (`729027f`). V23's shared fall-through
improved x86 accelerator raw +6.24% and regressed core raw -7.44%; it is rejected.
Test one private compile-time specialization: `decode_batch` receives a const
boolean. Ordinary `decode_tokens` selects fall-through; initialized-output
`decode_tokens_initialized` selects the original next-iteration control flow.
No new public hook, runtime policy field/check or CPU detection is introduced.
Fresh/core gzip/accelerator legacy batches share the new path and must all pass
their guards; no claim of backend isolation follows merely from the const flag.

Use the v23 fall-through exactly: after 1–2 literals, check the updated 264-byte
output and eight-byte input guards, refill without moving logical position,
then enter existing nonliteral dispatch. Three-literal groups still loop.
In false mode, early exits return through the original loop. Keep copies,
tables, lookahead, scalar fallback, API/limits/errors, safe no_std core, zero
runtime dependencies and all persistent decoder fields unchanged.

Use only unchanged v11 four-file and v15 thirteen-case development pools. All
old independent corpora are spent. Build/save baseline and candidate workers
in the same checkout/target path per host, Rust 1.88 release, identical flags.
Freeze source before timing. Compare both driver modes with the canonical
scalar decoder for exact result/cursor/prefix, 0..5 literal runs, terminal
literals/EOB, all bit offsets, truncations and output/refill boundaries. Keep
the existing stale-output, mixed-block, long-code and copy-boundary checks.
Before the primary screen, retain x86 initialized-driver disassembly from both
frozen workers and compare normalized instructions. This diagnoses isolation;
instruction identity alone does not satisfy or replace the timing guard.

Primary screen: two-session identical-worker x86 A/A >=20 ms, then core and
accelerator real-file raw/gzip screens, three sessions >=50 ms, three encoders
at level 6, rotated serial methods, reused state/output, CPU 1. If either A/A
paired aggregate is outside [-2%, +2%], retain it and repeat once; the repeat
must be inside the interval to continue. No candidate-dependent selection.

Promotion requires x86 accelerator real raw paired median >=+2% and nonnegative
pooled raw speedup. Core raw/gzip and accelerator gzip paired medians must be
>=-2%. On failure archive/restore; do not try other flag placements or layouts
in this study. No counter diagnostic is needed to override or repeat this gate.

If it passes, run the v22 context/pool protocol with v24 labels: both backends
on ARM real and both hosts' small/fresh contexts, three sessions >=50 ms and
A/A controls for newly used contexts/pools, paired raw/gzip guards >=-2%.
Investigate file medians below -5%, including paired absolute tiny latency.
Then five-session reused real/small finals on both hosts, applying the same
accelerator promotion/core/backend guards. Keep all observations.

A retained implementation requires both workspace test/clippy configurations,
format, Rust/Lean/zlib and framing differentials, all ten ARM fuzz targets plus
x86 reuse/inflate/differential/accelerator, package/no_std consumers, linked
size and source/patch/binary/timing receipts. Rejecting restores exact v22
source and verifies all five saved baseline worker hashes on each host. This
development study does not extend v18's independent performance evidence.
