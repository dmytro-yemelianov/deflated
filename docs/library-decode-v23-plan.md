# V23: literal-to-nonliteral fall-through

Baseline `729027f` is the retained v22 portable raw decoder plus the original
shared fresh/gzip/accelerator loop. All old independent corpora are spent.
Use only unchanged v11 four-file and v15 thirteen-case development inputs.

V20's line-build profiles associate most sampled branch misses with literal /
match dispatch and literal-group exits. They are motivation, not an exact cost
budget for current v22. V19's added short-copy/length branches and paired table
actions failed; do not repeat those changes. Test one control-flow candidate:
after emitting one or two literals and looking up a nonliteral, refill in that
path and fall through to existing END/subtable/match dispatch. Avoid returning
through the outer literal test. A three-literal group still starts the next
iteration. Keep table formats, match-value extraction, lookup-before-copy
scheduling, word copies, small-distance handling and scalar fallback unchanged.

The fall-through must check the updated cursor against the existing 264-byte
output guard and the next input load against the existing eight-byte guard.
Refilling must not change logical bit position or consume a rejected token.
Preserve exact result, bit cursor, partial prefix, limits and stale-output
contracts. Add no unsafe code, buffer, field, CPU feature or dependency.

Build/save all five baseline and candidate workers in the same checkout/target
path on each host with Rust 1.88 release and identical flags. Freeze sources
before timing. First compare canonical scalar state over 0..5 literal runs
before matches/EOB, all offsets, byte truncations and output budgets around
264..267 and 8192, alongside the existing copy/initialized-storage tests.

Run a two-session x86 identical-worker A/A control (>=20 ms), then three-session
core and accelerator real-pool screens (>=50 ms): three encoders at level 6,
raw/gzip, reused state/output, rotated serial methods, CPU 1. If the A/A raw or
gzip median is outside [-2%, +2%], retain it and repeat once; continuing needs
the repeat inside that interval. No candidate-dependent control selection.

Diagnostic amendment, recorded after primary timing collection and before
paired analysis: collect a separate core-only fixed-work diagnostic
with the existing branch-screen controller: Go/Inter Python-zlib raw packets,
three rotated repeats, >=128 MiB decoded, CPU 1, startup-subtracted user cycles,
instructions, branches and branch misses, no multiplexing. This can describe
the transition change but cannot override the wall-clock gate. Keep it even
when the candidate is rejected; do not mix it with timed-worker runs.

Promotion requires at least one x86 backend's real raw paired median >=+2%
and its pooled raw speedup >=0. All core/accelerator raw/gzip paired medians
must be >=-2%. If this fails, archive and restore without layout/threshold
variants. Do not use gzip gains or counters to override a failed raw screen.

If it passes, use v22's regression/final runner protocol: both backends on ARM
real, both hosts' small inputs and fresh contexts, three sessions >=50 ms and
A/A controls for new contexts/pools; paired raw/gzip guards >=-2%. Investigate
file medians below -5%, including absolute tiny latency. Then five-session
reused real/small finals on both hosts with the same promotion/guard rules.
Retain all observations, including unsuccessful controls and screens.

A retained candidate needs both workspace test configurations/clippy, format,
Rust/Lean/zlib and framing differentials, all ten ARM fuzz targets plus x86
reuse/inflate/differential/accelerator targets, package/no_std consumers, linked
size and replayable source/patch/binary/timing evidence. No new independent
performance claim follows from development measurements. A rejected candidate
keeps its patch and correctness evidence; restore v22 exactly and verify saved
release worker identity on both hosts.
