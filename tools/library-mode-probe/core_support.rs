use super::*;
use crate::decode_table::fixed_tables;
use crate::inflate::InflateResult;

#[derive(Default)]
pub struct Workspace {
    tables: DynamicTables,
}

impl Workspace {
    #[inline(always)]
    pub fn decode<const NEW: bool, const INITIALIZED: bool>(
        &mut self,
        input: &[u8],
        out: &mut Vec<u8>,
        limit: usize,
    ) -> Result<InflateResult, Error> {
        let (result, bits) = self.check_state::<NEW, INITIALIZED>(input, out, limit);
        if let Err(error) = result {
            out.clear();
            return Err(error);
        }
        Ok(InflateResult {
            bytes_consumed: bits.div_ceil(8),
            bytes_written: out.len(),
        })
    }

    #[inline(always)]
    pub fn check_state<const NEW: bool, const INITIALIZED: bool>(
        &mut self,
        input: &[u8],
        out: &mut Vec<u8>,
        limit: usize,
    ) -> (Result<(), Error>, usize) {
        if !INITIALIZED {
            out.clear();
        }
        let mut reader = BitReader::new(input);
        let result = if INITIALIZED {
            blocks_initialized::<NEW>(&mut self.tables, &mut reader, out, limit)
        } else {
            blocks_legacy::<NEW>(&mut self.tables, &mut reader, out, limit)
        };
        (result, reader.bit_pos())
    }
}

#[inline(always)]
fn batch<const NEW: bool, const FALL: bool, L: TokenTable, D: TokenTable>(
    lit: &L,
    dist: &D,
    input: &[u8],
    offset: usize,
    out: &mut [u8],
    cursor: usize,
) -> (usize, usize, bool) {
    if NEW {
        candidate::decode_batch::<FALL, L, D>(lit, dist, input, offset, out, cursor)
    } else {
        super::decode_batch(lit, dist, input, offset, out, cursor)
    }
}
