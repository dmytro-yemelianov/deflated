use std::io::Write;
use std::process::{Command, Output, Stdio};
use std::time::{Duration, Instant};

fn run(args: &[&str], input: &[u8]) -> Output {
    let mut child = Command::new(env!("CARGO_BIN_EXE_vdeflate"))
        .args(args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    child.stdin.take().unwrap().write_all(input).unwrap();
    child.wait_with_output().unwrap()
}

#[test]
fn stored_gzip_uses_stored_blocks() {
    let input = vec![b'a'; 4096];
    let compressed = run(&["-zc", "--stored"], &input);
    assert!(compressed.status.success());
    assert_eq!((compressed.stdout[10] >> 1) & 3, 0);
    let decoded = run(&["-zd"], &compressed.stdout);
    assert!(decoded.status.success());
    assert_eq!(decoded.stdout, input);
}

#[test]
fn concatenated_gzip_cli_and_later_error() {
    let mut bytes = run(&["-zc"], b"first").stdout;
    bytes.extend(run(&["-zc"], b"second").stdout);
    let decoded = run(&["-zd"], &bytes);
    assert!(decoded.status.success());
    assert_eq!(decoded.stdout, b"firstsecond");
    let limited = run(&["-zd", "--limit", "10"], &bytes);
    assert!(!limited.status.success());
    assert!(limited.stdout.is_empty());
    bytes.pop();
    let bad = run(&["-zd"], &bytes);
    assert!(!bad.status.success());
    assert!(bad.stdout.is_empty());
}

#[test]
fn checksum_errors_are_named() {
    let mut bytes = run(&["-zc"], b"first").stdout;
    let crc = bytes.len() - 8;
    bytes[crc] ^= 1;
    let bad = run(&["-zd"], &bytes);
    assert!(!bad.status.success());
    assert_eq!(bad.stderr, b"vdeflate: invalidChecksum\n");
}

#[test]
fn help_and_bad_modes_do_not_wait_for_stdin() {
    for (args, code) in [
        (&["--help"][..], 0),
        (&["-h"], 0),
        (&[], 2),
        (&["--unknown"], 2),
    ] {
        let mut child = Command::new(env!("CARGO_BIN_EXE_vdeflate"))
            .args(args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .unwrap();
        // Hold stdin open: `wait` and `wait_with_output` would close it.
        let stdin = child.stdin.take();
        let deadline = Instant::now() + Duration::from_secs(10);
        let status = loop {
            if let Some(status) = child.try_wait().unwrap() {
                break status;
            }
            if Instant::now() > deadline {
                child.kill().unwrap();
                child.wait().unwrap();
                panic!("{args:?} waited for stdin");
            }
            std::thread::sleep(Duration::from_millis(5));
        };
        drop(stdin);
        let output = child.wait_with_output().unwrap();
        assert_eq!(status.code(), Some(code), "{args:?}");
        let text = if code == 0 {
            output.stdout
        } else {
            output.stderr
        };
        assert!(text.starts_with(b"usage: vdeflate"), "{args:?}");
    }
}
