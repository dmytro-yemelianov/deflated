# V22: isolate initialized output reuse in portable raw calls

Baseline `a6ac78c` retains production decoder `ae416b9`. V21's shared-loop
changes failed the accelerator guard; this study tests one isolated version
of its bounded-slice algorithm. Use only the unchanged v11 four-file and v15
thirteen-case development pools. All old independent corpora remain spent.

Leave `decode_reusing`, `decode_tokens`, fresh raw and gzip implementations
unchanged. Add a separate non-inlined portable block driver and initialized
batch helper. In the reusable core raw entry, dispatch once per call to this
driver only when old initialized output and the requested limit are each at
least 8192 bytes, and compressed input is at least 64 bytes. Those thresholds
permit a full existing batch region; other calls take the original driver.
The optional accelerator clears output before its inlined core raw entry,
selecting the original portable/BMI2 implementation without a new public API.

The isolated driver starts logical history at zero and uses v21 A's bounded
8-KiB output slices. Old initialized bytes are writable storage only. Stored,
compact-fixed and scalar-tail transitions truncate to produced output; commit
the canonical reader/output state on errors and clear public output on errors.
Keep the zero-dependency, no_std, safe core and existing public contracts. No
new persistent field, buffer or dependency. The extra internal code is an
explicit tradeoff; measure linked size if the candidate survives.

Build/save baseline and candidate workers in the same checkout/target path
on each host with Rust 1.88 release and identical flags. Before timing, compare
scalar result, bit position and partial output for poison/prefix storage, all
bit offsets, limits and truncations. Exercise the existing v21 public sequence
tests and the new dispatch boundaries (old length/limit/input length), errors,
release/recovery, and accelerator fresh/reused equivalence.

First run a two-session identical-worker x86 A/A control at >=20 ms, then the
candidate's x86 core/accelerator four-file screens: three rotated serial
sessions, three encoders at level 6, raw/gzip, reused state/output and >=50 ms
batched clocks, CPU 1. If the A/A aggregate paired raw/gzip median is outside
[-2%, +2%], repeat once and retain both observations; continuing requires the
repeat to be inside that interval. No candidate-dependent control selection.

Promotion requires x86 core raw paired median >=+2%, nonnegative pooled raw
speedup, and core gzip plus accelerator raw/gzip paired medians >=-2%.
If this fails, archive and restore immediately; do not try threshold or layout
variants in this study. Close initialized-output reuse as a current tuning
direction and return to history-copy/control-flow work.

If it passes, screen both backends on ARM real and both hosts' thirteen-case
small pools plus fresh calls (three sessions, >=50 ms), with paired raw/gzip
medians >=-2%. Investigate file medians below -5%, including absolute latency
for tiny calls. Run identical-worker controls for newly used pools/contexts.
Then five-session final core/accelerator real/small reused matrices on both
hosts. The same gates apply to finals. Preserve all exploratory observations;
no independent performance claim is extended from v18 to changed code.

A retained implementation needs both workspace test configurations/clippy,
formatting, Rust/Lean/zlib and framing differentials, bounded fuzzing of all
ten ARM targets and x86 reuse/inflate/differential/accel targets, package and
no_std consumers, linked-size checks and replayable timing/source/patch/binary
receipts. Keep an unsuccessful patch and correctness logs as negative evidence.
