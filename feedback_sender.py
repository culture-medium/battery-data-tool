"""FormSubmit transport. No request is made without explicit consent."""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, HTTPSHandler, HTTPRedirectHandler, build_opener
from feedback_package import RECIPIENT, MAX_ATTACHMENT_BYTES, FeedbackError, contact_email

ENDPOINT=f'https://formsubmit.co/{RECIPIENT}'
TRANSPORT='multipart-form-upload'


class SendUnconfirmed(FeedbackError): pass
class ActivationRequired(FeedbackError): pass


class NoUploadRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise SendUnconfirmed('反馈服务要求跳转，未跟随转发。反馈包已保留，请手动发送。')


def multipart(fields,filename,content):
    boundary='BatteryFeedback'+uuid.uuid4().hex
    parts=[]
    for key,value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode('utf-8'))
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="attachment"; filename="{filename}"\r\nContent-Type: application/zip\r\n\r\n'.encode('ascii'))
    parts.extend([content,f'\r\n--{boundary}--\r\n'.encode('ascii')])
    return b''.join(parts),'multipart/form-data; boundary='+boundary


class SubmissionPage(HTMLParser):
    """Read visible headings/paragraphs, never success phrases in scripts."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.section=None;self.hidden=0;self.headings=[];self.paragraphs=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.hidden+=1
        if tag in ('h1','p') and not self.hidden:
            self.section=(tag,[])
    def handle_data(self,data):
        if self.section and not self.hidden:self.section[1].append(data)
    def handle_endtag(self,tag):
        if tag in ('script','style'):self.hidden=max(0,self.hidden-1)
        if self.section and self.section[0]==tag:
            value=' '.join(''.join(self.section[1]).split()).casefold()
            (self.headings if tag=='h1' else self.paragraphs).append(value)
            self.section=None


def confirm_submission(raw):
    """The standard multipart endpoint returns its documented thank-you page."""
    try:result=json.loads(raw)
    except (ValueError,UnicodeError):
        page=SubmissionPage();page.feed(raw.decode('utf-8',errors='replace'))
        message=' '.join(page.headings+page.paragraphs)
        accepted=('thanks!' in page.headings and
                  any(p.startswith('the form was submitted successfully.') for p in page.paragraphs))
    else:
        if not isinstance(result,dict):raise SendUnconfirmed('反馈服务响应异常，无法确认发送结果；反馈包已保留。')
        message=str(result.get('message','')).casefold()
        accepted=result.get('success') in (True,'true')
    if any(word in message for word in ('activat','confirm your email','check your email')):
        raise ActivationRequired('收件邮箱需要先激活反馈服务。请联系作者在 QQ 邮箱点击 FormSubmit 激活链接，再重试。')
    if not accepted:raise SendUnconfirmed('反馈服务未确认此次提交。反馈包已保留；重试可能重复发送。')


def send_feedback(package, *, consent=False):
    if consent is not True:raise FeedbackError('需要用户点击“同意并发送”后才能发送。')
    path=Path(package['path'])
    if path.stat().st_size>MAX_ATTACHMENT_BYTES:raise FeedbackError('反馈包超过自动发送上限，请打开反馈包文件夹，手动发送或提供网盘链接。')
    content=path.read_bytes()
    if hashlib.sha256(content).hexdigest()!=package['sha256']:raise FeedbackError('反馈包已改变，请重新打包。')
    reply=contact_email(package.get('reply_to',''))
    fields={'_subject':f'电池工具提取失败反馈 [{package["id"][:12]}]', '_captcha':'false','_template':'table',
            'feedback_id':package['id'],'version':package['version'],'failed_files':str(package['files']),
            'message':package.get('note','') or '请排查附件中的失败文件，帮助完善提取兼容性。'}
    if reply:fields['email']=reply;fields['_replyto']=reply
    body,content_type=multipart(fields,'feedback_'+package['id']+'.zip',content)
    request=Request(ENDPOINT,data=body,method='POST',headers={'Content-Type':content_type,'Accept':'text/html',
        'User-Agent':'BatteryDataTool-Feedback','Referer':'https://github.com/culture-medium/battery-data-tool'})
    try:
        with build_opener(HTTPSHandler(),NoUploadRedirect()).open(request,timeout=90) as response:
            raw=response.read(65537)
            if len(raw)>65536:raise SendUnconfirmed('反馈服务响应异常，无法确认发送结果；反馈包已保留。')
            confirm_submission(raw)
    except HTTPError as exc:
        if exc.code in (413,429):raise FeedbackError('附件过大或发送过于频繁，请稍后重试或手动发送。') from exc
        raise SendUnconfirmed('服务未返回明确结果，反馈包已保留；重试可能重复发送。') from exc
    except (URLError,TimeoutError,OSError,ValueError) as exc:
        if isinstance(exc,FeedbackError):raise
        raise SendUnconfirmed('网络异常，发送结果未确认；反馈包已保留，重试可能重复发送。') from exc
    return {'status':'accepted','feedback_id':package['id'],'recipient':RECIPIENT,
            'provider':'FormSubmit','transport':TRANSPORT,'version':package['version'],
            'message':'反馈服务已接收，请等待作者处理。'}
