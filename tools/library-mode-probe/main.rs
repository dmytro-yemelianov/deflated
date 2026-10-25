//! Diagnostic only. BMI calls require the feature check in `backends`.
use mode_core::{Error, InflateResult, Workspace};
use std::{env, fs, hint::black_box, time::Instant};

type Decode = unsafe fn(&mut Workspace, &[u8], &mut Vec<u8>, usize) -> Result<InflateResult, Error>;
type State = unsafe fn(&mut Workspace, &[u8], &mut Vec<u8>, usize) -> (Result<(), Error>, usize);

#[derive(Clone, Copy)]
struct Kernel {
    decode: Decode,
    state: State,
}
#[derive(Clone, Copy)]
struct Backend {
    name: &'static str,
    initialized: bool,
    old: Kernel,
    new: Kernel,
}

#[inline(never)]
fn portable<const NEW: bool, const INIT: bool>(
    w: &mut Workspace,
    p: &[u8],
    o: &mut Vec<u8>,
    n: usize,
) -> Result<InflateResult, Error> {
    w.decode::<NEW, INIT>(p, o, n)
}
#[inline(never)]
fn portable_state<const NEW: bool, const INIT: bool>(
    w: &mut Workspace,
    p: &[u8],
    o: &mut Vec<u8>,
    n: usize,
) -> (Result<(), Error>, usize) {
    w.check_state::<NEW, INIT>(p, o, n)
}

#[cfg(target_arch = "x86_64")]
#[inline(never)]
#[target_feature(enable = "bmi1,bmi2,lzcnt,popcnt")]
fn bmi<const NEW: bool>(
    w: &mut Workspace,
    p: &[u8],
    o: &mut Vec<u8>,
    n: usize,
) -> Result<InflateResult, Error> {
    w.decode::<NEW, false>(p, o, n)
}
#[cfg(target_arch = "x86_64")]
#[inline(never)]
#[target_feature(enable = "bmi1,bmi2,lzcnt,popcnt")]
fn bmi_state<const NEW: bool>(
    w: &mut Workspace,
    p: &[u8],
    o: &mut Vec<u8>,
    n: usize,
) -> (Result<(), Error>, usize) {
    w.check_state::<NEW, false>(p, o, n)
}

fn backends() -> Vec<Backend> {
    // Only x86 appends the checked BMI backend.
    #[allow(unused_mut)]
    let mut result = vec![
        Backend {
            name: "portable-legacy",
            initialized: false,
            old: Kernel {
                decode: portable::<false, false>,
                state: portable_state::<false, false>,
            },
            new: Kernel {
                decode: portable::<true, false>,
                state: portable_state::<true, false>,
            },
        },
        Backend {
            name: "portable-initialized",
            initialized: true,
            old: Kernel {
                decode: portable::<false, true>,
                state: portable_state::<false, true>,
            },
            new: Kernel {
                decode: portable::<true, true>,
                state: portable_state::<true, true>,
            },
        },
    ];
    #[cfg(target_arch = "x86_64")]
    if std::is_x86_feature_detected!("bmi1")
        && std::is_x86_feature_detected!("bmi2")
        && std::is_x86_feature_detected!("lzcnt")
        && std::is_x86_feature_detected!("popcnt")
    {
        result.push(Backend {
            name: "bmi-legacy",
            initialized: false,
            old: Kernel {
                decode: bmi::<false>,
                state: bmi_state::<false>,
            },
            new: Kernel {
                decode: bmi::<true>,
                state: bmi_state::<true>,
            },
        });
    }
    result
}

fn reference(packet: &[u8], out: &mut Vec<u8>, limit: usize) -> (Result<(), Error>, usize) {
    use mode_core::{
        bitstream::BitReader,
        block::{
            BlockType, decode_huff_block, read_block_header, read_dynamic_tables, read_stored,
        },
    };
    out.clear();
    let mut r = BitReader::new(packet);
    let result = (|| loop {
        let header = read_block_header(&mut r)?;
        match header.btype {
            BlockType::Stored => {
                let budget = limit.saturating_sub(out.len());
                read_stored(&mut r, out, budget)?;
            }
            BlockType::Fixed => decode_huff_block(
                &mode_core::huffman::fixed_litlen(),
                &mode_core::huffman::fixed_dist(),
                &mut r,
                out,
                limit,
            )?,
            BlockType::Dynamic => {
                let (l, d) = read_dynamic_tables(&mut r)?;
                decode_huff_block(&l, &d, &mut r, out, limit)?;
            }
        }
        if header.is_final {
            return Ok(());
        }
    })();
    (result, r.bit_pos())
}

fn check(packet: &[u8], expected: &[u8], backends: &[Backend]) {
    let mut full = Vec::new();
    if reference(packet, &mut full, expected.len().max(65536))
        .0
        .is_ok()
    {
        assert_eq!(full, expected, "full scalar output differs from expected");
    }
    let mut workspace = Workspace::default();
    let mut ends: Vec<_> = (0..=packet.len().min(64))
        .chain(packet.len().saturating_sub(16)..=packet.len())
        .chain((0..=packet.len()).step_by((packet.len() / 7).max(1)))
        .collect();
    ends.sort_unstable();
    ends.dedup();
    let mut checks = 0;
    for end in ends {
        for limit in [
            0,
            1,
            263,
            264,
            265,
            8191,
            8192,
            expected.len().saturating_sub(1),
            expected.len(),
            expected.len() + 264,
        ] {
            let input = &packet[..end];
            let mut want = Vec::new();
            let reference = reference(input, &mut want, limit);
            for backend in backends {
                for kernel in [backend.old, backend.new] {
                    let mut out = vec![0xa5; expected.len().max(65536)];
                    // SAFETY: backends contains ordinary safe entries, or BMI
                    // entries inserted only after checking all four features.
                    let result = unsafe { (kernel.state)(&mut workspace, input, &mut out, limit) };
                    assert_eq!(
                        (&result, &out),
                        (&reference, &want),
                        "{} end={end} limit={limit}",
                        backend.name
                    );
                    // The public-style result must clear output on errors too.
                    out.resize(expected.len().max(65536), 0x7b);
                    // SAFETY: same checked kernel list as above.
                    let public = unsafe { (kernel.decode)(&mut workspace, input, &mut out, limit) };
                    match &reference.0 {
                        Ok(()) => {
                            assert_eq!(public.unwrap().bytes_consumed, reference.1.div_ceil(8));
                            assert_eq!(out, want);
                        }
                        Err(error) => {
                            assert_eq!(public, Err(*error));
                            assert!(out.is_empty());
                        }
                    }
                    checks += 1;
                }
            }
        }
    }
    println!("{{\"checks\":{checks},\"backends\":{}}}", backends.len());
}

#[allow(clippy::too_many_arguments)]
fn sample(
    workspace: &mut Workspace,
    packet: &[u8],
    expected: &[u8],
    out: &mut Vec<u8>,
    backend: &Backend,
    kernel: Kernel,
    session: usize,
    comparison: &str,
    arm: &str,
    ordinal: usize,
    origin: Instant,
) {
    let batch = ((8 << 20) / expected.len().max(1)).clamp(1, 65536);
    let decode = black_box(kernel.decode);
    let output_address = out.as_ptr() as usize;
    for _ in 0..batch {
        // SAFETY: checked by backends; pointer never comes from external input.
        let result =
            unsafe { decode(workspace, packet, out, expected.len()) }.expect("warm decode");
        assert_eq!(result.bytes_consumed, packet.len());
        assert_eq!(result.bytes_written, expected.len());
    }
    assert_eq!(out, expected);
    let begin = origin.elapsed().as_nanos();
    let clock = Instant::now();
    let mut iterations = 0u64;
    loop {
        for _ in 0..batch {
            // SAFETY: the same feature-checked pointer used during warmup.
            unsafe {
                decode(
                    black_box(&mut *workspace),
                    black_box(packet),
                    black_box(&mut *out),
                    expected.len(),
                )
            }
            .expect("decode");
        }
        iterations += batch as u64;
        if clock.elapsed().as_nanos() >= 100_000_000 {
            break;
        }
    }
    let elapsed = clock.elapsed().as_nanos();
    assert_eq!(out, expected);
    assert_eq!(out.as_ptr() as usize, output_address);
    println!(
        "{{\"backend\":\"{}\",\"session\":{session},\"comparison\":\"{comparison}\",\"arm\":\"{arm}\",\"ordinal\":{ordinal},\"function_address\":{},\"workspace_address\":{},\"input_address\":{},\"output_address\":{},\"batch_calls\":{batch},\"iterations\":{iterations},\"elapsed_ns\":{elapsed},\"begin_ns\":{begin},\"ns_per_call\":{},\"verified\":true}}",
        backend.name,
        decode as usize,
        workspace as *const _ as usize,
        packet.as_ptr() as usize,
        output_address,
        elapsed as f64 / iterations as f64
    );
}

fn main() {
    let args: Vec<_> = env::args().collect();
    assert!(
        args.len() == 4 && ["--check", "--measure"].contains(&args[1].as_str()),
        "--check|--measure PACKET EXPECTED"
    );
    let packet = fs::read(&args[2]).unwrap();
    let expected = fs::read(&args[3]).unwrap();
    let mut backends = backends();
    if args[1] == "--check" {
        check(&packet, &expected, &backends);
        return;
    }
    assert!(!expected.is_empty());
    backends.retain(|b| !b.initialized || (expected.len() >= 8192 && packet.len() >= 64));
    let mut workspace = Workspace::default();
    let mut output = expected.clone();
    let origin = Instant::now();
    let mut ordinal = 0;
    for session in 0..8 {
        for index in 0..backends.len() {
            let backend = backends[(index + session) % backends.len()];
            for pair_index in 0..2 {
                let ab = (pair_index + session) % 2 == 1;
                let comparison = if ab { "ab" } else { "aa" };
                for position in 0..2 {
                    let right = (position + session / 2) % 2 == 1;
                    let arm = if right { "right" } else { "left" };
                    let kernel = if ab && right {
                        backend.new
                    } else {
                        backend.old
                    };
                    sample(
                        &mut workspace,
                        &packet,
                        &expected,
                        &mut output,
                        &backend,
                        kernel,
                        session,
                        comparison,
                        arm,
                        ordinal,
                        origin,
                    );
                    ordinal += 1;
                }
            }
        }
    }
}
