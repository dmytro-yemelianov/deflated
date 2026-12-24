# V24: private batch specialization rejected

The const-policy candidate improves x86 accelerator raw paired median **4.81%**
but regresses core raw **3.61%**, exceeding the -2% guard. **Production is
restored exactly to v22 (`729027f`, unchanged at baseline `c0c4c3a`).** All five
rebuilt workers on each host match their saved baseline hashes. The candidate,
its test and its private flag remain only in the archived patch.

## Candidate and primary screen

V23's shared literal fall-through improved accelerator raw while hurting the
core initialized-output path. V24 adds a private const boolean to `decode_batch`:
ordinary `decode_tokens` selects fall-through, initialized-output batches select
the original loop. The flag adds no runtime policy state/check or public API.
The three-literal group, copies, tables, limits, fallback and fields stay unchanged.

The [plan](library-decode-v24-plan.md) fixes one candidate before timing.
Baseline/candidate workers use the same checkout/target path and Rust 1.88
release flags. Intel i7-8700/Linux, CPU 1, unchanged v11 four-file development
pool, three encoders at level 6, raw/gzip, reused state/output, three rotated
serial sessions and >=50 ms batched clocks. Pinned references stay zlib-ng
2.3.3 and libdeflate 1.26. The two-session >=20 ms identical-worker A/A control
gives +0.03% raw / -0.25% gzip; no repeat is needed.

Promotion requires accelerator raw paired median >=+2% and nonnegative pooled
raw speedup, plus core raw/gzip and accelerator gzip paired medians >=-2%.
Percentages are `baseline_ns / candidate_ns - 1`, positive faster:

| x86 implementation | Raw paired | Raw pooled | Gzip paired |
|---|---:|---:|---:|
| Core | -3.61% | -3.29% | +2.23% |
| Accelerator | +4.81% | +4.27% | -1.82% |

Core raw file medians are -4.68% Go, -2.34% Inter, -2.31% OTel and -5.43%
Vega; accelerator raw is +7.26%, +4.03%, +3.41% and +8.36%. Its gain cannot
override the core guard. No additional layout/flag variant, ARM/small/fresh
timing, final, candidate fuzzing or independent evaluation is run. No spent
independent body is read or reacquired.

## Disassembly boundary

The frozen x86 reusable-core workers' non-inlined `decode_initialized` functions
are disassembled before the primary screen. The exporter uses v20's listing
normalizer, retaining opcode/relocation bytes and bytes-only continuation rows:
1432 address rows per build, unequal streams. This is not mnemonic identity.

V24 also extracts mnemonic/operand lines, skips byte-only continuations,
canonicalizes addresses/RIP-relative locations and removes Rust symbol hashes,
retaining branch-target offsets and other operands. This comparison is refined
after the primary screen; the original preflight output is retained. Both
normalized streams contain **1307 instructions and are equal**. The checker
replays both views from the raw disassembly. Parser tests cover relocation,
hash and continuation handling and preserve branch-target differences.
Historical receipts and normalizers are unchanged.

Equal normalized bodies do not establish equal binaries, callees, relocation
targets, caller/data layout, caches, prediction or frequency. OTel also uses
the sub-8-KiB legacy raw path, so core raw is not exclusively a measurement of
this function. Larger Go/Inter/Vega regressions remain. No cause is established;
the timing guard still applies. Const-policy isolation alone is insufficient
evidence to promote.

## Correctness, restoration and replay

Both modes match canonical scalar result, bit position and partial prefix for
0..5 literal runs, terminal literals/EOB, all offsets, truncations and limits
around 264 and 8192. False-mode checks include stale initialized storage.
Existing mixed-block, stale-output, long-code and copy-boundary checks pass.

ARM candidate validation passes 237 default / 241 all-feature workspace tests,
all-feature clippy, 20,197 Rust/Lean/zlib streams and 1,654 framing checks.
X86 core tests and all-feature workspace clippy pass. After restoration ARM
passes 236/240 tests and all-feature clippy; x86 passes 240 all-feature tests
and clippy. Production source and all ten rebuilt worker hashes match the
saved v22 baseline. V22's prior fuzz/package record remains the evidence for
the unchanged retained source.

The [receipt](../scripts/reports/library-decode-v24-specialized-fallthrough.json.gz)
retains all 768 timings, per-file analyses, both disassembly views, full patch,
source/binary inventories, controls and validation logs. Its checker replays
patches, analyses and normalization, binds disassembly to timed workers, checks
const routing and enforces the backend guard/restored identity. Integrity and
parser tests run in CI.

```sh
python3 scripts/archive_v24_specialized_fallthrough.py --check
python3 scripts/test_v24_specialized_fallthrough.py
```

Before another kernel change, compare both modes in one executable with shared
input/workspace and rotated order. That can reduce cross-executable differences;
it does not automatically eliminate layout or frequency effects. This study
does not demonstrate a way to transfer the accelerator gain without costs.
