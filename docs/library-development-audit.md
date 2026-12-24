# Library development audit — 2026-10-25

**Decision: close the decoder micro-optimization campaign and retain v22.**
V27 stays an archived diagnostic. No follow-up kernel variants, layout probes,
combination search or duplicated accelerator decoder are scheduled. The one
remaining priority is a bounded qualification of the unchanged v22 library.

## Product and present state

The product is a Rust whole-buffer raw DEFLATE/gzip library with convenient and
reusable APIs, bounded decoded output and compatible framing. Its portable core
uses `no_std` + `alloc`, no runtime dependencies and no unsafe code. Optional
CRC/BMI acceleration lives in a separate crate. Compression remains available;
the earlier encoder/DSC1 research remains closed.

The current runtime is v22 (`729027f`). At audit baseline `d7d3bdf`, both crates'
entire `src` trees match that revision exactly. The five subsequent studies
v23–v27 retained **zero runtime changes**. "Production" in those reports means
the retained implementation: packages are unpublished and the 0.1 API is
provisional. There is no deployed-release claim.

## What the work delivered

| Work | Disposition | Result that remains useful |
|---|---|---|
| [v1–v11 foundations](library-roadmap-history.md#current-implementation) | Retained | Buffer APIs, reusable tables, bounded packed decoding, copy/CRC/header improvements and optional CRC backend |
| [v12 loop reshaping](library-decode-v12-report.md) | Rejected | Small source rearrangements did not reliably improve the paired result |
| [v13 profiling](library-decode-v13-x86-counters.md) | Diagnostic | Motivated the next architectural changes |
| [v14](library-decode-v14-report.md), [v15](library-decode-v15-report.md), [v17](library-decode-v17-report.md), [v18](library-decode-v18-report.md) | Retained | Smaller roots/subtables, refill/BMI path, cheaper dynamic setup, action/CRC improvements and cached header lookahead; batched timing fixes tiny-input measurement |
| [v16](library-decode-v16-holdout-report.md), [v17 release test](library-release-evaluation.md), [v18 independent](library-decode-v18-independent.md) | Completed evaluations | Establish limited workload-specific evidence, including failures; all these independent pools are spent |
| [v19](library-decode-v19-report.md), [v20](library-decode-v20-report.md), [v21](library-decode-v21-report.md) | Runtime candidates rejected | Profiles and correspondence/fuzz coverage remain; no retained kernel improvement |
| [v22 initialized-output reuse](library-decode-v22-report.md) | Retained baseline | +6.86% x86 / +1.10% ARM real raw paired development medians; known tiny-gzip and linked-size costs |
| [v23](library-decode-v23-report.md), [v24](library-decode-v24-report.md), [v26](library-decode-v26-report.md) | Rejected | Accelerator gains fail core regression protection |
| [v25](library-decode-v25-report.md), [v27](library-decode-v27-report.md) | Archived diagnostics | Shared-buffer comparison and accelerator isolation clarify the boundary; neither is a library change |

These percentages use different baselines and sometimes different timers,
corpora and call contexts. They cannot be added or compounded into one overall
speedup. The measurements compare specific implementations and builds; they
do not isolate a programming-language or functional-programming effect.

## What the evidence supports

V18's frozen independent evaluation has **7 qualifying cells out of 64, all on
arm64**: fresh tiny inputs and selected small/raw contexts. No x86 or bulk cell
qualifies. The original both-reference rule, confidence bounds and worst-file
guard remain unchanged. This is evidence for v18's frozen workers, not v22.

V22 passes its two-host development regression protocol and finite correctness
checks: 236 default / 240 all-feature workspace tests, 20,197 Rust/Lean/zlib
streams, 1,654 framing checks and 48,450,673 bounded fuzz inputs across fourteen
runs, plus package/external/no_std consumers. Its real raw paired development
gain is +6.86% x86 / +1.10% ARM. Two tiny x86 reused-gzip cases add about 5–6 ns;
the reusable-core worker's text+data grows 6200 bytes on x86 and 16384 on ARM.
There is **no independent competitive-speed qualification for current v22**.
The Lean theorems concern the model; Rust has finite differential evidence,
not a refinement proof. See the [verification boundary](verification-boundary.md).

V27's copy plus fall-through gives +3.97% x86 development raw, with an OTel
file loss of 4.46%. The proposal adds 1370 private runtime lines, 33,368 linked
text bytes, 288 bytes of decoder state and a separate table cache. It has only
the primary development screen and finite tests. This audit declines its
maintenance cost and further qualification work for the present scope; the
positive signal does not imply production readiness or a proof of synergy.

## Why this campaign ends

The foundations and earlier structural changes produced retained improvements.
The last five studies added evidence and tooling without improving the library.
Repeated selection on the same four real development files increasingly answers
"does this build win here?". Some unchanged-source paths regress, and matching
normalized instructions does not establish the cause of whole-worker timing.
More layout variants or arbitrary combinations have no bounded product payoff.

Combinations can help, but a factorial search introduces more hypotheses and
still needs evaluation on unused data. It is not a reason to reopen this loop.
Correctness fixes and normal library maintenance remain in scope.

## One next priority and its stopping rule

**Qualify frozen v22 for arm64 small raw whole-buffer decoding.** This is a
prospective target chosen from the strongest nearby independent v18 evidence,
not a newly established v22 claim or an identified customer workload. Small
keeps the existing band: decoded size >=1 KiB and <64 KiB. Evaluate both crates,
fresh and reused state/output: four declared cells, all reported.

This is one bounded evaluation, not another optimization campaign:

1. Freeze the exact v22 source/builds. Commit one new source lock, licenses and
   full protocol before acquiring bodies; all previous independent pools stay
   spent. Specify corpus breadth and the run budget before acquisition.
2. Use the existing native versions, same-packet comparisons and allocation
   contexts. Preserve the per-cell rule against both references: median ratio
   >=1, source-cluster-bootstrap 95% lower bound >=1, and no per-file geometric
   mean below 0.90. Keep correctness, memory and linked-size evidence visible.
3. Run that corpus once under the fixed protocol; report all four cells and
   any invalid measurement or correctness failure. Do not change the candidate,
   substitute files or narrow the declared cells after seeing results.
4. End with a verdict. A pass supports only its exact v22 workload. A valid
   failure closes this performance target with documented gaps. An invalid
   study closes as inconclusive with its reason. None automatically schedules
   tuning, a replacement corpus or an expanded architecture/format matrix.

The evaluation has **not been started by this audit**. Publication, streaming,
C ABI, other formats/architectures and new optimization work remain separate
scopes. A demonstrated application bottleneck can justify a future scoped
change; an open list of possible optimizations cannot.

## Audit verification

The audit checks the retained source against `729027f` and replays the v22 and
v27 receipts. It changes documentation only; it does not rerun decoder timing,
fuzzing or the Lean corpus. Historical reports, candidate sources, receipts and
CI checks remain intact. The preceding chronological roadmap is preserved as
an [explicitly historical snapshot](library-roadmap-history.md).
