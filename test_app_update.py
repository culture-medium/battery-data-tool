import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from app_update import (API_URL, MANIFEST_URL, REPOSITORY, Release, UpdateError, parse_release,
    check_latest, download_release, prepare_update, install_update, sha256, allowed_url)
from app_preferences import Preferences


def fake_exe(payload=b'new'):
    header=bytearray(64);header[:2]=b'MZ';struct.pack_into('<I',header,60,64)
    return bytes(header)+b'PE\x00\x00\x64\x86'+payload


def release_metadata(content=fake_exe(),version='0.5.5'):
    name=f'BatteryDataTool-{version}-Windows-x64.exe'
    return {'tag_name':'v'+version,'draft':False,'prerelease':False,'assets':[{
        'name':name,'state':'uploaded','size':len(content),'digest':'sha256:'+hashlib.sha256(content).hexdigest(),
        'browser_download_url':f'https://github.com/{REPOSITORY}/releases/download/v{version}/{name}'}]}


class UpdateTests(unittest.TestCase):
    def test_release_version_checks_and_asset_identity(self):
        data=release_metadata();self.assertEqual(parse_release(data,'0.5.4').version,'0.5.5')
        self.assertIsNone(parse_release(data,'0.5.5'));self.assertIsNone(parse_release(data,'0.6.0'))
        for key,value in [('draft',True),('prerelease',True)]:
            changed=release_metadata();changed[key]=value;self.assertIsNone(parse_release(changed,'0.5.4'))
        for key,value in [('digest',''),('size',-1),('browser_download_url','https://evil.example/update.exe'),('name','source.zip')]:
            changed=release_metadata();changed['assets'][0][key]=value
            with self.subTest(key=key),self.assertRaises(UpdateError):parse_release(changed,'0.5.4')
        self.assertFalse(allowed_url('http://github.com/'+REPOSITORY+'/releases/download/v1/a.exe'))
        self.assertFalse(allowed_url('https://github.com/attacker/repo/releases/download/a.exe'))
        self.assertFalse(allowed_url('https://user:secret@api.github.com/repos/'+REPOSITORY+'/releases/latest'))

    def test_no_release_and_network_failure_do_not_write_files(self):
        with patch('app_update.open_url',side_effect=HTTPError(API_URL,404,'none',{},None)):
            self.assertEqual(check_latest('0.5.4'),(None,'暂无已发布更新'))
        with patch('app_update.open_url',side_effect=HTTPError(API_URL,403,'rate limited',{},None)):
            with self.assertRaises(UpdateError):check_latest('0.5.4')
        with patch('app_update.open_url',return_value=io.BytesIO(json.dumps(release_metadata()).encode())):
            self.assertEqual(check_latest('0.5.4')[0].version,'0.5.5')
        with patch('app_update.open_url',side_effect=[HTTPError(MANIFEST_URL,404,'old release',{},None),io.BytesIO(json.dumps(release_metadata()).encode())]) as opened:
            self.assertEqual(check_latest('0.5.4')[0].version,'0.5.5')
            self.assertEqual([c.args[0] for c in opened.call_args_list],[MANIFEST_URL,API_URL])

    def test_verified_download_and_corrupt_download_are_not_interchangeable(self):
        content=fake_exe();release=parse_release(release_metadata(content),'0.5.4')
        with tempfile.TemporaryDirectory() as folder:
            with patch('app_update.open_url',return_value=io.BytesIO(content)):
                path=download_release(release,folder);self.assertEqual(path.read_bytes(),content)
            for broken in (content[:-1],content+b'x',content[:-1]+b'x'):
                with patch('app_update.open_url',return_value=io.BytesIO(broken)),self.assertRaises(UpdateError):download_release(release,folder)
                self.assertEqual(path.read_bytes(),content)
                self.assertFalse((Path(folder)/'update.part').exists())
            not_exe=b'x'*100;invalid=parse_release(release_metadata(not_exe),'0.5.4')
            with patch('app_update.open_url',return_value=io.BytesIO(not_exe)),self.assertRaises(UpdateError):download_release(invalid,folder)

    def test_install_changes_only_exe_keeps_backup_and_rolls_back_launch_failure(self):
        for fail in (False,True):
            with tempfile.TemporaryDirectory(prefix="更新 中文 ' & ") as folder:
                base=Path(folder);staged=base/'download'/'update.exe';staged.parent.mkdir()
                content=fake_exe();staged.write_bytes(content);target=base/'tool.exe';target.write_bytes(b'old')
                settings=base/'设置.json';settings.write_text('keep',encoding='utf-8')
                sample=base/'实验.cex';sample.write_bytes(b'original data')
                release=parse_release(release_metadata(content),'0.5.4')
                plan=prepare_update(release,staged,target,123)
                launched=[]
                def launch(path):
                    launched.append(path)
                    if fail:raise OSError('simulate failure')
                if fail:
                    with self.assertRaisesRegex(UpdateError,'恢复旧版'):install_update(plan,staged,'0.5.5',wait=lambda pid:None,launch=launch)
                    self.assertEqual(target.read_bytes(),b'old')
                else:
                    backup=install_update(plan,staged,'0.5.5',wait=lambda pid:None,launch=launch)
                    self.assertEqual(target.read_bytes(),content);self.assertEqual(backup.read_bytes(),b'old')
                self.assertEqual(launched,[target]);self.assertEqual(settings.read_text(encoding='utf-8'),'keep')
                self.assertEqual(sample.read_bytes(),b'original data')

    def test_stale_target_or_changed_staged_file_is_never_installed(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);staged=base/'update.exe';staged.write_bytes(fake_exe());target=base/'tool.exe';target.write_bytes(b'old')
            release=parse_release(release_metadata(),'0.5.4');plan=prepare_update(release,staged,target,123)
            target.write_bytes(b'user replacement')
            with self.assertRaises(UpdateError):install_update(plan,staged,'0.5.5',wait=lambda pid:None)
            self.assertEqual(target.read_bytes(),b'user replacement')
            staged.write_bytes(b'bad')
            with self.assertRaises(UpdateError):prepare_update(release,staged,target,123)

    def test_auto_check_setting_survives_folder_updates(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'settings.json';prefs=Preferences(path)
            self.assertTrue(prefs.get_flag('auto_update',True))
            prefs.remember(auto_update=False);prefs.remember(battery_output=folder)
            restored=Preferences(path);self.assertFalse(restored.get_flag('auto_update',True))
            self.assertEqual(restored.get('battery_output'),str(Path(folder).resolve()))


if __name__=='__main__':unittest.main()
