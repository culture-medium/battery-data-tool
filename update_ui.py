"""Small, nonblocking update controls shared by both extraction pages."""
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import ttk
from app_update import check_latest, download_release, prepare_update, launch_helper, UpdateError
from neware_extract import EXTRACTOR_VERSION


class UpdateControls:
    def __init__(self, app, parent):
        self.app=app;self.root=app.root;self.events=queue.Queue()
        self.release=None;self.staged=None;self.working=False
        self.status=tk.StringVar(value=f'版本 {EXTRACTOR_VERSION}')
        self.auto=tk.BooleanVar(value=app.preferences.get_flag('auto_update',True))
        ttk.Label(parent,textvariable=self.status,style='Hint.TLabel',wraplength=178).pack(fill='x',pady=(0,6))
        self.button=ttk.Button(parent,text='检查更新',command=self.action);self.button.pack(fill='x')
        ttk.Checkbutton(parent,text='启动时检查更新',variable=self.auto,command=self.save_auto).pack(anchor='w',pady=(8,0))
        self.root.after(150,self.poll)

    def save_auto(self):
        try:self.app.preferences.remember(auto_update=self.auto.get())
        except OSError:self.status.set('更新设置未保存')

    def start_automatic_check(self):
        if self.auto.get():self.root.after(1500,self.check)

    def check(self):
        if self.working:return
        self.working=True;self.button.configure(state='disabled');self.status.set('正在检查更新…')
        def work():
            try:self.events.put(('checked',check_latest(EXTRACTOR_VERSION)))
            except Exception as exc:self.events.put(('error',exc))
        threading.Thread(target=work,daemon=True).start()

    def action(self):
        if self.working:return
        if self.staged:self.install();return
        if not self.release:self.check();return
        if not getattr(sys,'frozen',False):
            self.status.set('请在独立版 EXE 中更新');return
        self.working=True;self.button.configure(state='disabled');self.status.set('正在下载更新…')
        release=self.release
        def work():
            try:
                directory=Path(tempfile.mkdtemp(prefix='BatteryDataTool_update_'))
                last_percent=-1
                def progress(done,total):
                    nonlocal last_percent
                    percent=int(done/total*100)
                    if percent!=last_percent:self.events.put(('progress',percent));last_percent=percent
                self.events.put(('downloaded',download_release(release,directory,progress)))
            except Exception as exc:self.events.put(('error',exc))
        threading.Thread(target=work,daemon=True).start()

    def install(self):
        feedback=getattr(self.root,'_feedback_dialog',None)
        if feedback and feedback.window.winfo_exists() and feedback.busy:
            self.status.set('等待反馈发送结束后安装');self.button.configure(text='安装更新并重启');return
        if self.app.busy or self.app.text_panel.busy:
            self.status.set('更新已下载，处理结束后点击安装');self.button.configure(text='安装更新并重启');return
        try:
            self.app.remember_paths(battery_output=self.app.output.get())
            self.app.text_panel.remember_paths()
            plan=prepare_update(self.release,self.staged,sys.executable,os.getpid())
            launch_helper(self.staged,plan)
        except Exception as exc:
            self.status.set(str(exc) if isinstance(exc,UpdateError) else '无法安装更新，请检查程序目录权限后重试')
            return
        self.root.destroy()
        return True

    def poll(self):
        try:
            while True:
                kind,value=self.events.get_nowait()
                if kind=='checked':
                    self.working=False;self.release,message=value
                    self.status.set(f'新版本 {self.release.version}' if self.release else message)
                    self.button.configure(state='normal',text='更新并重启' if self.release else '检查更新')
                elif kind=='progress':self.status.set(f'下载更新 {value}%')
                elif kind=='downloaded':
                    self.working=False;self.staged=value;self.button.configure(state='normal')
                    if self.install():return
                elif kind=='error':
                    self.working=False
                    self.status.set(str(value) if isinstance(value,UpdateError) else '无法连接 GitHub，稍后重试')
                    self.button.configure(state='normal',text='重试更新' if self.release else '检查更新')
        except queue.Empty:pass
        self.root.after(150,self.poll)
