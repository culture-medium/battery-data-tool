"""End-to-end checkbox scope, row identity and cancellation tests."""
from pathlib import Path
from types import SimpleNamespace
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import patch
from openpyxl import load_workbook
from neware_app import ExtractorApp
from neware_batch import run_batch
from text_batch import run_text_batch
from test_app_preferences import cancel_callbacks
from test_land_energy import header, marker, step, point, CHARGE


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.base=Path(self.temp.name)
        self.root=tk.Tk(); self.root.withdraw(); self.errors=[]
        self.root.report_callback_exception=lambda kind,value,tb:self.errors.append(str(value))
        self.app=ExtractorApp(self.root,settings_path=self.base/'settings.json')
        self.app.output.set(str(self.base/'battery_out'))
        self.app.text_panel.output.set(str(self.base/'text_out'))

    def tearDown(self):
        cancel_callbacks(self.root); self.root.destroy(); self.temp.cleanup()
        self.assertEqual(self.errors,[])

    def load(self,text=False):
        files=[]
        for i in range(4):
            path=self.base/(str(i)+('.txt' if text else '.cex'))
            if text:path.write_text(f'x,y\n{i},2\n3,4',encoding='utf-8')
            else:path.write_bytes(header('counter16')+marker('counter16',CHARGE)+step(CHARGE)+
                                  point('counter16',0,0,0)+point('counter16',100,(i+1)*1000,9000))
            files.append(path)
        panel=self.app.text_panel if text else self.app
        panel.add_paths(files)
        self.assertEqual(panel.tree.selection(),('0','1','2','3'))
        return panel,files

    def wait(self,panel):
        deadline=time.monotonic()+15
        while panel.busy and time.monotonic()<deadline:self.root.update();time.sleep(.01)
        self.assertFalse(panel.busy)

    def test_nonadjacent_selection_exports_only_checked_files_on_both_pages(self):
        for text in (False,True):
            panel,files=self.load(text);panel.tree.selection_set('1','3')
            panel.start();self.assertTrue(panel.busy)
            panel.tree._select_all()
            panel.tree._key(SimpleNamespace(keysym='space',state=0))
            self.assertEqual(panel.tree.selection(),('1','3'))
            self.wait(panel)
            manifest=panel.manifest if text else panel.last_manifest
            self.assertEqual([Path(e['source']) for e in manifest['entries']],[files[1],files[3]])
            self.assertEqual(set(panel.entries),{1,3})
            self.assertEqual(panel.tree.selection(),('1','3'))
            self.assertEqual(panel.tree.set('0','status'),'未勾选')
            self.assertEqual(panel.tree.set('2','status'),'未勾选')
            for i in (1,3):self.assertEqual(Path(panel.entries[i]['source']),files[i])
            self.assertEqual(float(panel.progress['maximum']),2)
            paths=manifest['workbooks'] if text else [manifest['workbook']]
            names=[]
            for path in paths:
                book=load_workbook(path,read_only=True);names.extend(book.sheetnames);book.close()
            self.assertEqual(set(names),{'1','3'})
            panel.tree.selection_set('2');panel.start();self.wait(panel)
            manifest=panel.manifest if text else panel.last_manifest
            self.assertEqual([Path(e['source']) for e in manifest['entries']],[files[2]])

    def test_empty_selection_never_starts_or_prompts_for_output(self):
        for text in (False,True):
            panel,_=self.load(text);panel.tree.selection_set(());panel.output.set('')
            with patch('tkinter.messagebox.showinfo') as info,patch('tkinter.messagebox.showerror') as error,patch('tkinter.filedialog.askdirectory') as output:
                panel.start();self.assertFalse(panel.busy)
                self.assertEqual(info.call_count+error.call_count,1);output.assert_not_called()

    def test_tail_fallback_setting_status_and_feedback_are_visible(self):
        import struct
        from test_land_tail import cycles
        from app_preferences import Preferences
        blob, _, endpoints = cycles()
        damaged = bytearray(blob);struct.pack_into('<f', damaged, endpoints[-1]+12, float('nan'))
        path = self.base/'尾圈异常.cex';path.write_bytes(damaged)
        self.app.add_paths([path])
        self.assertTrue(self.app.skip_bad_last_cycle.get())
        self.app.start()
        self.assertEqual(str(self.app.tail_skip_box['state']), 'disabled')
        self.wait(self.app)
        self.assertEqual(self.app.tree.set('0', 'status'), '部分提取 · 跳过尾圈')
        self.assertIn('其中 1 个跳过尾圈', self.app.status.get())
        self.assertIn('第 3 圈异常已跳过', self.app.detail.get())
        self.assertEqual(str(self.app.feedback_button['state']), 'normal')
        self.assertEqual(str(self.app.failed_folder_button['state']), 'disabled')
        self.app.tail_skip_box.invoke()
        self.assertFalse(Preferences(self.base/'settings.json').get_flag('skip_bad_last_cycle', True))
        with patch('failed_files.messagebox.askyesno', return_value=False):
            self.app.start();self.wait(self.app)
        self.assertEqual(self.app.tree.set('0', 'status'), '提取失败')
        self.assertFalse(self.app.last_manifest['allow_tail_skip'])

    def test_add_preserves_unchecked_and_removal_does_not_select_survivors(self):
        for text in (False,True):
            panel,files=self.load(text);panel.tree.selection_set('1','3')
            extra=self.base/('extra.txt' if text else 'extra.cex');extra.write_bytes(files[0].read_bytes())
            panel.add_paths([files[0],extra])
            self.assertEqual({panel.files[int(i)] for i in panel.tree.selection()},{files[1],files[3],extra})
            if text:panel.remove_files()
            else:panel.remove_selected()
            self.assertEqual(panel.files,[files[0],files[2]])
            self.assertEqual(panel.tree.selection(),())

    def test_cancel_marks_only_selected_unprocessed_rows(self):
        for text in (False,True):
            panel,files=self.load(text);panel.tree.selection_set('1','3')
            original=run_text_batch if text else run_batch
            def stop_after_first(*args,**kwargs):
                emit=kwargs['on_event']
                def event(value):
                    emit(value)
                    if value['type']=='file_done':kwargs['cancel'].set()
                kwargs['on_event']=event
                return original(*args,**kwargs)
            with patch('text_panel.run_text_batch' if text else 'neware_app.run_batch',side_effect=stop_after_first):
                panel.start();self.wait(panel)
            self.assertEqual(set(panel.entries),{1})
            self.assertEqual(panel.tree.set('3','status'),'未处理')
            self.assertEqual(panel.tree.set('2','status'),'未勾选')

    def test_deleted_selected_text_file_is_failure_without_shifting_next_row(self):
        panel,files=self.load(True);panel.tree.selection_set('1','3');files[1].unlink()
        with patch('failed_files.messagebox.askyesno',return_value=False):panel.start();self.wait(panel)
        self.assertEqual(panel.entries[1]['status'],'error')
        self.assertEqual(Path(panel.entries[3]['source']),files[3])
        self.assertEqual(panel.entries[3]['status'],'success')
        self.assertEqual(panel.manifest['statistics']['success_rate_percent'],50)

    def test_update_waits_for_both_pages_and_offline_error_keeps_extraction_available(self):
        from app_update import Release
        updater=self.app.updater;updater.release=Release('0.5.5','unused','0'*64,100)
        updater.staged=self.base/'download.exe'
        for panel in (self.app,self.app.text_panel):
            panel.set_busy(True)
            with patch('update_ui.prepare_update') as prepare,patch('update_ui.launch_helper') as launch:
                updater.install();prepare.assert_not_called();launch.assert_not_called()
            panel.set_busy(False)
        updater.working=True;updater.events.put(('error',OSError('offline')));updater.poll()
        self.assertFalse(updater.working);self.assertEqual(str(updater.button['state']),'normal')
        self.assertEqual(str(self.app.start_button['state']),'normal')
        self.assertEqual(str(self.app.text_panel.start_button['state']),'normal')


if __name__ == '__main__':unittest.main()
