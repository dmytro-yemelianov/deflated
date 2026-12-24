# V17: packed actions, cheaper tables and braided portable CRC

V17 improves the portable decoder on both development hosts. Reused-state
paired medians versus the frozen v16 source (`b8d0d31`): **+11.9% raw / +33.6%
gzip on arm64**, and **+8.0% raw / +13.1% gzip on x86-64**. The accelerator
improves on arm64 but is approximately unchanged on x86 bulk raw input.
Some tiny calls and individual x86 accelerator files regress; this is not a
universal speedup or an independent release result.

## Implementation

- Packed entries leave bit 5 clear, so wrapping 64-bit shifts can consume the
  entire entry without first extracting the total-bit field. Only the low six
  bits of the local available-bit counter are meaningful. The three-literal
  path is explicitly unrolled. One visible checked output bound covers the
  stores and padded match copies; dispatch happens before consuming a match,
  avoiding saved/undo bit-buffer state on rejected tokens.
- Dynamic tables use compile-time action templates, bounded symbol slices and
  an early exit when no long-code subtable is needed. Short Huffman alphabets
  use a bounded preparation pass: lengths and Kraft validity are checked before
  symbol ordering. Public inputs longer than `u16::MAX` retain the general
  checked implementation. Tests compare results and symbol order with that
  implementation on random malformed alphabets and generated valid trees.
- Portable CRC braids five eight-byte lanes on inputs of at least 80 bytes,
  breaking the serial register dependency. Slicing by sixteen handles shorter
  input and the remainder. Compile-time tables and safe initialized slices
  preserve the dependency-free `no_std` core. The independent bitwise CRC
  reference covers alignment, braid thresholds, tails and incremental updates.

The Rust core still forbids unsafe code. These are finite correspondence tests,
not a new Lean refinement proof. Packed-action layout and braided CRC are outside
the existing Lean table theorem.

## Evidence and recovery

The original exploratory ARM run directory was missing. The old x86 container
retained counter screens, but its timed run stopped because the source export
lacked Git metadata. Its phase-two script had not completed. Consequently,
historical descriptions of kept/rejected candidates are not used as measured
evidence here. The completed candidate was rebuilt and evaluated afresh on both
architectures; discarded historical prototypes are not assigned new verdicts.

`library_v17_corpus.py` restores exactly the archived v11 four-file development
pool (`go`, `inter`, `otel`, `vega-weather`) and the v15 13-case small pool.
It checks both training-source Git blob pins and archived corpus SHA-256 values.
Neither validation nor test bodies were used. Every case is encoded by Python
zlib, zlib-ng and libdeflate at level 6, raw and gzip.

`library_v17_run.py` records two-session identical-binary A/A controls, then
five paired sessions for each implementation and pool, with reused state and
output and the v15 batched timer. Minimum sample times are 250 ms for real
files and 50 ms for small cases. Four workers run serially in rotated order.
Every decoder must reproduce each packet and reject truncation, suffix,
incorrect expected size and corrupted gzip CRC before timing. Separate
three-repeat fixed-work screens collect startup-subtracted instructions/cycles.

Hosts were an Apple M5/macOS arm64 and Intel i7-8700/Linux x86-64, Rust 1.88.0.
Linux workers were pinned to CPU 1. Both hosts were shared. Full load records,
worker/library hashes, observations and source snapshots are in the receipt.
The references remain the locked zlib-ng 2.3.3 and libdeflate 1.26 builds.

## Paired results

Percentages are `baseline_ns / candidate_ns - 1`; positive means faster.

| Host / implementation | Real raw | Real gzip | Small raw | Small gzip |
|---|---:|---:|---:|---:|
| arm64 core | +11.90% | +33.58% | +8.82% | +15.42% |
| arm64 accelerator | +12.23% | +12.32% | +8.49% | +8.78% |
| x86-64 core | +7.96% | +13.10% | +8.18% | +10.69% |
| x86-64 accelerator | -1.15% | +1.40% | +4.54% | +4.39% |

A/A medians were within 0.8% for both pools/framings/hosts. Individual small
cases moved more: for example arm64 `hello` raw moved -4.1% in A/A. These
controls describe the noise floor, not confidence intervals for the gains.

Material regressions remain visible:

- arm64 core `hello`: -5.7% raw, -4.6% gzip (small absolute latency).
- x86 accelerator real `go` raw: -5.1%; `vega-weather` gzip: -3.2%.
- x86 accelerator small `empty` raw: -7.9%; `vega-16k` gzip: -3.4%.

Core improves every real file on both hosts; arm64 accelerator also improves
every real file. The x86 accelerator tradeoff is retained alongside the core,
CRC and small-input gains, without claiming an accelerator bulk-raw win.

Pooled real throughput, for orientation only (MB/s, reused state/output):

| Host / implementation | Frame | Before | V17 | zlib-ng | libdeflate |
|---|---|---:|---:|---:|---:|
| arm64 core | raw | 870.3 | 970.7 | 691.2 | 1053.6 |
| arm64 core | gzip | 710.6 | 888.4 | 669.4 | 1058.3 |
| arm64 accelerator | raw | 899.3 | 1002.4 | 712.3 | 1071.5 |
| arm64 accelerator | gzip | 875.7 | 969.7 | 681.6 | 1085.1 |
| x86-64 core | raw | 466.9 | 505.2 | 491.0 | 697.3 |
| x86-64 core | gzip | 401.2 | 442.9 | 483.0 | 676.6 |
| x86-64 accelerator | raw | 524.5 | 525.8 | 495.5 | 699.1 |
| x86-64 accelerator | gzip | 509.0 | 522.3 | 484.3 | 679.1 |

Per-process counters support the ARM bulk change: baseline/candidate instruction
ratios improve about 5.8–6.2% raw, and the core gzip cycle ratio about 31%.
On x86 the core raw instruction ratio improves 9.2%, but the cycle screen
regresses 2.0% while timed medians improve 8.0%. Counters and wall time need not
agree under shared-host frequency/cache changes. The accelerator instruction
ratio improves only about 1.4%, consistent with its small overall change.

## Correctness, memory and packaging

- `make test`: 230 Rust tests/doc tests, Lean build and standard-axiom gates,
  20,197 streams across Rust/Lean/zlib, and 1,654 framing oracle checks passed.
- All-feature tests (234), both clippy modes and formatting passed. Default
  Rust tests also passed on x86-64.
- `make fuzz`: all ten targets completed 60-second runs, totaling 43,870,662
  inputs without findings. The x86 BMI2/CRC `accel_gunzip` target completed
  another 988,883 inputs in 301 seconds without findings.
  The driver was installed with Rust 1.88 (`cargo-fuzz` 0.13.1), then executed
  with nightly; compiling its locked dependencies with current nightly fails.
- Fixed malformed-input checks: 216 mutations per host, 55 accepted by Python
  zlib, zero decoder disagreements on either host. Error names are not compared.
- Linux peak RSS now uses GNU time's direct-child accounting. A regression
  test keeps a 64 MiB Python parent resident and verifies it is not charged to
  a tiny child. Both Linux RSS tests pass; no flat inherited-Python RSS is used.
- Both library archives compile and run in a separate consumer using extracted
  packaged source; a separate `no_std` core consumer checks successfully.
  The accelerator dependency now has a registry version. Because the core is
  unpublished, the packaging check uses a local patch; publication would require
  core first, accelerator second. Nothing has been uploaded.

## Reproduction and next gate

Build baseline workers from `b8d0d31`, copying the unchanged `decode_count`
driver into that checkout, and build the current candidate examples. Restore
the pinned v11 raw bodies, then:

```sh
python3 scripts/library_v17_corpus.py --bodies PATH_TO_V11_BODIES --out target/v17-corpora
python3 scripts/library_v17_run.py --candidate PATH_TO_CANDIDATE_EXAMPLES \
  --baseline PATH_TO_BASELINE_EXAMPLES --workers PATH_TO_PINNED_NATIVE_WORKERS \
  --corpora target/v17-corpora --out target/v17-run
# Add --cpu 1 on Linux. Use separate run directories on each host.
python3 scripts/archive_v17_libdeflate_gap.py --check
python3 scripts/check_library_packages.py --out target/package-check
```

The archive checker verifies complete sample matrices, source snapshots,
identical A/A workers, packet consistency and recomputed summaries on both
architectures. Float replay permits only roundoff-level differences between
Python 3.11 and newer compensated summation.

This development result does not replace an independent release evaluation.
The subsequent [reserved-test evaluation](library-release-evaluation.md), under
the [fixed protocol](library-release-preregistration.md), found no qualifying
workload. Candidate `4ac77c2` remains in development; the test partition is spent.
