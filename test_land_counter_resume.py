"""Portable regressions for counter-format rest resume handshakes."""
import struct
import unittest
from land_extract import read_cex
from neware_extract import ExtractionError
from test_land_energy import header, step


def rest_sample(mask_count=7, rewind=7):
    def rest(t, q=12000, e=80000, current=0):
        return struct.pack('<IhhIf', t, 6000, current, q, e)
    masks = [0x03028001,0x07048001,0x0f088001,0x1f108001,0x3f208001,0x7f408001,0xff808001]
    data = header('counter16') + step(0x70) + rest(100) + rest(200)
    events = len(data)
    for code, value in [(0x803,1000),(0x203,2000),(0x1008,0x10102)]+[(code,2001) for code in masks[-mask_count:]]:
        data += struct.pack('<4I',0xffffcccc,0x33,code,value)
    restored = len(data)
    return data+rest(200-rewind)+rest(210), events, restored


class CounterRestResumeTests(unittest.TestCase):
    def test_short_and_long_handshakes_keep_original_times_and_values(self):
        for count in range(2,8):
            for rewind in (1,7,50):
                blob, _, offset = rest_sample(count,rewind)
                audit={}; result=read_cex(blob,metadata=audit)
                event, = audit['rest_resume_time_adjustments']
                self.assertEqual((event['time_raw'],event['recovered_at_offset']),(200-rewind,offset+16))
                self.assertEqual(result[2][0]['records'],4)
                self.assertEqual(result[2][0]['last']['raw_capacity'],12000)

    def test_corrupt_or_unmarked_rewind_and_active_steps_are_rejected(self):
        blob, events, restored = rest_sample()
        cases=[(events+8,'<I',0),(events+32+12,'<I',0),
               (events+48+8,'<I',0),(events+16+12,'<I',999),
               (restored+8,'<I',11999),(restored+12,'<f',79999),
               (restored+6,'<h',1),(restored,'<I',99),(64+8,'<I',0x76)]
        for offset,fmt,value in cases:
            data=bytearray(blob);struct.pack_into(fmt,data,offset,value)
            with self.subTest(offset=offset),self.assertRaises(ExtractionError):read_cex(bytes(data))
        with self.assertRaises(ExtractionError):read_cex(blob[:events]+blob[restored:])

    def test_recovery_must_catch_up_before_step_ends(self):
        blob, _, restored = rest_sample()
        with self.assertRaisesRegex(ExtractionError,'静置数据不足'):read_cex(blob[:restored+16])
        data=bytearray(blob);struct.pack_into('<I',data,restored+16,199)
        with self.assertRaisesRegex(ExtractionError,'静置数据不足'):read_cex(bytes(data))


if __name__ == '__main__':unittest.main()
