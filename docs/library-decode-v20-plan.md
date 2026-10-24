# V20: current x86 profile, then one structural candidate

Base `8e4ba6c` retains the frozen v18 decoder `ae416b9`. Independent v16,
v17 and v18 corpora are spent. Use only the unchanged v11 four-file and
v15 thirteen-case development pools.

First sample the current x86 core and BMI accelerator on Go/Inter raw
Python-zlib packets, CPU 1: cycles, precise retired branch misses and L1
load misses, >=3 seconds per run. Record cycles for the same native reference
workers. Keep every sampled PC, mmap/ELF translation, binary/source/input hash
and exact decoded-output check. Use current source ranges, not v13's ranges.

Line-table builds differ from stock release code. Profile both builds, compare
their disassembly and retain a paired timing control. Source attribution from
line builds is diagnostic and must not be presented as exact stock-binary
cost. Stock profiles identify actual hot functions/PCs and corroborate the
direction. Do not infer a causal cycle budget from sampling percentages.

Choose one structural source change only after these profiles. Avoid the four
rejected v19 candidates. Record its hypothesis and patch before timing. First
run exact-state/copy/action tests, then three rotated reused-state sessions,
batched clocks >=50 ms, zlib/zlib-ng/libdeflate at level 6, raw/gzip, x86 core
and accelerator against immutable v18 workers. A/A calibrates host noise.
Promotion requires raw paired median >=+2% or pooled >=+3% with a positive
paired median; investigate per-file medians worse than -5%. On ARM and the
small pool, require raw/gzip medians no worse than -2%. No threshold changes
after seeing timings. Preserve any rejection with its complete observations.

A retained change needs five-session two-host finals, separate instruction/
cycle/branch screens, full scalar/Lean differentials, both Rust test configs
and bounded core/accelerator fuzzing. Development gains do not extend the old
independent claims. A new release claim needs newly preregistered data.

The current line profile puts mask/action extraction at ~22% of Go core
cycles and identifies the distance value dependency before history loads.
The chosen candidate precomputes the extra-bit mask in a 64-bit distance
root entry on x86. Only that root grows (2 to 4 KiB); literal/length and
code-length roots retain u32 entries, and ARM retains the narrow distance
entry. The bulk match lookup returns the ordinary action plus its value
from one wide load. Scalar/tail behavior is unchanged. No conditional
shortcut, new CPU feature, runtime dependency or unsafe operation is added.

Build and save baseline and candidate in the same checkout/target directory
on each host, with identical flags, to control source-path/layout effects.
The line-info timing control itself moves raw by +2.4% core / +3.0% accel,
so source-attribution shares are explicitly limited to that diagnostic build.

For this one candidate, collect the existing runner's full five-session x86
matrix for both implementations and both development pools directly. This
strengthening is fixed before inspecting candidate timings; acceptance
thresholds and the requirement for subsequent ARM checks remain unchanged.

The five-session bulk mask result is below the raw gate (+0.70% core,
-1.24% accelerator). Preserve it and restore narrow entries. A follow-up
addresses the same distance dependency: borrow the root slice once before
the batch, so the inner lookup can use that pointer directly. Compare the
stock and modified hot-function instruction streams before timing. If LLVM
already performs this transformation, reject it without a timing run. If the
compiled loop changes, apply the original three-session x86 screen and all
unchanged acceptance/regression rules.
