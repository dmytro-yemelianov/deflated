# V21: initialized output reuse rejected

Both attempts to reuse initialized output bytes fail the preregistered x86
screen. **Production core and accelerator source remain exactly v18
(`ae416b9`, unchanged at the v21 baseline `f9531c8`).** All five release workers
rebuilt after restoration match their saved baseline binaries byte-for-byte
on both ARM and x86. Three public correspondence tests and stronger persistent
output fuzz targets are retained.

## Experiment and boundary

The [plan](library-decode-v21-plan.md) separates the logical produced-byte
cursor from the initialized length of the output Vec. A reusable raw call
starts at logical offset zero while retaining old initialized bytes as writable
storage. Backreferences can only read bytes before the logical cursor. Stored
blocks, compact fixed blocks and scalar tails truncate to that cursor before
using the unchanged scalar routines. Public errors still clear output. No
unsafe code, new buffer, dependency or API is introduced.

Variant A exposes a bounded 8-KiB output slice to each batch and only zeros
bytes when extending the initialized Vec. Variant B exposes the whole
initialized region, truncated to the caller's limit, and bounds each input
window at 64 KiB. Both retain a logical cursor across bulk block boundaries.
Allocating raw and gzip calls keep their entry clearing policy; the shared
batch helper can also avoid overlapping initialization within one such call.
The patches include exact scalar result, bit-position and partial-output
comparisons for nonzero stale storage, all bit offsets, limits and truncations.

Intel i7-8700/Linux, Rust 1.88.0 release, CPU 1. Baseline and each candidate
are built in the same checkout/target directory with identical flags; binaries
are saved before subsequent changes. Each screen uses the unchanged four-file
v11 development pool, three encoders at level 6, raw/gzip, three rotated serial
sessions and batched clocks of at least 50 ms. The native workers remain
zlib-ng 2.3.3 and libdeflate 1.26. Exact output and 336 rejection contracts
pass before timing each matrix.

The two-session identical-worker control has raw/gzip paired medians
+0.09%/+0.39%. Promotion requires core raw paired median >=+2%, nonnegative
pooled raw speedup, and accelerator raw/gzip paired medians >=-2%. These
thresholds were fixed before the measurements and remain unchanged.

## Results and decision

Percentages are `baseline_ns / candidate_ns - 1`; positive is faster.

| Variant | Core raw paired | Core raw pooled | Core gzip paired | Accelerator raw paired | Accelerator gzip paired |
|---|---:|---:|---:|---:|---:|
| A: bounded output slice | +2.66% | +1.29% | +0.92% | -5.05% | -7.61% |
| B: whole initialized region | -2.12% | -0.79% | -4.00% | -7.70% | -10.63% |

A clears the core threshold but fails the accelerator guard. Its accelerator
file medians reach -6.71% raw / -11.30% gzip on Vega weather. B fails both
core raw conditions and regresses the accelerator further; Vega weather
reaches -13.59% raw / -16.44% gzip. These are clear screen failures, so ARM,
small-input and fresh-call timing, counters and five-session promotion finals
are not run. No independent body is acquired, and none of the spent v16–v18
corpora is used for tuning.

Gzip still clears output on entry, so its regression shows the cost extends
to the shared decoder path. These measurements do not isolate zeroing cost
from bounds checks, loop structure or compiler code generation. Avoiding
initialization alone does not establish a useful whole-decoder improvement.

## Retained checks and evidence

Three public tests compare the production reusable API with an independent
growable driver using the canonical Huffman decoder. They cover mixed
fixed/stored blocks, a compressed stream exceeding 64 KiB, truncated inputs,
output limits, poisoned old output, invalid initial backreferences, large /
short / empty / error sequences, buffer release and recovery. Old initialized
bytes must never become LZ history. Both fuzz targets now retain output across
calls and compare exact results and bytes with the stateless core API;
generated valid packets and poisoned storage exercise successful bulk reuse.

After restoration, 234 default and 238 all-feature workspace tests pass on
ARM, along with all-feature clippy, the 20,197 Rust/Lean/zlib streams and 1,654
framing checks. The 238 all-feature tests and clippy also pass on x86. Both
updated fuzz targets complete 60-second bounded sanitizer runs on each host.
These are finite tests, not a new Lean refinement theorem. Rejected candidate
patches pass their recorded scalar tests/clippy; no candidate fuzz completion
or performance promotion is claimed.

The [self-contained receipt](../scripts/reports/library-decode-v21-output-reuse.json.gz)
retains the A/A control, all four complete timing matrices, paired/pooled and
per-file results, both full patches, frozen source and binary hashes, host data
and validation logs. Its checker replays both patches against `f9531c8`, binds
the runtime sources and binaries to the timing rows, recomputes the analyses,
enforces the accelerator guard, and checks restored binary identity. Integrity
tests reject missing rows, changed patches/binaries, relaxed gates and missing
fuzz completions. Both checks run in CI.

```sh
python3 scripts/archive_v21_output_reuse.py --check
python3 scripts/test_v21_output_reuse.py
```

V18 remains the latest production implementation and independent evaluation.
A follow-up could isolate reusable raw storage handling from the shared
gzip/BMI2 loop, with the same backend guards. This study does not show that
such an implementation will be faster.
