# V26: append a dedicated legacy batch helper

Baseline `18dccf5` retains v22 production source. V25's controlled diagnostic
supports a BMI legacy gain but cannot transfer it to production. Test one new
source arrangement: keep the original `decode_batch` signature/body and the
initialized driver untouched; ordinary `decode_tokens` calls a separate
`legacy_batch` containing v23's fall-through. There is no const-policy change
to the existing kernel and no new field, buffer, API, CPU detection or dependency.

Use a same-length call identifier replacement and insert the new helper after
all existing production functions, before tests. Assert that the entire old
production source prefix, including byte/line positions, is unchanged except
for that call identifier. This is an isolation invariant, not proof of timing:
additional monomorphizations, placement, callees and data can still change.
The added duplicate kernel is a maintenance/linked-size cost if retained.

Keep v23's actual fall-through: one/two literals followed by a nonliteral check
updated output/input bounds, refill without consuming a token and dispatch
END/subtable/match directly. Three literals return to the loop. Preserve copies,
tables, scalar behavior, errors, cursors, output limits and safe no_std core.
Compare both token drivers with canonical result/cursor/partial-prefix behavior,
literal-run boundaries, all offsets, truncations, poison storage and limits.

Only unchanged v11/v15 development pools; all prior independent corpora remain
spent. Build/save baseline and candidate workers in identical checkout/target
paths per host, Rust 1.88 release and identical flags. Freeze source before timing.
Primary x86 protocol: two-session identical-worker A/A >=20 ms, then core and
accelerator raw/gzip, three rotated serial sessions >=50 ms, three level-6
encoder lineages, reused state/output, CPU 1. If either A/A aggregate exceeds
[-2%, +2%], retain and repeat once; continuation needs the repeat within bounds.

Promotion requires accelerator real raw paired median >=+2% and pooled raw
speedup >=0. Core raw/gzip and accelerator gzip paired medians must be >=-2%.
Failure archives/restores immediately; do not try other names, locations or
layouts in this study. Assembly or diagnostic gains do not override the gate.

If it passes, use the v22 context/pool protocol with v26 labels: both backends
on ARM real and both hosts' small/fresh contexts, three sessions >=50 ms, new
context/pool A/A controls and paired raw/gzip guards >=-2%. Investigate file
medians below -5%, including paired absolute tiny latency. Then five-session
reused real/small finals on both hosts, with the same promotion/guard rules.
Retain every observation. No independent release claim follows.

A retained change needs both workspace test/clippy configurations, formatting,
Rust/Lean/zlib and framing, ten bounded ARM fuzz targets plus x86 reuse/inflate/
differential/accelerator, package/no_std consumers, linked-size checks and
replayable source/patch/binary/timing evidence. A rejection restores exact v22
source and verifies all five baseline release worker hashes on each host.
