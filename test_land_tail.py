"""Tail recovery must preserve verified rows and expose every omission."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
import zipfile

from openpyxl import load_workbook
from land_extract import extract
from neware_extract import ExtractionError
from neware_batch import run_batch
from batch_statistics import summary_text
from feedback_package import create_package, failed_entries
from test_land_energy import header, marker, step, point, CHARGE, DISCHARGE
from test_land_counter_active_resume import sample


def cycles(layout='counter16', first=CHARGE, count=3):
    blob, native, starts, endpoints = header(layout, first), 0, [], []
    for index in range(count*2):
        mode = first if index % 2 == 0 else (DISCHARGE if first == CHARGE else CHARGE)
        if mode == CHARGE: native += 1
        if index % 2 == 0: starts.append(len(blob))
        blob += marker(layout, mode, native)+step(mode, 100+index)
        blob += point(layout, 0, 0, 0, mode)+point(layout, 10, 1000, 2000, mode)
        endpoints.append(len(blob))
        blob += point(layout, 20, 2000, 3000, mode)
    return blob, starts, endpoints


class TailTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.path = self.base/'测试.cex'

    def tearDown(self): self.temp.cleanup()

    def result(self, blob, **kwargs):
        self.path.write_bytes(blob)
        result = extract(self.path, **kwargs)
        self.assertEqual(self.path.read_bytes(), blob)
        self.assertEqual(result['source_sha256'], hashlib.sha256(blob).hexdigest())
        return result

    def test_tail_measurement_error_only_drops_one_whole_cycle(self):
        for layout in ('counter16', 'float16'):
            for first in (CHARGE, DISCHARGE):
                with self.subTest(layout=layout, first=first):
                    good, starts, ends = cycles(layout, first)
                    expected = self.result(good)['cycles'][:2]
                    for offset in ends[-2:]:
                        bad = bytearray(good);struct.pack_into('<f', bad, offset+12, float('nan'))
                        result = self.result(bytes(bad))
                        self.assertEqual(result['cycles'], expected)
                        self.assertTrue(result['audit']['tail_cycle_omitted'])
                        tail = result['audit']['omitted_tail']
                        self.assertEqual((tail['cycle'], tail['start_offset'], tail['error_offset']), (3, starts[2], offset))
                        self.assertIn('部分提取', result['warnings'][-1])
                        with self.assertRaises(ExtractionError): self.result(bytes(bad), allow_tail_skip=False)

    def test_truncated_measurement_and_empty_final_step(self):
        good, starts, _ = cycles()
        expected = self.result(good)['cycles'][:2]
        self.assertEqual(self.result(good[:-8])['cycles'], expected)
        # Last first-direction marker and active header, with no data yet.
        self.assertEqual(self.result(good[:starts[2]+32])['cycles'], expected)
        # A partial control record cannot certify the tail boundary.
        with self.assertRaises(ExtractionError): self.result(good+b'\xcc\xcc\xff\xff\x44')

    def test_middle_error_unknown_format_counter_and_reference_never_salvage(self):
        good, starts, ends = cycles()
        bad = bytearray(good);struct.pack_into('<f', bad, ends[2]+12, float('nan'))
        with self.assertRaises(ExtractionError): self.result(bytes(bad))
        bad = bytearray(good);struct.pack_into('<f', bad, ends[-1]+12, float('nan'))
        cases = []
        unknown = bytearray(bad);unknown[4:8] = bytes(4);cases.append(unknown)
        wrong_counter = bytearray(bad);struct.pack_into('<I', wrong_counter, starts[2]+12, 7<<16);cases.append(wrong_counter)
        wrong_flag = bytearray(bad);wrong_flag[32] = 99;cases.append(wrong_flag)
        reference = bad+struct.pack('<IIfI', 0xffffcccc, 0xb1, 1.0, 0x8200);cases.append(reference)
        unknown_control = bad+struct.pack('<4I', 0xffffcccc, 0x99, 0, 0);cases.append(unknown_control)
        for blob in cases:
            with self.subTest(blob=bytes(blob[:32]).hex()), self.assertRaises(ExtractionError): self.result(bytes(blob))
        # A single bad cycle cannot yield a complete prior cycle.
        with self.assertRaises(ExtractionError): self.result(header('counter16')+bytes(bad[starts[2]:]))

    def test_valid_single_direction_tail_is_retained(self):
        for layout in ('counter16', 'float16'):
            for first in (CHARGE, DISCHARGE):
                good, starts, _ = cycles(layout, first)
                result = self.result(good[:starts[2]+80])
                self.assertEqual(len(result['cycles']), 3)
                self.assertFalse(result['cycles'][-1]['has_both_directions'])
                self.assertFalse(result['audit'].get('tail_cycle_omitted', False))

    def test_initial_rest_marker_does_not_define_an_active_cycle(self):
        good, _, ends = cycles(first=DISCHARGE)
        rest_point = bytearray(point('counter16', 0, 0, 0));struct.pack_into('<h', rest_point, 6, 0)
        startup = marker('counter16', CHARGE)+step(0x70)+bytes(rest_point)
        good = good[:64]+startup+good[64:]
        expected = self.result(good)['cycles'][:2]
        bad = bytearray(good);struct.pack_into('<f', bad, ends[-1]+len(startup)+12, float('nan'))
        self.assertEqual(self.result(bytes(bad))['cycles'], expected)

    def test_unfinished_resume_only_at_tail_is_salvaged(self):
        good, _, _ = cycles(first=DISCHARGE, count=2)
        restored, _, offset = sample()
        restored = bytearray(restored)
        struct.pack_into('<I', restored, 80+12, 200)
        blob = good+bytes(restored[64:offset+16])
        result = self.result(blob)
        self.assertEqual(result['cycles'], self.result(good)['cycles'])
        self.assertEqual(result['audit']['omitted_tail']['error_kind'], 'incomplete_resume')

    def test_batch_workbook_statistics_and_feedback_make_partial_visible(self):
        good, _, ends = cycles()
        bad = bytearray(good);struct.pack_into('<f', bad, ends[-1]+12, float('nan'))
        self.path.write_bytes(bad)
        manifest = run_batch([self.path], self.base/'out')
        self.assertEqual((manifest['success'], manifest['failed']), (1, 0))
        self.assertEqual(manifest['statistics']['partial_success'], 1)
        self.assertIn('其中 1 个跳过尾圈', summary_text(manifest['statistics']))
        entry, = manifest['entries']
        self.assertEqual(len(failed_entries(manifest)), 1)
        book = load_workbook(manifest['workbook'])
        sheet = book.active
        self.assertEqual(sheet.max_row, 3)
        self.assertIn('第 3 圈异常', sheet['A1'].comment.text)
        self.assertEqual(sheet.sheet_properties.tabColor.rgb, '00D99A24')
        book.close()
        package = create_package(manifest, [0])
        with zipfile.ZipFile(package['path']) as archive:
            info = json.loads(archive.read('反馈信息.json'))['files'][0]
            self.assertTrue(info['tail_cycle_omitted'])
            self.assertIn('累计容量/能量无效', info['error'])
            self.assertEqual(archive.read(info['archive_path']), bytes(bad))
        strict = run_batch([self.path], self.base/'strict', allow_tail_skip=False)
        self.assertEqual((strict['success'], strict['failed']), (0, 1))
        self.assertIsNone(strict['workbook'])


if __name__ == '__main__': unittest.main()
