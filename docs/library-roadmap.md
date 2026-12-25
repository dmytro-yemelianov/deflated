# Library roadmap

**2026-12-25: the project is frozen.** No new features, optimization campaigns
or performance qualification are planned. Correctness fixes remain welcome.

## Why

- The proofs are about the Lean model. Only finite differential, reference and
  fuzz testing connects the Rust code to it.
- The niche is occupied. [lean-zip](https://github.com/kim-em/lean-zip) proves
  the round trip for the Lean code it runs;
  [gzip-verified](https://github.com/tjark/gzip-verified) does so for C code
  extracted from GNU Gzip. For ordinary use, `miniz_oxide` and `zlib-rs` are
  established.
- Qualifying v22 would refine one narrow performance figure without changing
  either point.

## Conditions for resuming

Either one is enough:

1. **A real need.** A specific user, or one of the author's own projects, needs
   this library. Scope the work to that need.
2. **A proof about the Rust code.** Translate the portable `deflate-core` decoder
   with Charon/Aeneas and prove refinement to `spec/Deflate/`.

For the second, start with a bounded probe, as follows.
It answers whether the decoder translates and what blocks it. It needs an explicit decision and is not scheduled.

The [first attempt](adr/0003-rust-lean-bridge.md) did not answer this: Charon
failed to build with the project's stable Rust 1.88, so no decoder code was ever
translated. A new probe should use Charon's own pinned toolchain.

## Earlier decision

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
| Which decoder is retained? | V22. Decoder modules still match `729027f`; later API fixes change only `error.rs`, `gzip.rs` and `zip.rs` |
| Is the API/package usable? | Whole-buffer and reusable APIs, package/external/no_std consumer checks pass; API remains provisional |
| Is v22 faster? | Development real raw paired medians improve 6.86% x86 / 1.10% ARM against v18, with documented latency/size costs |
| Is current v22 independently competitive? | Not evaluated on unused release data |
| What independently qualified? | V18 only: 7/64 declared cells, all ARM; that corpus is now spent |
| Is the Rust library formally verified? | No; model proofs plus finite Rust differential/reference/fuzz evidence |

See the [v22 report](library-decode-v22-report.md) and the
[v18 independent result](library-decode-v18-independent.md). Cross-study
percentages cannot be combined into a general speed claim.

## Cancelled qualification

The bounded qualification of v22 for arm64 small raw decoding, proposed in the
[audit](library-development-audit.md#one-next-priority-and-its-stopping-rule), is
cancelled by the freeze. No corpus was acquired and no evaluation was run, so
v22 remains without independent performance qualification.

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
