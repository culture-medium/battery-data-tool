"""Opt-in feedback packages containing only explicitly selected failed inputs."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import uuid
import zipfile
from neware_extract import EXTRACTOR_VERSION

RECIPIENT = '2315379890@qq.com'
MAX_ATTACHMENT_BYTES = 9_500_000  # Below the provider's documented 10 MB limit.
SUPPORTED = {'.cex','.ndax','.txt','.csv','.tsv'}


class FeedbackError(ValueError): pass


def failed_entries(manifest):
    return [e for e in (manifest or {}).get('entries',[]) if e.get('status')=='error'
            or (e.get('status')=='success' and e.get('tail_cycle_omitted'))]


def clean_error(message, manifest):
    message=str(message)
    # Do not include machine-specific paths in the diagnostic report.
    for entry in manifest.get('entries',[]):
        value=entry.get('source','')
        if value:
            message=message.replace(value,Path(value).name).replace(value.replace('\\','/'),Path(value).name)
    message=re.sub(r"[A-Za-z]:[\\/][^\r\n\"']+",'[本地路径]',message)
    return message[:4000]


def contact_email(value):
    value=value.strip()
    if value and (len(value)>254 or not re.fullmatch(r'[^\s<>@\r\n]+@[^\s<>@\r\n]+\.[^\s<>@\r\n]+',value)):
        raise FeedbackError('请填写有效的联系邮箱，或留空。')
    return value


def create_package(manifest, selected_indices, *, reply_to='', note='', cancel=None, progress=None):
    reply_to=contact_email(reply_to)
    if len(note)>2000:raise FeedbackError('问题说明请控制在 2000 字以内。')
    selected=set(selected_indices)
    entries=[e for e in failed_entries(manifest) if e['index'] in selected]
    if not entries or len(entries)!=len(selected):raise FeedbackError('请勾选本批需要反馈的失败文件。')
    run=Path(manifest['run_directory']).resolve()
    directory=run/'失败反馈';directory.mkdir(parents=True,exist_ok=True)
    identifier=uuid.uuid4().hex
    target=directory/f'feedback_{identifier}.zip'
    report={'feedback_id':identifier,'recipient':RECIPIENT,'version':EXTRACTOR_VERSION,
            'created_at':datetime.now(timezone.utc).isoformat(),'reply_to':reply_to,'note':note,
            'cycle_mode':manifest.get('cycle_mode'), 'files':[]}
    options=manifest.get('options',{})
    report['text_options']={k:options[k] for k in ('kinds','merge','eis_simple','cv_split','delimiter','header','peak_ranges') if k in options}
    copies={e['source']:Path(e['copy']) for e in manifest.get('failed_file_copies',{}).get('copied',[])}
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=directory,prefix='.feedback_',suffix='.zip',delete=False) as stream:temporary=Path(stream.name)
        with zipfile.ZipFile(temporary,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
            for number,entry in enumerate(entries,1):
                if cancel and cancel.is_set():raise FeedbackError('已取消打包。')
                source=Path(entry['source'])
                if source.suffix.lower() not in SUPPORTED:raise FeedbackError('只支持反馈电池测试文件和文本数据。')
                actual=source if source.is_file() else copies.get(str(source),source)
                if not actual.is_file():raise FeedbackError(f'找不到 {source.name}，请取消勾选该文件后重试。')
                name=f'files/{number:04d}_{source.name}'
                digest=hashlib.sha256();size=0
                with actual.open('rb') as input_file, archive.open(name,'w',force_zip64=True) as output:
                    before=os.fstat(input_file.fileno())
                    for chunk in iter(lambda:input_file.read(1024*1024),b''):
                        if cancel and cancel.is_set():raise FeedbackError('已取消打包。')
                        output.write(chunk);digest.update(chunk);size+=len(chunk)
                    after=os.fstat(input_file.fileno())
                if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns) or size!=before.st_size:
                    raise FeedbackError(f'{source.name} 仍在写入，请停止测试或使用稳定副本后反馈。')
                report['files'].append({'name':source.name,'archive_path':name,'size':size,'sha256':digest.hexdigest(),
                    'error':clean_error(entry.get('error') or (entry.get('omitted_tail') or {}).get('error',''),manifest),
                    'tail_cycle_omitted':bool(entry.get('tail_cycle_omitted')), 'omitted_tail':entry.get('omitted_tail'),
                    'error_code':entry.get('error_code'),
                    'statistics_mode':manifest.get('land_modes',{}).get(str(source).casefold(),'auto')})
                if progress:progress(number,len(entries))
            archive.writestr('反馈信息.json',json.dumps(report,ensure_ascii=False,indent=2))
            archive.writestr('说明.txt','这些文件由用户主动选择反馈，用于排查提取失败及改进兼容性。\n文件名、错误、版本、参数和 SHA-256 见「反馈信息.json」。\n')
        os.replace(temporary,target)
        digest=hashlib.sha256()
        with target.open('rb') as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
        return {'path':str(target),'id':identifier,'files':len(entries),'size':target.stat().st_size,
                'sha256':digest.hexdigest(),'reply_to':reply_to,'note':note,
                'version':EXTRACTOR_VERSION}
    finally:
        if temporary:temporary.unlink(missing_ok=True)
