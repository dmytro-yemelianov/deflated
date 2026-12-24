# V27: accelerator-owned raw diagnostic has a positive primary signal

An accelerator-owned copy with v23 fall-through improves x86 development raw
paired time by **3.97%** over the v22 baseline; pooled raw improves **2.61%**.
Gzip paired time improves **0.27%**. Both core-only worker images stay
byte-identical. This is a bounded diagnostic, **not a production promotion**:
production remains exactly v22 (`729027f`, unchanged at baseline `9d64985`).

## What is isolated

The [plan](library-decode-v27-plan.md) fixes three variants before candidate
timing: A unchanged baseline; B accelerator-owned raw driver/tables with the
original batch; C exactly B with v23's fall-through batch. The
[generator](../scripts/library_v27_generate.py) recreates the private sources
from pinned baseline files, templates and the immutable v23 receipt.

Core source, manifests, features and dependencies are untouched. Public core
reader operations, block header/stored/tiny-fixed helpers and LZ77 operations
are reused. A call-local adapter supplies the private byte-window/word-peek
operations without exposing a new core API. Packed tables, canonical support,
dynamic-header parsing and raw bulk driver are privately copied. C adds 1370
lines of private runtime source; B adds 1358. Much of the canonical snapshot
is unused support retained to preserve its private arithmetic verbatim.

Only the existing runtime-gated x86 raw entry selects the copy. Gzip still
uses the original core/CRC path; ARM uses the original portable path. Raw
tables are lazy and independent of gzip tables; release clears both. The
copied raw module forbids unsafe code. The two existing feature-checked calls
remain the only unsafe call sites; there is no new unsafe memory operation.

## Protocol and observations

Same checkout/target paths per host, Rust 1.88 release, Intel i7-8700/Linux CPU 1,
unchanged v11 Go/Inter/OTel/Vega development inputs, three level-6 encoders,
raw/gzip, reused state/output. Each comparison has three rotated serial
sessions with >=50 ms batched clocks. Native references are the unchanged
zlib-ng 2.3.3/libdeflate 1.26 workers. The 1056 observations are all archived.

First, a two-session >=20 ms A/A uses identical A bytes in the actual distinct
A/C executable paths. Paired medians are +0.76% raw / -0.12% gzip, inside the
fixed +/-2% control range; no repeat is needed. Source and binary snapshots
are frozen before each candidate comparison. All three comparisons are run,
including B after its negative result; no alternative copy layout is tried.

Percentages are `baseline_ns / candidate_ns - 1`, positive faster.

| Comparison | Raw paired | Raw pooled | Gzip paired |
|---|---:|---:|---:|
| B copy / A current | -2.59% | -2.83% | -1.24% |
| C copy + fall-through / A current | +3.97% | +2.61% | +0.27% |
| C copy + fall-through / B copy | +6.23% | +5.36% | +0.87% |

C/A raw file medians: Go +5.22%, Inter +1.47%, OTel -4.46%, Vega +7.79%.
B/A raw file medians: -2.05%, -2.90%, -6.52%, -2.39%. C/B raw file medians:
+6.62%, +4.44%, +2.12%, +13.92%. Copying alone is not an improvement. The
combined arrangement clears the diagnostic raw >=+2%, pooled >=0 and gzip
>=-2% thresholds, with a remaining OTel loss. Separate comparisons have
different session conditions; do not multiply their aggregate medians to
infer a fourth comparison or attribute the gain to a specific CPU effect.

The two **core-only** workers (`library_decode`, `library_decode_reuse`) match
A/B/C byte-for-byte on each host. All five ARM workers match A/B/C. The
`decode_count` worker links both backends and changes on x86; classifying it
as core-only was corrected before candidate timing. Binary identity isolates
core code generation; this study does not measure core throughput at new paths.

## Costs, correctness and restoration

X86 decoder state grows from 312 to 600 bytes. After both dynamic raw and gzip
use, independent table caches can retain roughly 40 KiB rather than sharing
roughly 20 KiB; gzip scratch is additional in either case. This is a structural
cache estimate, not an allocator or peak-RSS measurement. C's reused accelerator
worker reports 560,994 text / 19,592 data bytes versus A's 527,626 / 18,920
(`size`): +33,368 text and +672 data. Its file grows 32,480 bytes. B text is
560,770 bytes. These are maintenance, memory and linked-size costs, not a free
transfer of the shared-core gain.

Both generated variants pass 241 all-feature x86 workspace tests and clippy.
The new public correspondence test checks poisoned output, failures, limits,
truncations, suffix consumption, random malformed streams, release and
interleaved raw/gzip use against core. ARM fallback tests and clippy pass.
Initial compile/private-visibility diagnostics remain in the archived logs;
all fixes precede candidate measurements. These finite checks do not replace
Lean differential, bounded fuzz or package validation of a retained backend.

Production is restored to A after the diagnostic as planned. Both hosts pass
240 all-feature workspace tests and clippy after restoration; all five rebuilt
workers on each host match the saved baseline bytes. No ARM/small/fresh
performance, five-session finals, new Lean/fuzz/package gate or independent
evaluation follows in this study. All prior independent pools remain spent.

The [receipt](../scripts/reports/library-decode-v27-owned-raw.json.gz) includes
generated and full timed sources, generator/templates, all observations,
host/binary/linked-size inventories, correctness and restoration logs. Its
checker replays generation, source/image isolation, timing analyses and exact
restoration. Ten integrity tests reject changed core/kernel code, changed
workers, missing observations, same-path controls and production promotion.
Both commands run in CI:

```sh
python3 scripts/archive_v27_owned_raw.py --check
python3 scripts/test_v27_owned_raw.py
```

## Combinations and next decision

Changes can interact beneficially: one may remove a dependency, allocation or
cache bottleneck that hides another's benefit. Source/compiler layout can also
produce interactions without an algorithmic explanation. V27 shows a useful
combined arrangement despite copying alone being negative, while avoiding the
core code-generation change that invalidated v23/v24/v26. It is **not** a
same-study factorial proof of synergy: shared-core fall-through is absent.
That requires A, X, Y and X+Y measured in one controlled study, followed by
evaluation not used for selecting the combination.

Before retaining this copy, decide whether ~33 KiB linked text, an extra table
cache and 1370 duplicated runtime lines are worth a roughly 4% primary signal.
Then run ARM/small/fresh regression screens, file-level checks and five-session
finals, followed by full correctness/fuzz/package gates. This diagnostic alone
does not authorize a release throughput claim or extend v18 independent evidence.
