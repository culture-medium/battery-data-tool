"""GitHub release checks and verified, atomic Windows executable replacement.

Only release metadata and binaries are requested; experimental files are never
read by this module. The vendor reader is not needed by distributed builds.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, HTTPSHandler, HTTPRedirectHandler, build_opener

REPOSITORY = 'culture-medium/battery-data-tool'
RELEASES_URL = f'https://github.com/{REPOSITORY}/releases'
API_URL = f'https://api.github.com/repos/{REPOSITORY}/releases/latest'
MANIFEST_URL = f'https://github.com/{REPOSITORY}/releases/latest/download/update.json'
MAX_DOWNLOAD = 200 * 1024 * 1024


class UpdateError(ValueError): pass


@dataclass(frozen=True)
class Release:
    version: str
    url: str
    sha256: str
    size: int


def version_tuple(value):
    match = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', str(value))
    if not match: raise UpdateError('无法识别更新版本。')
    return tuple(map(int, match.groups()))


def allowed_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port not in (None,443): return False
    if parsed.hostname == 'api.github.com': return parsed.path.startswith(f'/repos/{REPOSITORY}/releases/')
    if parsed.hostname == 'github.com': return parsed.path.startswith(f'/{REPOSITORY}/releases/download/') or url==MANIFEST_URL
    return parsed.hostname in ('release-assets.githubusercontent.com','objects.githubusercontent.com')


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_url(newurl): raise UpdateError('更新下载地址不受信任。')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def open_url(url):
    if not allowed_url(url): raise UpdateError('更新地址不受信任。')
    request = Request(url, headers={'User-Agent':'BatteryDataTool-Updater', 'Accept':'application/vnd.github+json' if url==API_URL else 'application/octet-stream'})
    return build_opener(HTTPSHandler(), SafeRedirect()).open(request,timeout=15)


def parse_release(data, current):
    if data.get('draft') or data.get('prerelease'): return None
    version = data.get('tag_name','').removeprefix('v')
    if version_tuple(version) <= version_tuple(current): return None
    name = f'BatteryDataTool-{version}-Windows-x64.exe'
    assets = [a for a in data.get('assets',[]) if a.get('name')==name and a.get('state')=='uploaded']
    if len(assets)!=1: raise UpdateError('新版尚未提供在线更新文件。')
    asset=assets[0]; digest=asset.get('digest','') or ''
    if not re.fullmatch(r'sha256:[0-9a-fA-F]{64}',digest): raise UpdateError('新版缺少校验信息，请等待发布完成。')
    expected=f'https://github.com/{REPOSITORY}/releases/download/v{version}/{name}'
    if asset.get('browser_download_url')!=expected: raise UpdateError('新版下载地址与版本不匹配。')
    size=asset.get('size')
    if type(size) is not int or not 64 <= size <= MAX_DOWNLOAD: raise UpdateError('更新文件大小无效。')
    return Release(version,expected,digest[7:].lower(),size)


def check_latest(current):
    # A tiny release attachment avoids the unauthenticated API's shared-IP
    # quota. Older releases without it can still use GitHub's asset metadata.
    for url in (MANIFEST_URL,API_URL):
        try:
            with open_url(url) as response:data=response.read(1024*1024+1)
            break
        except HTTPError as exc:
            if exc.code==404:
                if url==MANIFEST_URL:continue
                return None, '暂无已发布更新'
            raise UpdateError('暂时无法检查更新，请稍后重试。') from exc
    if len(data)>1024*1024:raise UpdateError('更新信息过大。')
    release=parse_release(json.loads(data),current)
    return release, '有新版本' if release else '当前已是最新发布版'


def sha256(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as source:
        for block in iter(lambda:source.read(1024*1024),b''):digest.update(block)
    return digest.hexdigest()


def is_windows_x64(path):
    with Path(path).open('rb') as source:
        head=source.read(64)
        if len(head)!=64 or head[:2]!=b'MZ':return False
        offset=struct.unpack_from('<I',head,60)[0]
        if not 64 <= offset <= 1024*1024:return False
        source.seek(offset)
        return source.read(6)==b'PE\x00\x00\x64\x86'


def download_release(release, directory, progress=None):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    target=directory/'update.exe';partial=directory/'update.part'
    received=0;digest=hashlib.sha256();deadline=time.monotonic()+900
    try:
        with open_url(release.url) as response, partial.open('xb') as output:
            while True:
                block=response.read(256*1024)
                if not block:break
                received+=len(block)
                if received>release.size or time.monotonic()>deadline:raise UpdateError('下载超时或文件大小异常，请重试。')
                output.write(block);digest.update(block)
                if progress:progress(received,release.size)
        if received!=release.size or digest.hexdigest()!=release.sha256:raise UpdateError('更新文件校验失败，原程序保持不变。')
        if not is_windows_x64(partial):raise UpdateError('更新文件不是有效的 Windows 64 位程序。')
        os.replace(partial,target)
        return target
    finally:partial.unlink(missing_ok=True)


def prepare_update(release, staged, target, parent_pid):
    staged,target=Path(staged).resolve(),Path(target).resolve()
    if staged==target or target.suffix.lower()!='.exe' or not target.is_file():raise UpdateError('请从独立版程序中更新。')
    if sha256(staged)!=release.sha256:raise UpdateError('下载文件已改变，请重新下载。')
    # Check write permission before asking the running program to exit.
    with tempfile.TemporaryFile(dir=target.parent):pass
    plan={'target':str(target),'original_sha256':sha256(target),'sha256':release.sha256,
          'version':release.version,'parent_pid':parent_pid}
    path=staged.parent/'install.json'
    path.write_text(json.dumps(plan,ensure_ascii=False),encoding='utf-8')
    return path


def launch_helper(staged, plan):
    return subprocess.Popen([str(staged),'--apply-update',str(plan)],
        cwd=str(Path(plan).parent),creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)


def wait_for_parent(pid):
    import ctypes
    from ctypes import wintypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD];kernel.WaitForSingleObject.restype=wintypes.DWORD
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=kernel.OpenProcess(0x100000,False,pid)
    if not handle:
        if ctypes.get_last_error()==87:return
        raise UpdateError('无法等待旧程序退出，请关闭后重新更新。')
    try:
        if kernel.WaitForSingleObject(handle,120000)!=0:raise UpdateError('旧程序尚未退出，未替换程序文件。')
    finally:kernel.CloseHandle(handle)


def install_update(plan_path, staged, current_version, *, wait=wait_for_parent, launch=None):
    """Runs in the downloaded executable after the original application exits."""
    staged=Path(staged).resolve();plan_path=Path(plan_path).resolve()
    if plan_path.parent!=staged.parent:raise UpdateError('更新计划路径无效。')
    plan=json.loads(plan_path.read_text(encoding='utf-8'));target=Path(plan['target'])
    if not target.is_absolute() or target.suffix.lower()!='.exe' or target.resolve()==staged:raise UpdateError('更新目标无效。')
    if version_tuple(plan['version'])!=version_tuple(current_version) or sha256(staged)!=plan['sha256'] or not is_windows_x64(staged):
        raise UpdateError('安装前校验失败。')
    pid=plan['parent_pid']
    if type(pid) is not int or pid<=0 or pid==os.getpid():raise UpdateError('旧程序标识无效。')
    wait(pid)
    if sha256(target)!=plan['original_sha256']:raise UpdateError('原程序已发生变化，未覆盖。')
    backup_dir=target.parent/'历史版本'/('自动更新_'+time.strftime('%Y%m%d_%H%M%S')+'_'+os.urandom(3).hex())
    backup_dir.mkdir(parents=True);backup=backup_dir/target.name
    shutil.copy2(target,backup)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent,prefix='.update_',suffix='.exe',delete=False) as handle:
            temporary=Path(handle.name)
        shutil.copyfile(staged,temporary)
        if sha256(temporary)!=plan['sha256']:raise UpdateError('写入后校验失败。')
        for attempt in range(30):
            try:os.replace(temporary,target);break
            except PermissionError:
                if attempt==29:raise
                time.sleep(1)
        try:
            (launch or (lambda path:subprocess.Popen([str(path)],cwd=str(path.parent))))(target)
        except OSError:
            shutil.copyfile(backup,temporary);os.replace(temporary,target)
            raise UpdateError('新版无法启动，已恢复旧版程序。')
        return backup
    finally:
        if temporary:temporary.unlink(missing_ok=True)


def helper_main(plan_path, version):
    try:
        backup=install_update(plan_path,sys.executable,version)
        Path(plan_path).with_suffix('.result.json').write_text(json.dumps({'ok':True,'backup':str(backup)},ensure_ascii=False),encoding='utf-8')
        return 0
    except Exception as exc:
        import ctypes
        message=f'自动更新未完成：{exc}\n可从 GitHub Releases 下载最新版。\n{RELEASES_URL}'
        ctypes.windll.user32.MessageBoxW(None,message,'电池数据处理工具',0x10)
        return 1
