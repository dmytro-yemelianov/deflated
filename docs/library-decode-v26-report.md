# V26: dedicated legacy helper rejected

The dedicated helper gains **6.25% x86 accelerator raw** but loses **3.75%
core raw**, failing the -2% guard. **Production is restored exactly to v22
(`729027f`, unchanged at baseline `18dccf5`).** All five saved release workers
match rebuilt workers byte-for-byte on each host. No runtime change is retained.

## Isolation invariant and protocol

V25 supports a BMI legacy signal while showing that same-executable/shared-buffer
comparison alone does not remove the initialized regression. V26 tests one
stronger source invariant: the original `decode_batch` signature/body and every
original production source position remain intact. Only ordinary `decode_tokens`
changes its call identifier from `decode_batch` to same-width `legacy_batch`.
The new helper is appended after existing production functions, before tests.
Its body is exactly v23's fall-through with the function renamed.

The [plan](library-decode-v26-plan.md) fixes this arrangement before timing.
The original production prefix is byte-for-byte unchanged except that identifier;
the checker replays this invariant. There is no const-policy addition to the
existing kernel, public hook, state field, buffer, dependency or CPU detection.
Copies, tables and scalar fallback remain unchanged. This source invariant
does not establish equal compiled/linker layout or timing.

Baseline/candidate workers use the same checkout/target path per host, Rust
1.88 release and identical flags. Primary screening is Intel i7-8700/Linux,
CPU 1, unchanged v11 Go/Inter/OTel/Vega development inputs, three encoders at
level 6, raw/gzip, reused state/output, three rotated serial sessions and >=50 ms
batched clocks. Native references remain zlib-ng 2.3.3 and libdeflate 1.26.
Two-session >=20 ms identical-worker A/A medians are +0.18% raw / +0.15% gzip;
no control repeat is needed.

## Results and rejection

Percentages are `baseline_ns / candidate_ns - 1`, positive faster.

| x86 implementation | Raw paired | Raw pooled | Gzip paired |
|---|---:|---:|---:|
| Core | -3.75% | -2.28% | +2.78% |
| Accelerator | +6.25% | +5.93% | -1.63% |

Core raw file medians: Go -3.84%, Inter -2.28%, OTel -3.30%, Vega -7.19%.
Accelerator raw file medians: +8.11%, +4.60%, +2.03%, +9.61%. The accelerator
clears raw paired >=+2% and nonnegative pooled speedup. Core raw fails the
required >=-2% cross-backend guard; gzip gains cannot override that failure.

No alternate name/location/layout is tried. No ARM/small/fresh performance,
promotion final, candidate Lean differential/fuzz/package gate or independent
evaluation follows the failed primary screen. No spent independent body is
read or reacquired. This study does not establish the cause of the regression:
preserving source positions and the original kernel is insufficient to protect
the whole shared-core worker from compilation/linking/context effects.

## Correctness and restoration

Both token drivers match canonical scalar result, bit position and partial
prefix across literal runs, terminal literals/EOB, all offsets, truncations and
limits around 264/8192, including poison storage for initialized decoding.
Existing mixed-block, stale-output, long-code and copy-boundary checks pass.

The candidate passes 237 default / 241 all-feature ARM workspace tests and both
clippy configurations. X86 core tests and all-feature workspace clippy pass.
After restoration ARM passes 236/240 tests and all-feature clippy; x86 passes
240 all-feature tests and clippy. All production source hashes and all ten
rebuilt worker hashes match the saved v22 baseline. V22's recorded Lean/fuzz/
packaging boundary remains the record for the unchanged retained implementation.

The [receipt](../scripts/reports/library-decode-v26-legacy-batch.json.gz) contains
all 768 timing observations, per-file analyses, complete candidate source/patch,
binary/host inventories, controls and validation/restoration logs. Its checker
replays the patch, same-position production prefix and exact legacy helper,
recomputes timings and enforces backend guards/restored binary identity. Tests
reject shifted source positions even with equivalent whitespace, changed helper
semantics, lost timings, changed workers and relaxed guards. Both checks run in CI.

```sh
python3 scripts/archive_v26_legacy_batch.py --check
python3 scripts/test_v26_legacy_batch.py
```

The next stronger engineering boundary is an accelerator-owned implementation
while leaving `deflate-core` entirely unchanged, with byte-identical core worker
images as an explicit invariant. That would have code-sharing/maintenance and
possibly cache-memory costs requiring review and measurement. It is an untested
follow-up, not a demonstrated way to transfer the BMI gain.
