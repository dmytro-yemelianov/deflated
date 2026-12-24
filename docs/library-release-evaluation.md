# Final library evaluation: release gate not met

The frozen v17 candidate (`4ac77c2`) passes the declared correctness checks,
but **none of 64 workload cells qualifies against both zlib-ng and libdeflate**.
The packages remain in development; nothing was published. V17's measured
improvements are real development results, but they do not establish a
competitive release on independent data.

This is the reserved-test evaluation specified in
[library-release-preregistration.md](library-release-preregistration.md).
Candidate sources and four workers per host were frozen before measurement;
no candidate changes were made during the study. Each run checked both Rust
worker freezes before timing and source/binary hashes again afterward.

## Protocol and corpus

- Apple M5/macOS arm64 and Intel i7-8700/Linux x86-64; Rust 1.88.0 release
  workers. Linux timing processes were pinned to CPU 1. Both hosts were shared.
- Locked zlib-ng 2.3.3 and libdeflate 1.26 references, using their actual raw
  and gzip APIs. The accelerator uses the locked `crc32fast` 1.5.2 and the
  runtime-detected BMI2 path on x86-64.
- Eleven full bodies from the test partition, each checked against its Git
  blob, declared length and license pin. Add eleven 600-byte prefixes and one
  concatenation: **23 cases, 414 packets** from three encoder lineages at
  levels 1/6/9, raw and gzip.
- Five rotated serial sessions for fresh state/output and five for reused
  state/output, on each architecture. Batched clock reads, at least 50 ms per
  decoder/packet sample: **33,120 observations**, plus **23,184 pre-timing
  rejection checks**. All packets reproduced the exact expected bytes.
- The v16 rule is unchanged: a cell needs a median reference/ours time ratio
  >=1, a 95% source-cluster-bootstrap lower bound >=1 (10,000 resamples,
  seed 16), and no file geometric-mean ratio below 0.90, against both references.

The full-body roster is fixed by the inventory, not selected from timings:

| Body | Class | Bytes |
|---|---|---:|
| ruby | source | 523,552 |
| pandoc | prose | 308,665 |
| bitcoin | json | 87,306 |
| owid-co2 | line-records | 14,377,942 |
| source-code-pro | font | 131,128 |
| nbformat | json | 46,130 |
| beam | json | 993,937 |
| prometheus | json | 59,555 |
| elasticsearch | json | 651,049 |
| nominatim | json | 6,188 |
| mongodb | json | 15,193 |

Preregistration SHA-256: `33abf0c7887860fafda234ca7bd8b723b21138915a19635d4fedd4067acbf9ac`.

## Performance result

Ranges below are cell median throughput ratios **ours / libdeflate**, over
small/medium/large bands and both call contexts. A ratio below 1 means slower;
these are not pooled MB/s and do not include tiny prefixes.

| Architecture / framing | Core | Accelerator |
|---|---:|---:|
| arm64 raw | 0.874–0.974× | 0.909–0.972× |
| arm64 gzip | 0.762–0.896× | 0.877–0.946× |
| x86 raw | 0.683–0.713× | 0.718–0.764× |
| x86 gzip | 0.536–0.629× | 0.745–0.785× |

The closest small-input bulk result is arm64 core raw with reuse: median
0.974× libdeflate, CI [0.949, 1.087], worst file `prometheus` 0.945×. It does
not pass. Tiny arm64 median ratios can exceed 1, but the font prefix prevents
a robust workload claim: `source-code-pro-prefix600` raw is 0.748× for the
reused core. Fresh tiny gzip core reaches a median 1.028×, but its CI starts
at 0.988 and its worst case is 0.854×, so that cell also fails.

Against zlib-ng alone, core passes 17 of its 32 cells and the accelerator
passes 19 of 32. This is not the both-reference gate. The accelerator remains
0.718–0.785× libdeflate on x86 small-to-large inputs, depending on context and
framing; x86 bulk decoding remains the largest general performance gap.

## Correctness, first calls and memory

On **each** host, the fixed malformed suite tests 1,242 mutations. Python zlib
accepts 315; all four decoders agree on every mutation, produce identical
accepted bytes, and reject invalid packets without crashing. Error names are
not compared. This is finite test evidence, not a Rust refinement proof.

Every timed sample also records the worker's `first_decode_ns`; all per-band
medians are retained in the archive. These in-process first-call observations
are descriptive: process startup and file I/O are outside the timer, and OS
cache state is not controlled.

Linux peak RSS uses GNU time's direct-child accounting, after the 64 MiB
Python-parent contamination regression test passes. The obsolete fork-wrapper
measurement is not used. The table shows one cold whole-process decode of
`concat-all` gzip, in MiB, including packet/output storage and runtime:

| Host | Core | Accelerator | zlib-ng | libdeflate |
|---|---:|---:|---:|---:|
| arm64 | 22.92 | 22.89 | 22.84 | 22.80 |
| x86 | 22.88 | 22.75 | 22.50 | 22.50 |

These single-process measurements are descriptive, not statistically precise
memory rankings. The archive retains every case and framing.

## Linked decoder size and package readiness

The size probes call only raw/gzip decompression. Native libraries are linked
statically with dead stripping. Matched Rust/C controls retain the same
file/argument/output harness; subtraction estimates the decoder's incremental
text plus initialized data. Every probe decodes and checks both framings.

| Host | Core | Accelerator | zlib-ng | libdeflate |
|---|---:|---:|---:|---:|
| arm64 | 112.0 KiB | 128.0 KiB | 64.0 KiB | 16.0 KiB |
| x86 | 117.3 KiB | 150.6 KiB | 91.8 KiB | 31.0 KiB |

These are linked increments, not complete example-executable or shared-library
sizes. They include API glue and code pulled through native dispatch; alignment
and code sharing make subtraction non-additive. macOS segment accounting and
Linux section accounting differ, so compare within a host. This closes the
measurement gap without pretending to give a universal standalone byte count.

Both 0.1.0 package archives were checked through an external consumer of their
extracted contents, including raw/gzip decoding, output limits and error
clearing. A separate `no_std` core consumer compiles. API maturity and evaluated
targets are documented; the accelerator now declares its registry dependency
version. Until the core is published, archive preparation uses a local crates.io
patch. No crate, Git tag or release has been published.

## Verification and CI

The v17 gates passed: default and all-feature Rust tests/clippy, Lean/standard
axiom gates, 20,197 Rust/Lean/zlib differential streams, 1,654 framing checks,
43,870,662 ARM fuzz inputs across all ten targets and 988,883 x86 accelerator
fuzz inputs. The package, RSS and receipt integrity tests are in CI.

Full legacy artifact/research checks also exposed two historical audits that
incorrectly compared frozen workspace manifest/lock pins with the active
library workspace. The worker audit now reads those shared files at its own
receipt revision. The immutable decoder supplement is audited from its frozen
checkout, after checking the active published evidence for changes. No old
receipt or source hash was rewritten. The nightly fuzz-driver installation
failure was fixed by building cargo-fuzz 0.13.1 with Rust 1.88, then running
instrumented fuzz targets under nightly.

## Reproduction and remaining work

The source and protocol are frozen at `4ac77c2`. Use fresh output directories,
freeze each worker with `library_bench.py freeze`, acquire the corpus with
`library_release_corpus.py --candidate-freeze PATH_TO_FREEZE --out PATH`, then
run both contexts with the preregistered flags. `--candidate-freeze` and
`--baseline-freeze` check core and accelerator separately. The archive retains
all observations, hashes, reference builds, freezes, first-call summaries,
malformed results, RSS and size probe sources/commands, without source bodies.

```sh
python3 scripts/archive_library_release.py --check
python3 scripts/archive_v17_libdeflate_gap.py --check
python3 scripts/check_library_packages.py --out target/package-check
```

The reserved test partition is now **spent**. Any later tuning must use a new
preregistered independent release corpus. Next algorithmic targets are cheaper
small dynamic-table construction (especially binary/font headers) and fewer
bulk decode instructions, including multi-literal table actions. V17 narrows
the gap; the declared competitive-release criterion remains unmet.
