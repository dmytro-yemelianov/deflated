# V19 x86 hot-loop screen: no candidate kept

Four safe-Rust candidates passed their correctness screens and failed the
declared x86 raw performance screen. **Production source is restored exactly
to v18 (`eed0a5c` / decoder `ae416b9`).** No API, dependency, table layout or
runtime path changed. V18's seven qualifying independent ARM cells remain
the current result; this iteration makes no new independent claim.

## Method and candidates

The [plan](library-decode-v19-plan.md) fixes the unchanged v11 four-file
development pool: Go source, Inter font, OpenTelemetry JSON and Vega weather.
No v16/v17/v18 independent body was read for tuning or acquired again.
Rust 1.88.0 release, Intel i7-8700/Linux, CPU 1, three rotated serial sessions,
batched clocks and >=50 ms samples, three encoder lineages at level 6,
raw/gzip, core implementation, reused state/output. Native references remain
the pinned zlib-ng 2.3.3 and libdeflate 1.26 workers.

The promotion rule is raw paired median >=+2% or raw pooled throughput >=+3%,
followed by ARM, small-pool, accelerator and final validation if it passes.
None passed this first gate, so none was measured on ARM or promoted to the
other screens. Gzip gains and counter reductions cannot override that rule.
Every measured packet passed exact-output, truncation, suffix, output-size
and gzip CRC contracts before timing.

- **Pairs, padded stores:** fuse two complete literal codes that fit the
  existing 11-bit root. Keep the eight-KiB root and a fifteen-bit payload;
  the first literal may be any byte, the second must be below 128. Scalar
  lookups reconstruct the first action. Bulk stores two bytes and advances
  one or two. Pair construction is limited to >=16 KiB compressed remainder.
- **Pairs, explicit branch:** retain the original three-single-literal path,
  dispatching a pair on a separate branch. Same table and construction gate.
- **Short length extraction:** use the stored length base directly for
  symbols 257..264 (lengths 3..10), extracting extra bits only for higher
  indices. Distance and scalar/tail decoding stay unchanged.
- **Short copy:** on x86, return after two eight-byte copies for lengths
  <=16 and distances >=8. Longer matches retain the old five-word path;
  distances below eight and the ARM path stay unchanged.

All percentages below are `baseline_ns / candidate_ns - 1`, positive faster.
Pooled ratios use unrounded summed decode times, not rounded console MB/s.

| Candidate | Raw paired median | Raw pooled | Gzip paired median | Worst raw file median |
|---|---:|---:|---:|---|
| Pairs, padded stores | -2.91% | -12.42% | -2.79% | Inter -15.76% |
| Pairs, explicit branch | -7.13% | -16.55% | -2.06% | Inter -17.60% |
| Short length extraction | -4.71% | -3.01% | +1.57% | Vega -9.29% |
| Short copy | -2.36% | -2.10% | +1.47% | Go -6.12% |

The two-session pinned identical-binary A/A control has medians -0.23% raw
and -0.84% gzip. An initial identical-binary control accidentally lacked CPU
affinity; it is retained and explicitly excluded as the declared noise
control. The correctly pinned control completed before candidates 2–4.
Candidate 1's timing itself was pinned. Both controls use identical worker
hashes. This is a shared host and a short development screen, not a precise
estimate of each candidate's slowdown on other workloads or machines.

## Instructions and branches

Every candidate also has a complete three-repeat fixed-work instruction/cycle
screen over all four files, encoders and framings, with startup subtraction.
Those results support rejecting the pair paths: their raw instruction ratios
are worse than baseline, including the literal-heavy font.

A separate diagnostic measures user-mode instructions, cycles, branches and
branch misses together, without multiplexing (100% running in every retained
observation). Same immutable `decode_count` workers; Go/Inter, Python-zlib
raw packets only, >=128 MiB decoded per full run, three rotated repeats,
CPU 1, zero-call process subtracted. This is finite work with different
weighting from the timed four-file/three-encoder pool.

These percentages are **candidate/base counter changes**, so negative means
fewer events. They are not throughput ratios.

| Candidate | Go instructions | Go branch misses | Inter instructions | Inter branch misses |
|---|---:|---:|---:|---:|
| Pairs, padded stores | +4.98% | +5.98% | +15.42% | +20.97% |
| Pairs, explicit branch | +4.66% | +6.75% | +13.28% | +25.68% |
| Short length extraction | -5.49% | +35.62% | -3.53% | +10.33% |
| Short copy | -4.97% | +16.42% | -2.56% | +7.70% |

Fewer retired instructions are insufficient to select a faster decoder. The
extra branch misses accompany the short-length/copy savings. Their separate
cycle screens improve slightly: short length -1.1%/-1.6% and short copy
-0.2%/-3.1% on Go/Inter. That does not reproduce the full timed-pool result.
Encoder mix, work weighting, frequency, layout and shared-host noise differ;
these counters do not supply a causal accounting of the wall-clock change.
They justify investigating dependencies and branches together before another
hot-loop specialization.

## Validation and retained evidence

The pair prototype exhausts root prefixes against canonical decoding, checks
single-symbol normalization, long-code fallback and rebuild clearing, and
compares exact block results, cursors, partial output and limits across byte
values, alignments and truncations. The short-length helper checks every
length symbol and extra value against the RFC arrays. The copy screen uses
the existing exhaustive length/distance/output-guard test; it also passed
the 35 core unit tests on x86, where the new branch executes. Candidate test
sources and results are retained in their patches/logs, not left in production.

After restoration, all 231 workspace tests, formatting and all-feature clippy
pass. No production Rust source differs from v18. Lean differentials and
bounded fuzzing were not repeated: the retained decoder is exactly the already
validated v18 source, including its verification boundary. No source was
promoted on the basis of the exploratory checks.

The self-checking receipt retains all four complete timing reports, both A/A
controls, 576 original counter rows, 30 branch rows plus 60 raw perf records,
candidate source snapshots, patches, binary hashes, host data and validation
logs. No upstream bodies are included. The checker replays summaries, rejects
incomplete matrices or multiplexed counters, binds source/binary hashes and
verifies that all candidates fail the declared raw screen. It is in CI.

```sh
python3 scripts/archive_v19_hotloop.py --check
```

Reproduction starts from `eed0a5c`, applies one stored patch in an isolated
checkout, rebuilds the three example workers and compares with immutable v18
workers. Use the plan's exact corpus and timing flags; never apply these
patches to a new release candidate without repeating their screens. The
receipt is `scripts/reports/library-decode-v19-hotloop.json.gz`.
