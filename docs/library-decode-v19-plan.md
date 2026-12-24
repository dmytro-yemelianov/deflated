# V19: paired literal actions, development screen

Baseline is `eed0a5c`, whose decoder is the frozen v18 `ae416b9` source.
All v16/v17/v18 independent corpora are spent. Only the restored four-file
v11 and thirteen-case v15 development pools may drive this iteration.

Try two-literal actions in the existing 11-bit root without increasing its
eight-KiB size. A pair is allowed only when both complete literal codes fit
inside that root. Keep the first code width for the scalar/tail lookup; the
bulk lookup consumes the combined width. The fifteen-bit payload can hold
an arbitrary first byte plus a seven-bit second byte, so pair only second
literals below 128. Other literals retain ordinary actions. Subtables,
matches, end markers, code-length and distance tables keep their layout.

Build paired roots only when at least 16 KiB of compressed input remains
after the dynamic header. Rebuilding starts from ordinary actions, so reuse
must never retain stale pairs. Use two-byte padded stores and a one/two-byte
logical advance, within the existing initialized 264-byte output guard.
Scalar error cursors, partial output and limits must stay exact.

First run exact table/action and block-state comparisons. Then screen on
x86 using three rotated batched sessions, >=50 ms samples, level 6 from
zlib/zlib-ng/libdeflate, raw/gzip and reused state/output. Compare to immutable
v18 workers, with an identical-worker A/A control. Promote to ARM and the
small-pool screens only if x86 real raw paired median improves >=2% or
pooled throughput improves >=3%. Inspect every file regression above 5%.
Final acceptance needs small-pool and ARM real medians no worse than -2%,
and separate instruction/cycle screens supporting the hot-loop change.
Check core and runtime-BMI2 accelerator separately before acceptance.

A retained implementation receives five-session finals on both hosts,
exact scalar correspondence tests, full Lean differentials, both Rust test
configurations/clippy and bounded core/accelerator fuzzing. Preserve rejected
patches, hashes and complete observations. Do not relax thresholds after
seeing timings. Development gains do not extend v18's independent claims;
a new release claim needs a newly preregistered independent corpus.

The padded-store prototype failed the x86 real screen (-2.91% raw paired,
-12.42% pooled; `inter` -15.76%). Keep its patch and counters. Before changing
the table design, screen one explicit pair branch that retains the original
three-single-literal path. Apply the same x86 gate, not a new threshold.

If neither pair path passes, restore the original tables and loop. Screen a
separate short-length specialization: length indices 0..7 have no extras,
so use their stored base directly and compute extras only for indices >=8.
Length 258 may retain the general path. Keep distance extraction and the
tail decoder unchanged. The existing index field supplies the predicate;
there is no new table, allocation or CPU feature. Apply the same raw speed,
small/ARM regression and counter gates before keeping it.

The short-length extraction branch failed x86 raw (-4.71% paired), despite
+1.57% gzip. Restore it. One final x86-only copy screen keeps the first two
eight-byte copies and returns for lengths <=16, avoiding three unnecessary
word copies on short matches. Longer matches retain all five initial words
and the old continuation. Distances below eight are unchanged. The prior
ARM v9 result favored five words, so the extra branch is compiled out on ARM.
Use the same x86 gate and small-input guard; preserve exact copy/guard tests.
