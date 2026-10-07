"""Explicit consent dialog; packaging and sending happen off the UI thread."""
import copy
from pathlib import Path
import os
import queue
import threading
import tkinter as tk
from tkinter import ttk
from feedback_package import RECIPIENT, MAX_ATTACHMENT_BYTES, FeedbackError, create_package, failed_entries
from feedback_sender import send_feedback, TRANSPORT
from neware_batch import json_write
from ui_common import file_table


class FeedbackDialog:
    def __init__(self,parent,manifest):
        self.live_manifest=manifest
        self.manifest=copy.deepcopy(manifest)
        self.events=queue.Queue();self.cancel=threading.Event()
        self.busy=False;self.package=None;self.receipt=None
        self.window=tk.Toplevel(parent);self.window.title('反馈失败文件')
        self.window.transient(parent);self.window.geometry('740x600');self.window.minsize(650,540)
        self.window.protocol('WM_DELETE_WINDOW',self.close)
        body=ttk.Frame(self.window,padding=22);body.pack(fill='both',expand=True)
        ttk.Label(body,text='帮助完善文件兼容',font=('Microsoft YaHei UI',16,'bold')).pack(anchor='w')
        ttk.Label(body,text=f'将勾选的异常原文件（含跳过尾圈）、错误原因和程序版本，经 FormSubmit 转发至\n{RECIPIENT}，用于排查问题。点击“同意并发送”后才会上传。',
                  wraplength=680,justify='left').pack(anchor='w',pady=(10,14))
        area,self.tree=file_table(body,('file','size','status'),('本次发送的异常文件','文件大小','反馈状态'),(350,100,110),multiple=True)
        area.pack(fill='both',expand=True)
        self.entries=failed_entries(self.manifest)
        # The old AJAX endpoint delivered text without ZIP attachments.
        self.sent_indices={i for r in manifest.get('feedback_receipts',[])
                           if r.get('transport')==TRANSPORT for i in r.get('indices',[])}
        for entry in self.entries:
            source=Path(entry['source'])
            try:size=f'{source.stat().st_size/1024/1024:.2f} MB'
            except OSError:size='原文件不在'
            self.tree.insert('','end',iid=str(entry['index']),values=(source.name,size,'已提交' if entry['index'] in self.sent_indices else '未发送'))
        self.tree.selection_set([str(e['index']) for e in self.entries if e['index'] not in self.sent_indices])
        self.reply=tk.StringVar();self.note=tk.StringVar()
        form=ttk.Frame(body);form.pack(fill='x',pady=(12,4));form.columnconfigure(1,weight=1)
        ttk.Label(form,text='联系邮箱（选填）').grid(row=0,column=0,sticky='w',padx=(0,12))
        self.reply_entry=ttk.Entry(form,textvariable=self.reply);self.reply_entry.grid(row=0,column=1,sticky='ew')
        ttk.Label(form,text='问题说明（选填）').grid(row=1,column=0,sticky='w',pady=9)
        self.note_entry=ttk.Entry(form,textvariable=self.note);self.note_entry.grid(row=1,column=1,sticky='ew',pady=9)
        ttk.Label(body,text='留下邮箱可接收修复消息。附件上限 10 MB；超限会保留反馈包供手动发送。',wraplength=680).pack(anchor='w')
        self.status=tk.StringVar(value='已提交过的文件默认不再勾选；如需再次发送，可手动勾选。' if self.sent_indices else '尚未发送')
        ttk.Label(body,textvariable=self.status,wraplength=680,justify='left').pack(fill='x',pady=12)
        actions=ttk.Frame(body);actions.pack(fill='x')
        self.send_button=ttk.Button(actions,text='同意并发送',style='Primary.TButton',command=self.send);self.send_button.pack(side='right')
        self.folder_button=ttk.Button(actions,text='打开反馈包文件夹',state='disabled',command=self.open_folder);self.folder_button.pack(side='left')
        self.copy_button=ttk.Button(actions,text='复制收件邮箱',command=self.copy_recipient);self.copy_button.pack(side='left',padx=8)
        self.poll_id=self.window.after(100,self.poll)

    def send(self):
        if self.busy or self.receipt:return
        indices=tuple(int(i) for i in self.tree.selection())
        if not indices:self.status.set('请勾选需要反馈的失败文件。');return
        self.sending_indices=indices
        self.busy=True;self.cancel.clear();self.tree.selection_locked=True
        self.send_button.configure(state='disabled');self.reply_entry.configure(state='disabled');self.note_entry.configure(state='disabled')
        self.status.set('正在打包…')
        reply,note=self.reply.get(),self.note.get()
        def work():
            try:
                package=create_package(self.manifest,indices,reply_to=reply,note=note,cancel=self.cancel,
                    progress=lambda done,total:self.events.put(('progress',f'正在打包 {done}/{total}…')))
                self.events.put(('packaged',package))
                if self.cancel.is_set():raise FeedbackError('已取消发送，反馈包保留。')
                if package['size']>MAX_ATTACHMENT_BYTES:raise FeedbackError('反馈包超过自动发送上限。请打开反馈包文件夹，手动发送压缩包或网盘链接。')
                self.events.put(('progress','正在发送，请稍候…'))
                receipt=send_feedback(package,consent=True)
                try:json_write(Path(package['path']).with_suffix('.receipt.json'),receipt)
                except OSError:pass # A local write failure must not trigger a duplicate send.
                self.events.put(('sent',receipt))
            except Exception as exc:self.events.put(('error',str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def poll(self):
        self.poll_id=None
        try:
            while True:
                kind,value=self.events.get_nowait()
                if kind=='progress':self.status.set(value)
                elif kind=='packaged':self.package=value;self.folder_button.configure(state='normal')
                elif kind in ('sent','error'):
                    self.busy=False;self.tree.selection_locked=False
                    self.reply_entry.configure(state='normal');self.note_entry.configure(state='normal')
                    if kind=='sent':
                        self.receipt=value;self.send_button.configure(text='已提交',state='disabled')
                        for i in self.sending_indices:self.tree.set(str(i),'status','已提交')
                        receipt={**value,'indices':list(self.sending_indices),'package':self.package['path']}
                        self.live_manifest.setdefault('feedback_receipts',[]).append(receipt)
                        try:json_write(Path(self.live_manifest['run_directory'])/'批次记录.json',self.live_manifest)
                        except OSError:pass
                        self.status.set('反馈服务已接收，等待作者排查。编号：'+value['feedback_id'][:12])
                    else:
                        self.send_button.configure(text='同意并重试',state='normal');self.status.set(value)
        except queue.Empty:pass
        if self.window.winfo_exists():self.poll_id=self.window.after(100,self.poll)

    def open_folder(self):
        if not self.package:return
        try:os.startfile(str(Path(self.package['path']).parent))
        except OSError:self.status.set('反馈包位置：'+self.package['path'])

    def copy_recipient(self):
        self.window.clipboard_clear();self.window.clipboard_append(RECIPIENT)
        self.status.set('收件邮箱已复制：'+RECIPIENT)

    def close(self):
        if self.busy:
            self.status.set('正在处理，请等待发送结果后关闭。');return
        if self.poll_id is not None:
            self.window.after_cancel(self.poll_id);self.poll_id=None
        self.window.destroy()


def show_feedback(parent,manifest):
    if not failed_entries(manifest):return None
    existing=getattr(parent,'_feedback_dialog',None)
    if existing and existing.window.winfo_exists():
        if existing.busy or existing.manifest['run_directory']==manifest['run_directory']:
            existing.window.lift();return existing
        existing.close()
    dialog=FeedbackDialog(parent,manifest);parent._feedback_dialog=dialog
    return dialog
