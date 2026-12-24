#![no_main]
use deflate_core::{Decompressor, gunzip_into, inflate_into};
use libfuzzer_sys::fuzz_target;
use std::cell::RefCell;

thread_local! {
    static DECODER: RefCell<(Decompressor, Vec<u8>)> = RefCell::new((Decompressor::new(), Vec::new()));
}

fuzz_target!(|data: &[u8]| {
    let Some((&flags, packet)) = data.split_first() else {
        return;
    };
    let compressed;
    let packet = if flags & 16 != 0 {
        compressed = if flags & 1 == 0 {
            deflate_core::deflate(packet)
        } else {
            deflate_core::gzip::gzip(packet, 0).unwrap()
        };
        &compressed[..]
    } else {
        packet
    };
    DECODER.with(|cell| {
        let mut state = cell.borrow_mut();
        let (decoder, output) = &mut *state;
        if flags & 2 != 0 {
            decoder.release_buffers();
        }
        let limit = if flags & 4 == 0 {
            65536
        } else {
            usize::from(flags)
        };
        // Keep successful output initialized across fuzz calls. Also poison
        // storage beyond some limits so it cannot accidentally become history.
        if flags & 8 != 0 {
            output.resize(usize::from(flags) * 257, 42);
        }
        let mut expected = vec![99; 64];
        if flags & 1 == 0 {
            assert_eq!(
                decoder.inflate_into(packet, output, limit),
                inflate_into(packet, &mut expected, limit)
            );
        } else {
            assert_eq!(
                decoder.gunzip_into(packet, output, limit),
                gunzip_into(packet, &mut expected, limit)
            );
        }
        assert_eq!(*output, expected);
    });
});
