"""Counter-format active pause/resume must have a valid handshake and catch up."""
from pathlib import Path
import struct
import tempfile
import unittest
from land_extract import extract, read_cex
from neware_extract import ExtractionError
from test_land_energy import header, marker, step, point, CHARGE, DISCHARGE

def sample(mode=DISCHARGE, mask_count=2):
    data=header('counter16',mode)+marker('counter16',mode,0)+step(mode)
    data+=b''.join(point('counter16',t,q,e,mode) for t,q,e in
                  [(1000,0,0),(2000,1000000,2000000),(4000,3000000,6000000)])
    events=len(data)
    masks=[0x03028001,0x07048001,0x0f088001,0x1f108001,0x3f208001,0x7f408001,0xff808001]
    for code,value in [(0x803,10000),(0x203,11000),(0x1008,0x10102)]+[(m,11000) for m in masks[-mask_count:]]:
        data+=struct.pack('<4I',0xffffcccc,0x33,code,value)
    restored=len(data)
    data+=point('counter16',3500,2500000,5000000,mode)
    data+=point('counter16',5000,4000000,7000000,mode)
    return data,events,restored

class CounterActiveResumeTests(unittest.TestCase):
    def test_charge_and_discharge_keep_source_order_and_use_final_capacity(self):
        for mode in (CHARGE,DISCHARGE):
            for count in range(2,8):
                blob,_,restored=sample(mode,count)
                with tempfile.TemporaryDirectory() as folder:
                    path=Path(folder)/'任意名称.cex';path.write_bytes(blob)
                    data=extract(path);event,=data['audit']['resume_checkpoints']
                    self.assertEqual(data['audit']['record_count'],5)
                    self.assertEqual(event['layout'],'counter16')
                    self.assertEqual(event['recovered_at_offset'],restored+16)
                    self.assertTrue(data['audit']['cycle_assignment']['source_order_preserved'])
                    self.assertEqual(data['cycles'][0]['source_step_endpoints'][0]['last']['raw_capacity'],4000000)
                    self.assertEqual(path.read_bytes(),blob)

    def test_incomplete_or_changed_handshake_and_unmarked_rewind_fail(self):
        blob,events,restored=sample()
        cases=[(events+8,'<I',0),(events+16+12,'<I',9999),(events+32+12,'<I',0),
               (events+48+8,'<I',0),(events+64+12,'<I',10999),
               (restored,'<I',999),(restored,'<I',4500),
               (restored+8,'<I',3000000),(restored+6,'<h',100)]
        for offset,fmt,value in cases:
            changed=bytearray(blob);struct.pack_into(fmt,changed,offset,value)
            with self.subTest(offset=offset,value=value),self.assertRaises(ExtractionError):read_cex(bytes(changed))
        with self.assertRaises(ExtractionError):read_cex(blob[:events]+blob[restored:])
        with self.assertRaises(ExtractionError):read_cex(blob[:events]+blob[events+16:])

    def test_both_time_and_capacity_must_recover_before_step_ends(self):
        blob,_,restored=sample()
        with self.assertRaisesRegex(ExtractionError,'续测数据不足'):read_cex(blob[:restored+16])
        for time,capacity in [(3900,4000000),(5000,2700000)]:
            partial=blob[:restored+16]+point('counter16',time,capacity,6000000,DISCHARGE)
            with self.subTest(time=time,capacity=capacity),self.assertRaisesRegex(ExtractionError,'续测数据不足'):
                read_cex(partial)

if __name__=='__main__':unittest.main()
