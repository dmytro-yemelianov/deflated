# Final library evaluation — preregistration

This protocol is written before acquiring or timing the reserved test bodies.
The v17 development results informed the candidate, not the selection below.

## Candidate and references

Freeze the source revision and four Rust 1.88.0 release workers on each host:
core/accelerator, fresh/reused state. `library_bench.py freeze` records every
decoder source, relevant manifest, controller, driver and binary SHA-256.
Both Rust workers must match their freezes before a run. Sources and binaries
are checked again after timing; no candidate change is allowed during this
evaluation. A correctness failure stops the study and is reported unfixed.

Use the same locked zlib-ng 2.3.3 and libdeflate 1.26 sources as v16/v17,
with their native raw/gzip APIs. Build/reference hashes stay in each receipt.
Hosts: Apple M5/macOS arm64 and Intel i7-8700/Linux x86-64 (raps-ci). Pin Linux
to CPU 1. Both machines are shared; record load and report that limitation.

## Corpus

`library_release_corpus.py` selects every identity-extracted **test** source
with a pinned Git blob in `scripts/new_methods_sources.json`. This fixes eleven
bodies: ruby, pandoc, bitcoin, owid-co2, source-code-pro, nbformat, beam,
prometheus, elasticsearch, nominatim and mongodb. Verify source bytes, declared
lengths and license pins. Exclude jq-archive, which lacks a blob pin and is
already compressed. The 32 MiB acquisition cap accommodates the declared CSV.

Add a 600-byte prefix of every body and a concatenation in inventory order.
Use the v16 bands: tiny <1 KiB, small <64 KiB, medium <1 MiB, large otherwise.
Tiny prefixes are derived witnesses. The CSV and concatenation overlap, so
the large-band confidence interval has limited independence. Do not redistribute
bodies. Archive metadata, license references and hashes only.

These bodies have not been used for library tuning. This evaluation spends the
reserved test partition: subsequent tuning needs new independent release data.

## Measurements and analysis

Encode every case with Python zlib, zlib-ng and libdeflate at levels 1/6/9,
raw and gzip. Cross-decode every packet with Python zlib. Every implementation
must reproduce the bytes and reject truncation, suffix, wrong size and bad gzip
CRC before timing. Core occupies `candidate`; accelerator occupies `baseline`.

Run five rotated serial sessions per context and architecture, with batched
clock reads and at least 50 ms per decoder/packet sample. Measure both fresh
state/output and reused state/output. First-call latency is descriptive only.
Do not mix contexts or framings in a speed claim.

Use the unchanged v16 decision rule in `library_holdout_analyze.py`: per-packet
ratios use medians over sessions; each architecture × context × size band ×
framing × implementation cell must, against **both** references, have median
ratio ≥1, a 95% source-cluster-bootstrap lower bound ≥1 (10,000 resamples,
seed 16), and no case geometric-mean ratio below 0.90. Report every cell.
A useful-workload claim requires at least one qualifying cell, rather than
an aggregate throughput win. No claim extends to unmeasured workloads.

Run the fixed v16 malformed mutations on zlib level-6 packets and compare all
four implementations with Python zlib. Any disagreement or crash attributable
to core/accelerator stops the study. Measure cold whole-process peak RSS using
GNU time's direct-child accounting on Linux and spawned-worker ru_maxrss on
macOS; the Linux parent-image regression test must pass first. Memory is
descriptive and does not decide the performance gate.

Report linked decoder size separately from executable/runtime overhead and
from full shared libraries containing encoders. Verify both packaged archives
through external consumers before preparing any release. Nothing is uploaded
by these checks; a performance failure leaves the package in development.
