# verified-deflate

A raw DEFLATE (RFC 1951) decoder and compressing encoder with gzip and minimal
single-entry ZIP framing in Rust. The portable core has zero runtime
dependencies; an optional accelerated crate supplies optimized backends. An
executable Lean 4 model describes the core semantics.

**Status: frozen (2026-12-25).** The library works and stays available as is;
no new features, optimization or performance qualification are planned. The
Lean proofs cover the model, not the Rust code, and verified DEFLATE already has
stronger projects, such as [lean-zip](https://github.com/kim-em/lean-zip). The
[roadmap](docs/library-roadmap.md) gives the reasons. Work resumes only if a
specific user or one of the author's own projects needs the library, or to prove
that the Rust decoder refines the Lean model. The decoder is v22 (`729027f`) with later API fixes. The 0.1 API is
provisional and nothing is published.

The [development audit](docs/library-development-audit.md) closes the open-ended
experiment loop and records the retained changes, rejected candidates and costs.
Five studies after v22 added no runtime change. V27's private decoder copy stays
archived; its roughly 4% x86 development signal does not justify integration
and further qualification work in the current scope.

The [v22 development result](docs/library-decode-v22-report.md) improves real raw
paired medians by 6.86% on x86 and 1.10% on ARM against v18, with known tiny-gzip
latency and linked-size costs. Current v22 has no independent speed qualification.
The earlier [v18 independent evaluation](docs/library-decode-v18-independent.md)
qualifies seven of 64 declared cells, all on ARM; those results belong to its
frozen implementation and corpus. No general competitive-speed claim follows.

The planned qualification of v22 for ARM small raw decoding is cancelled.
See the [core usage guide](crates/deflate-core/README.md) and
[optional accelerator guide](crates/deflate-accel/README.md) for the APIs.
Experiment chronology and reproduction links remain in the
[historical roadmap](docs/library-roadmap-history.md).

The earlier compression research remains closed and its immutable evidence is
retained. The [historical handover](docs/handover.md) and
[closure report](docs/new-methods-report.md) describe that study, not the scope
of the new library work.
- `crates/deflate-core/` — the decoder and encoder. `no_std`, no runtime
  dependencies, `#![forbid(unsafe_code)]`.
- `crates/deflate-accel/` — opt-in accelerated decoding; dependencies are kept
  outside the portable core.
- `spec/Deflate/` — the Lean 4 model and kernel-checked proofs, with headline
  theorems checked for standard axioms only,
  with no `sorry`, no `admit` and no `native_decide`.
- `oracles/` — a differential harness running `deflate-core`, the Lean model,
  and `zlib` over the same corpus, with optional `lean-zip` advisories.
- `fuzz/` — decoder, reuse, framing and experimental `cargo-fuzz` targets;
  see the [target descriptions](fuzz/README.md).

**What is proved, and what is not.** The theorems are statements about the
Lean model, not about the Rust binary. Nothing is extracted from or to Rust.
What connects them is the differential harness, which is test evidence over a
finite corpus. `vdeflate` is never "formally verified". Read
[docs/verification-boundary.md](docs/verification-boundary.md) before quoting
any correctness claim, and [docs/conformance.md](docs/conformance.md) for
feature-by-feature coverage.

Lean proves general decoder fuel non-exhaustion (`decode_never_exhausts`)
and custom block-splitting round trips (`decode_compressSplit`) for every
checked policy, alongside initial gzip and ZIP framing proofs.

## Build

    make          # cargo build --release + lake build
    make test     # cargo test, Lean gate, differential harness
    make fuzz     # 60s per fuzz target
    make size     # reproducible binary-size measurement
    make perf     # decode and compress throughput against miniz_oxide
    make profile  # where decode and encode time go (macOS, needs samply)
    make research-check # audit retained research tooling and artifacts

Needs Rust 1.88 (edition 2024), elan with Lean v4.30.0, and Python 3.
The optional optimizer campaign needs Python 3.12+ and a local research venv.

## Retained research

Historical compression research commands and reports are retained for reproduction.
They do not schedule new searches; `research-poc`, `research-search`, `research-campaign`
and `research-policy` explicitly run historical experiments when invoked.
The closed tuning investigation covered multidimensional parameter search,
GPU-assisted proposals, synthetic generators and verification gates. Its
bounded spikes and PoC are in
[docs/autotuning-investigation.md](docs/autotuning-investigation.md).
The validated parameter adapter, CPU search commands and first synthetic
results are in [docs/cpu-search-report.md](docs/cpu-search-report.md).
The larger mixed-workload experiment and full-file validation are in
[docs/cpu-search-campaign-report.md](docs/cpu-search-campaign-report.md).
The context-policy experiment, including negative adaptation findings, is in
[docs/context-policy-report.md](docs/context-policy-report.md). Completed stages
are recorded in [the completion audit](docs/autotuning-completion-audit.md).
The trained feature/latent ensembles and CPU/Metal crossover are compared in
[docs/trained-surrogate-report.md](docs/trained-surrogate-report.md).
The mixed-variable Bayesian comparison and observed wall-time frontiers are
in [docs/bayesian-search-report.md](docs/bayesian-search-report.md).
The exact fixed-cost oracle, native parser and eight hash/history layouts are
evaluated in [docs/encoded-cost-report.md](docs/encoded-cost-report.md), including
the rejected size/CPU tradeoff and reproducible synthetic construction witnesses.
The stored/fixed/dynamic block-type experiment and its Lean model boundary are
in [docs/mixed-block-report.md](docs/mixed-block-report.md).
The frozen ten-session final evaluation, direct miniz comparisons, RSS/linked-size
gates and retained size policy are in [docs/final-tuning-report.md](docs/final-tuning-report.md).

The CLI supports raw streams (`-c`, `-d`) and gzip (`-zc`, `-zd`).
`--stored` selects stored blocks for either compression mode; `--limit N`
bounds decompression, cumulatively across gzip members. ZIP creation and
extraction are library APIs in `deflate_core::zip`.

## Known gaps

- The default encoder uses a hash-chain matcher with one-step lazy matching and
  per-block dynamic or fixed Huffman codes (16384 tokens by default; stored
  when smaller). `deflate_with_level` exposes Fast, Balanced (the default),
  and Best presets for different speed/size tradeoffs. They use four-byte
  chains with separate short-match coverage; Best also tunes block splits.
  See the corpus measurements in [docs/tuning-report.md](docs/tuning-report.md)
  and the synthetic baseline in [docs/perf-report.md](docs/perf-report.md).
  `decode (compress find lf x) = x`
  is proved in Lean for every finder, every length heuristic `lf` and every
  input; the Rust encoder is linked to it by mirroring and differential
  testing only, and the length heuristic is unproved but checked, with a fixed
  fallback (ADR 0007). `lean-zip` is not installed here, so it contributes
  no differential result.
- Current v22 has development improvements but lacks independent performance
  qualification. Earlier v18 results leave x86, bulk and larger-gzip gaps;
  the [audit](docs/library-development-audit.md) separates those historical
  findings from claims supported for the current implementation.
- ZIP supports one stored or DEFLATE entry on one disk, including standard
  data descriptors. ZIP64 and encryption are unsupported. Lean proves
  round trips for minimal single-member gzip and canonical single-entry
  stored ZIP; optional gzip headers, concatenation, ZIP DEFLATE entries and
  descriptors remain outside those framing models.
- No refinement proof connects the Lean model and the Rust code. ADR 0003
  records the Charon/Aeneas spike result.

## License

Licensed under either of [Apache License 2.0](LICENSE-APACHE) or
[MIT license](LICENSE-MIT) at your option.
