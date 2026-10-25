# V23: shared literal fall-through rejected

The candidate improves x86 accelerator raw paired median **6.24%**, but
regresses portable core raw **7.44%**, failing the unchanged cross-backend
guard. **Production is restored exactly to v22, baseline `729027f`.** All five
saved baseline release workers match rebuilt workers byte-for-byte on both
ARM and x86. No new runtime code, public API or dependency is retained.

## Candidate and protocol

V20's line-build profiles associate most branch-miss samples with literal /
match dispatch and literal-group exits. They motivate a control-flow change;
they do not measure a current-v22 causal cost budget. Unlike v19's rejected
paired actions and short-copy/length branches, this candidate changes only
the literal group's exit path in `decode_batch`.

After one or two literals, a preloaded nonliteral enters the existing
END/subtable/match dispatch immediately. It checks the updated cursor against
the 264-byte output guard and checks the next input load, then refills without
changing logical bit position. It skips the loop back-edge and another literal
test. A three-literal group retains the old next-iteration behavior. Table
formats, match-value extraction, lookup-before-copy scheduling, five-word
copies, small distances and scalar fallback stay unchanged.

The [primary plan](library-decode-v23-plan.md) fixes one candidate before timing:
Intel i7-8700/Linux, Rust 1.88 release, CPU 1, unchanged v11 Go/Inter/OTel/Vega
development files, three encoders at level 6, raw/gzip, reused state/output,
three rotated serial sessions and >=50 ms batched clocks. Baseline and
candidate binaries are built/saved in the same checkout/target path with
identical flags. Pinned native references remain zlib-ng 2.3.3 and libdeflate
1.26. The identical-worker A/A control uses two >=20 ms sessions and has
paired medians -0.18% raw / -0.51% gzip; no repeat is needed.

Promotion needs at least one backend's raw paired median >=+2% and nonnegative
pooled raw speedup, with all backend raw/gzip medians >=-2%. A gain on one
backend cannot override a larger regression on the other.

## Results and decision

Percentages are `baseline_ns / candidate_ns - 1`, positive faster.

| x86 implementation | Raw paired | Raw pooled | Gzip paired |
|---|---:|---:|---:|
| Core | -7.44% | -6.00% | +1.83% |
| Accelerator | +6.24% | +3.49% | -1.44% |

Core raw file medians are -8.68% Go, -5.85% Inter, -3.77% OTel and -7.57%
Vega. Accelerator raw file medians are +7.69%, +4.32%, +3.04% and +9.15%.
The accelerator clears its raw threshold; the core fails the -2% guard.
No ARM/small/fresh performance screens, promotion finals or candidate fuzzing
are run. None of the spent independent corpora is read or reacquired.

## Separate fixed-work diagnostic

This optional diagnostic was added to the plan after primary timing collection
and before inspection of the paired analyses. It does not affect acceptance.
The existing counter worker processes Go/Inter Python-zlib raw packets, three
rotated repeats, >=128 MiB decoded, CPU 1, zero-call startup subtraction and
grouped user-mode counters without multiplexing. Unlike the timed core worker,
the counter executable includes both core and accelerator entry points.

Counter changes are **candidate/base**, negative means fewer events:

| Input | Instructions | Cycles | Branches | Branch misses |
|---|---:|---:|---:|---:|
| Go | -2.16% | -3.32% | -4.41% | +0.83% |
| Inter | -2.44% | -3.06% | -9.80% | -0.18% |

There are fewer retired branches, but branch misses are approximately unchanged.
The separate cycle result does not reproduce the timed core regression. Even
restricting timed samples to the same Python-zlib packets gives -9.42% Go /
-6.38% Inter raw medians. Encoder mix alone does not explain the disagreement.
Different executable/caller layout, work/timer behavior, cache placement,
frequency and shared-host effects remain possible; no cause is established.
These counters cannot replace the primary workload or override its failure.

## Correctness, restoration and evidence

The added candidate test compares exact results, bit positions and partial
prefixes with the canonical scalar decoder for 0..5 literals before matches,
0..2 terminal literals before EOB, all bit offsets, input truncations, output
budgets 263..268 and 8191..8193, and multiple copy distances/lengths. Existing
initialized-storage and copy-boundary tests also pass on ARM and x86.

The candidate passes 237 default / 241 all-feature ARM workspace tests,
all-feature clippy, 20,197 Rust/Lean/zlib streams and 1,654 framing checks.
X86 core tests and all-feature workspace clippy pass. Its patch, including the
new test, is archived rather than left in production. After restoration ARM
passes 236/240 tests, all-feature clippy and both differential suites again;
x86 passes 240 all-feature tests and clippy. All production source hashes and
all ten rebuilt worker hashes agree with their saved v22 baseline. V22's prior
bounded fuzz/package evidence remains the record for the retained source.

The self-contained [receipt](../scripts/reports/library-decode-v23-fallthrough.json.gz)
contains 768 timing observations, twelve counter rows and 24 original perf
records, full source/patch and binary inventories, A/A control, per-file
analyses and correctness/restoration logs. Its checker replays the patch,
summaries and counter subtraction and enforces the backend guard. Integrity
tests reject incomplete timings/counters, changed sources or workers, relaxed
guards and loss of restored binary identity. Both checks run in CI.

```sh
python3 scripts/archive_v23_fallthrough.py --check
python3 scripts/test_v23_fallthrough.py
```

A separate follow-up could specialize the legacy/accelerator batch path while
keeping the v22 initialized-output loop's original control flow. The opposite
core-raw / core-gzip results make that a useful hypothesis, not a demonstrated
gain; it needs new source freezes and all ARM/fresh/gzip guards.
