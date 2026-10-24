# V18 independent library evaluation

**Seven of 64 cells meet the unchanged both-reference criterion. All seven
are on arm64; no x86 cell qualifies.** The supported scope is fresh tiny
inputs and selected small/raw call contexts on this declared corpus. Bulk
and gzip performance across architectures remain open. Nothing was published.

Candidate `ae416b9` retains only cached code-length lookahead. Four Rust 1.88
release workers on each host were frozen before the new benchmark bodies were
acquired. Their sources and hashes were checked again before and after every
timing context. The source lock and
[protocol](library-decode-v18-independent-preregistration.md) were committed
before acquisition. The previous release test partition was not reused.

## Protocol

Apple M5/macOS arm64 and Intel i7-8700/Linux x86-64; Linux workers pinned to
CPU 1. References are the same pinned zlib-ng 2.3.3 and libdeflate 1.26 builds,
using their actual raw/gzip APIs and checksums. All hosts remain shared.

Twelve pinned upstream bodies, twelve 600-byte prefixes and one concatenation
give **25 cases and 450 packets**. Three encoder lineages, levels 1/6/9,
raw/gzip, five rotated serial sessions, fresh and reused state/output on each
architecture: **36,000 timing observations**. Every batch checks exact output.
Before timing, all decoders must reject truncation, suffixes, wrong output
sizes and bad gzip CRCs: **25,200 rejection checks** across the four runs.

The unchanged decision rule needs a median reference/ours time ratio >=1,
a source-cluster-bootstrap 95% lower bound >=1 (10,000 resamples, seed 16),
and no per-file geometric mean below 0.90, against both native references.
Report all 64 architecture/context/band/frame/implementation cells. Passing
one cell supports only that declared workload.

Native-library ratios from this roster are not v17-to-v18 speedup estimates:
the earlier independent study used different sources. Only the paired
development runs compare v17 and v18 on identical inputs.

The bands contain twelve tiny prefixes, ten small full bodies, one medium
font, and two large cases (UnicodeData plus concatenation). JSON package
manifests dominate the small band. Medium has only one source; large cases
overlap. Bootstrap intervals describe this finite roster and cannot establish
generality across fonts, binaries, large data or all small messages.

## Performance result

Ratios below are median packet throughput ratios **ours / reference**; >1
means faster. The interval and worst-file geometric mean are against
libdeflate, which is the limiting reference in these passing cells. Both
references pass all three criteria; their complete intervals and all 64 cells
are retained in the archive.

| ARM context | Band / frame | Implementation | vs libdeflate | 95% CI | Worst file ratio | vs zlib-ng |
|---|---|---|---:|---|---:|---:|
| fresh | tiny / raw | core | 1.1106× | [1.0976, 1.1566] | 0.9162× | 1.1768× |
| fresh | tiny / raw | accel | 1.1027× | [1.0865, 1.1557] | 0.9046× | 1.1644× |
| fresh | tiny / gzip | core | 1.1273× | [1.1168, 1.1578] | 0.9491× | 1.2266× |
| fresh | tiny / gzip | accel | 1.0962× | [1.0812, 1.1455] | 0.9136× | 1.1875× |
| fresh | small / raw | accel | 1.0317× | [1.0006, 1.0460] | 0.9898× | 1.4114× |
| reuse | small / raw | core | 1.0287× | [1.0018, 1.0651] | 0.9692× | 1.4819× |
| reuse | small / raw | accel | 1.0289× | [1.0057, 1.0671] | 0.9685× | 1.4747× |

All fresh tiny worst cases are `lato-prefix600`; fresh small/raw's worst is
`flask`, and reused small/raw's worst is `pillow-hopper`. Small/raw margins
are narrow: the fresh accelerator lower bound is only 1.0006. These are
finite shared-host results under the preregistered rule, not a broad
architecture or file-type guarantee. Pooled small/raw throughput is much
closer: reused core is 1,492 MB/s versus libdeflate's 1,487 MB/s, although its
median packet ratio is 1.0287. The two statistics answer different questions.

Fresh small/raw core fails its lower bound (0.9934), despite a 1.0248 median.
Every tiny reuse cell fails the worst-file guard: `pillow-hopper-prefix600`
core ratios are 0.5640 raw and 0.2426 gzip versus libdeflate. Good medians
alone do not qualify these contexts. No medium, large or x86 cell qualifies.

Ranges across small/medium/large and both contexts, excluding tiny prefixes:

| Host / frame | Core vs libdeflate | Accelerator vs libdeflate |
|---|---:|---:|
| arm64 raw | 0.898–1.029× | 0.921–1.032× |
| arm64 gzip | 0.756–0.953× | 0.894–0.965× |
| x86 raw | 0.659–0.739× | 0.705–0.797× |
| x86 gzip | 0.561–0.663× | 0.736–0.804× |

## Correctness and verification boundary

The fixed malformed suite has 1,350 mutations per host: Python zlib accepts
317, and all four decoders agree on every verdict and accepted byte string.
All 36,000 timed outputs and 25,200 rejection checks pass. The 450 packet
hashes are identical across architectures and both contexts.

The archive also records 200 cold whole-process RSS measurements per host.
Linux uses GNU time directly, after
the parent-contamination regression test. Linked decoder size uses matched
Rust/C controls, static native libraries and dead stripping; probes decode and
check raw and gzip output. Neither RSS nor linked increments are universal
standalone library memory/size measurements.

For `concat-all` gzip (3,062,798 output bytes), whole-process peak RSS in MiB:

| Host | Core | Accelerator | zlib-ng | libdeflate |
|---|---:|---:|---:|---:|
| arm64 | 5.61 | 5.61 | 5.55 | 5.47 |
| x86 | 5.38 | 5.50 | 5.13 | 5.00 |

Linked text plus initialized-data increments, within-host estimates:

| Host | Core | Accelerator | zlib-ng | libdeflate |
|---|---:|---:|---:|---:|
| arm64 | 112.0 KiB | 128.0 KiB | 64.0 KiB | 16.0 KiB |
| x86 | 117.6 KiB | 150.9 KiB | 91.8 KiB | 31.0 KiB |

The candidate passed 231 default / 235 all-feature Rust tests, format/clippy,
Lean standard-axiom gates, 20,197 three-oracle streams and 1,654 framing checks.
Ten bounded ARM fuzz targets completed 45,159,803 inputs; x86 accelerator
fuzzing completed 278,725. No finding occurred. Package archives pass an
external consumer and a separate `no_std` consumer. These are finite tests;
the optimized Rust parser has no new formal refinement proof. Nothing was
published.

## Reproduction

Use a clean checkout at `ae416b9`, build all four workers and freeze each with
`library_bench.py freeze` on both architectures. Acquire the corpus only after
those freezes, using `library_v18_corpus.py --candidate-freeze PATH --out DIR`.
Copy the same corpus to the other host. `library_independent_run.py` runs the
two timing contexts, malformed/RSS checks and linked-size probes; use fresh
output directories. Both Rust workers need their own matching freeze.

The archive contains all observations, hashes, source lock, freezes, native
build receipts, first-call summaries and checks, without upstream bodies.

```sh
python3 scripts/archive_library_development.py --check
python3 scripts/archive_library_release.py --check \
  --output scripts/reports/library-decode-v18-independent.json.gz
```

After evaluation this new corpus is spent for further independent claims.
Any subsequent tuning must declare another independent evaluation before
claiming a release workload.
