# Library roadmap

**2026-10-25: the decoder micro-optimization campaign is closed.** Retain v22
(`729027f`) as the library baseline. V27 remains an archived diagnostic; its
private decoder copy will not be integrated in the present scope.

The [development audit](library-development-audit.md) records what was retained,
what failed, the evidence limits and this stopping decision. The
[previous chronological roadmap](library-roadmap-history.md) is historical;
its lists of proposed experiments no longer schedule work.

## Product contract

Rust whole-buffer raw DEFLATE and gzip decoding, convenient and reusable APIs,
explicit output limits, compatible framing and deterministic errors. Preserve
the `no_std` + `alloc`, zero-dependency, unsafe-free portable core. Acceleration
stays optional and separately packaged. Compression remains available; earlier
encoder/DSC1 campaigns remain closed.

The 0.1 API is provisional and packages are unpublished. The
[core usage guide](../crates/deflate-core/README.md),
[accelerator guide](../crates/deflate-accel/README.md) and
[verification boundary](verification-boundary.md) describe the present library.

## Current evidence

| Question | Status |
|---|---|
| Which decoder is retained? | V22. Decoder modules still match `729027f`; later API fixes change only `error.rs`, `gzip.rs` and `zip.rs`, so freeze `729027f` itself for its qualification |
| Is the API/package usable? | Whole-buffer and reusable APIs, package/external/no_std consumer checks pass; API remains provisional |
| Is v22 faster? | Development real raw paired medians improve 6.86% x86 / 1.10% ARM against v18, with documented latency/size costs |
| Is current v22 independently competitive? | Not evaluated on unused release data |
| What independently qualified? | V18 only: 7/64 declared cells, all ARM; that corpus is now spent |
| Is the Rust library formally verified? | No; model proofs plus finite Rust differential/reference/fuzz evidence |

See the [v22 report](library-decode-v22-report.md) and the
[v18 independent result](library-decode-v18-independent.md). Cross-study
percentages cannot be combined into a general speed claim.

## One next priority

**Complete one bounded qualification of unchanged v22 for arm64 small raw
whole-buffer decoding.** Keep the existing small band (>=1 KiB, <64 KiB decoded)
and report all four core/accelerator × fresh/reused cells. This target is a
prospective hypothesis, selected before new data from nearby v18 evidence.

Freeze source/builds and commit one new corpus lock and protocol before body
acquisition. Preserve the existing both-reference confidence and worst-file
rules; use the same compressed packets and fair allocation contexts. Declare
the corpus/run budget before acquisition. No candidate changes or corpus
substitution follow results. The [audit](library-development-audit.md#one-next-priority-and-its-stopping-rule)
states the complete boundary.

Stop after the verdict: record the evidence for exactly the qualifying cells,
or record failure/inconclusive results and close the target. This does not
publish packages and does not automatically start another tuning iteration.
No new evaluation or benchmark bodies were acquired for the audit itself.

## Closed and deferred work

- Close v23/v24/v26 shared-core fall-through variants and the v25/v27 diagnostics.
  Keep their immutable evidence and reproduction tools.
- Do not integrate v27's 1370-line private copy or run further combination/layout
  searches for the current scope.
- Keep correctness fixes, documentation and ordinary library maintenance active.
- Leave streaming, C ABI, preset dictionaries, zlib framing, other architecture/
  format performance campaigns and new compression algorithms to explicit
  future scopes.

Historical measurement commands and reference/build details remain in the
[archived roadmap](library-roadmap-history.md#reproduce-the-first-diagnostic)
and individual reports. Reproduction does not reopen the campaign.
