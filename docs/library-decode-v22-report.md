# V22: isolated initialized-output reuse retained

V22 keeps an isolated portable raw driver after the shared-loop v21 attempts
failed. Against baseline `a6ac78c` / decoder `ae416b9`, five-session development
real-file raw paired medians improve **6.86% on x86 and 1.10% on ARM**. All
preregistered aggregate regression guards pass. Two tiny x86 reused-gzip cases
still cost about 5–6 ns more, and the reusable-core worker grows in linked size.
The public API, decoder fields and dependency set do not change.

These are v11/v15 development results. V18's seven qualifying independent ARM
cells remain evidence for its frozen source, not for this changed implementation.
No independent body is acquired or reused for tuning. A broader release claim
needs another frozen evaluation on new data.

## What changed

The portable reusable raw entry selects a separate, non-inlined block driver
when old initialized output and the requested limit are both >=8192 bytes and
compressed input is >=64 bytes. The driver starts logical produced length at
zero. It can overwrite previously initialized storage without zeroing it again,
but old bytes never count as dictionary history. Each batch receives an output
slice bounded by the current logical cursor, an 8-KiB chunk and the limit.
Stored blocks, compact fixed blocks and scalar tails truncate unused storage
before invoking the existing scalar routines. Public errors still clear output.

The original `decode_reusing` and `decode_tokens` bodies remain unchanged for
fresh raw, gzip and small/empty reusable raw calls. Accelerator raw entries
clear output before the inlined core entry, selecting that original loop under
portable or BMI2 features. This adds no public hook or target-feature operation
to the core. Symbol inventories confirm the new driver is linked into the
reusable-core and mixed counter workers, and absent from fresh and accelerator
workers on both hosts. The extra internal code is the explicit isolation cost.
Block dispatch and token batching now have two implementations; future semantic
changes need to preserve their agreement with the canonical decoder.

## Measurement protocol and results

The [plan](library-decode-v22-plan.md) fixes one candidate, dispatch thresholds,
staged guards and rejection policy before timing. Baseline and candidate workers
are built in the same checkout/target directory on each host using Rust 1.88
release and identical flags. The hosts are Apple M5/macOS arm64 and Intel
i7-8700/Linux x86-64; Linux workers are pinned to CPU 1. Native references stay
zlib-ng 2.3.3 and libdeflate 1.26.

Each matrix uses three encoders at level 6, both raw and gzip, rotated serial
method order, resident input, decoder-only batched clocks and exact output
checks. Core and accelerator workers each retain their real API/allocation
behavior. A/A controls use two sessions at >=20 ms; regression screens use
three sessions and reused finals five, both at >=50 ms. There are 21,216 timing
observations across eight controls, sixteen screens and eight finals.

Promotion requires x86 real core raw paired median >=+2% and nonnegative pooled
raw speedup. All other paired raw/gzip aggregates must be >=-2%, including
accelerator, ARM, small and fresh contexts. All raw/gzip aggregates from the
eight A/A controls lie between -0.57% and +1.11%; no control repeat is needed.

The first x86 screen gives core +5.39% raw / +3.32% pooled raw and +1.83% gzip;
accelerator is -0.28% raw / +0.13% gzip. Both-host small/fresh screens then pass.
Fresh raw/gzip screen aggregates lie between -0.78% and +0.43%.

Final five-session paired speedups, `baseline_ns / candidate_ns - 1`:

| Host / implementation | Real raw | Real gzip | Small raw | Small gzip |
|---|---:|---:|---:|---:|
| ARM core | +1.10% | -0.03% | +0.50% | -0.22% |
| ARM accelerator | -0.52% | -0.63% | -0.12% | -0.01% |
| x86 core | +6.86% | +2.60% | +3.76% | +1.26% |
| x86 accelerator | -0.09% | +0.12% | -0.08% | -0.15% |

Core real raw pooled throughput improves 4.38% on x86 and 1.40% on ARM.
Pooled throughput weights larger inputs differently from the paired median;
both are retained. These sessions do not provide a new independent uncertainty
or release analysis, and the timings do not isolate zeroing from code generation.

## Local regressions and code-size cost

The x86 core reused-small gzip screen regresses on empty and 11-byte hello
inputs (-12.98% / -10.41%). Finals retain smaller regressions: **-10.68% empty
and -6.63% hello**, with median paired extra time **5.31 ns / 5.78 ns**. Marginal
baseline/candidate medians are 46.81/51.02 ns and 81.24/83.94 ns; ratios of
marginal medians differ from medians of paired ratios. No other final file
median is below -5%.

These calls execute the original gzip path and are below the initialized-driver
dispatch threshold. The source of that loop is unchanged, and the new driver
is unreachable from gzip. The fresh-small matrices do not show the same >5%
file regressions. Thus the observation is specific to the reused worker/build;
the measurements do not establish whether layout or another code-generation
effect causes it. The aggregate gate permits it, and the individual cost is
reported rather than discarded as noise.

Matched frozen worker `size` outputs show reusable-core text+initialized-data
growth of **6200 bytes on x86** and **16384 bytes on ARM**. Fresh and accelerator
workers have zero text+data growth. The mixed counter worker grows 6112 bytes
on x86 and zero rounded segment bytes on ARM. These include compiler/linker
sharing and alignment; macOS segment and Linux section measurements are only
compared within their own host. They are linked-worker deltas, not standalone
library byte counts. No new persistent buffer or field is introduced.

## Correctness and replay

The initialized token helper matches canonical scalar results, bit positions
and partial output over nonzero prefix/poison storage, all eight bit offsets,
truncations and limits. The retained v21 public sequence tests cover mixed
blocks, large compressed input, stale bytes, errors and buffer release. A new
public test checks input lengths 63/64/65, old output around 8192, and limits
around 8192 and the exact decoded length. This includes both dispatch paths.

Both hosts pass 236 default and 240 all-feature workspace tests plus both clippy
configurations. ARM passes the 20,197 Rust/Lean/zlib streams and 1,654 framing
checks. External consumers of the packaged archives and the no_std consumer
pass; nothing is published. The bounded sanitizer gate is ten ARM fuzz targets
and four x86 targets (reuse, inflate, differential and accelerator); the reuse
targets include a synthetic seed that selects initialized storage handling.
All fourteen targets complete their bounded runs without findings: 43,770,654
ARM and 4,680,019 x86 inputs, 48,450,673 total.
These remain finite regression checks, with no new Lean refinement theorem.

The self-contained [receipt](../scripts/reports/library-decode-v22-isolated-reuse.json.gz)
retains all timing rows, source and binary hashes, the full candidate patch,
runner commands/statuses, A/A controls, per-file latency regressions, symbol/size
outputs and verification logs. Its checker replays the patch against `a6ac78c`,
binds every timed worker and source snapshot, recomputes summaries and enforces
all promotion guards. Integrity tests reject missing fresh/final data, changed
patches, failed raw/fresh guards even with recomputed summaries, an unrecorded
A/A repeat, leaked driver symbols and missing fuzz completion. Both checks run
in CI.

```sh
python3 scripts/archive_v22_isolated_reuse.py --check
python3 scripts/test_v22_isolated_reuse.py
```
