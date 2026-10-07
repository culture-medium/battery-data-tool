"""Built-in illustrated walkthroughs; vector pictures stay sharp without assets."""
import tkinter as tk
from tkinter import ttk
from ui_common import card, inner, BLUE

BATTERY = (
 ('添加并勾选电池文件','选择文件夹或拖入 NDAX、CEX。新文件默认勾选；取消不需要的文件，只提取勾选项。表头可全选或取消全选。'),
 ('勾选导出字段','默认勾选四项。需要能量、保持率时，展开右侧「更多指标」。'),
 ('选择保存位置','点击右侧「选择位置」。选好后，开始提取时不会再次询问保存位置。'),
 ('开始提取','只处理勾选的文件，每个文件一个工作表。若显示「部分提取」，代表异常尾圈已跳过；Excel 橙色标签及首列表头附说明。'),
 ('找到 Excel，交给 AI 画图','点击「打开结果文件夹」，找到「循环数据.xlsx」，拖入支持 Excel 上传的 AI 对话，并说明横轴、纵轴和绘图要求。'),
 ('如果失败：手动处理或反馈','可集中复制，方便统一手动处理；也可点「反馈失败文件」，勾选后同意发送，经 FormSubmit 转发给作者完善兼容。'),
)
TEXT = (
 ('添加并勾选文本文件','选择文件夹或拖入 TXT、CSV、TSV。新文件默认勾选；取消不需要的文件，只转换勾选项。'),
 ('三个勾选项是什么意思','程序先识别每个文件的类型，再按对应规则转换。全选表示三种类型都处理，每个文件只转换一次；取消某项会跳过该类型。'),
 ('EIS：阻抗文本变成绘图数据','适用于 CHI 的 A.C. Impedance 文本。默认保留原始数据列，并增加 −Z″；在「更多设置」勾选「仅导出 Z′、−Z″」后，只保留绘图需要的两列。'),
 ('CV：连续记录按圈并排','适用于 CHI 的 Cyclic Voltammetry 文本。默认按电压边界识别各圈，每圈一组电压、电流列，中间空一列。取消「按圈并排」则按原始顺序连续输出。'),
 ('普通表格：分隔文本变成单元格','以逗号、制表符、分号或空格分列，保留原始行顺序。自动识别不合适时，在「更多设置 → 普通表格」指定分隔符和表头。'),
 ('可选：CV 找峰会多输出什么','在「更多设置 → CV 分圈与找峰」添加电压区间，选择最大或最小电流。程序按每圈的实际记录取极值，额外生成「峰分析.xlsx」。不添加区间就不会生成。'),
 ('合并方式决定生成几个 Excel','合并只决定文件如何放进工作簿，数据仍按源文件分工作表，不会把不同文件的行混在一起。下面以两个 EIS 文件和一个 CV 文件为例。'),
 ('选择位置，开始转换','点击右侧「选择位置」，再点「开始转换」。程序在所选位置建立本批结果文件夹，保存设置好的 Excel；文件列表显示状态和数据行数。'),
 ('找到 Excel，交给 AI 画图','点击「打开结果文件夹」，选择需要的 Excel 文件，拖入支持文件上传的 AI 对话，并说明要画什么图。'),
 ('如果失败：手动处理或反馈','可集中复制，方便统一手动处理；也可点「反馈失败文件」，勾选后同意发送，经 FormSubmit 转发给作者完善兼容。'),
)


class HelpGuide(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent,style='Card.TFrame',padding=24)
        self.mode='battery'; self.index=0
        self.columnconfigure(0,weight=1); self.rowconfigure(3,weight=1)
        header=inner(self); header.grid(row=0,column=0,sticky='ew')
        ttk.Label(header,text='使用图解',style='Title.TLabel').pack(side='left')
        self.tabs=[]
        for mode,label in [('battery','电池文件提取'),('text','TXT 转 Excel')]:
            b=ttk.Button(header,text=label,command=lambda m=mode:self.choose(m)); b.pack(side='right',padx=6); self.tabs.append((mode,b))
        self.heading=ttk.Label(self,style='Section.TLabel'); self.heading.grid(row=1,column=0,sticky='w',pady=(22,10))
        self.caption=ttk.Label(self,style='Card.TLabel',wraplength=900,justify='left'); self.caption.grid(row=2,column=0,sticky='ew',pady=(0,14))
        self.picture=tk.Canvas(self,background='#F4F8FE',highlightthickness=0,borderwidth=0,width=900,height=440)
        self.picture.grid(row=3,column=0,sticky='nsew')
        self.picture.bind('<Configure>',lambda _:self.draw())
        self.bind('<Configure>',lambda e:self.caption.configure(wraplength=max(250,e.width-48)),add='+')
        bottom=inner(self); bottom.grid(row=4,column=0,sticky='ew',pady=(18,0))
        self.topic=ttk.Combobox(bottom,state='readonly',width=27)
        self.topic.pack(side='left')
        self.topic.bind('<<ComboboxSelected>>',self.select_topic)
        self.next_button=ttk.Button(bottom,text='下一步 →',style='Primary.TButton',command=lambda:self.move(1)); self.next_button.pack(side='right')
        self.previous_button=ttk.Button(bottom,text='← 上一步',command=lambda:self.move(-1)); self.previous_button.pack(side='right',padx=10)
        self.position=ttk.Label(bottom,style='CardHint.TLabel'); self.position.pack(side='right',padx=10)
        self.show()

    @property
    def steps(self): return BATTERY if self.mode=='battery' else TEXT

    def choose(self,mode):
        self.mode=mode; self.index=0; self.show()

    def move(self,amount):
        self.index=max(0,min(len(self.steps)-1,self.index+amount)); self.show()

    def select_topic(self,_=None):
        self.index=self.topic.current(); self.show()

    def show(self):
        title,caption=self.steps[self.index]
        self.heading.configure(text=f'{self.index+1:02d}  {title}'); self.caption.configure(text=caption)
        self.position.configure(text=f'{self.index+1} / {len(self.steps)}')
        self.topic.configure(values=[f'{i+1:02d}  {s[0]}' for i,s in enumerate(self.steps)])
        self.topic.current(self.index)
        self.previous_button.configure(state='normal' if self.index else 'disabled')
        self.next_button.configure(state='normal' if self.index<len(self.steps)-1 else 'disabled')
        for mode,button in self.tabs: button.configure(style='Primary.TButton' if mode==self.mode else 'TButton')
        self.draw()

    def rect(self,x,y,w,h,fill='#FFFFFF',outline='',line=1):
        self.picture.create_rectangle(self.ox+x*self.scale,self.oy+y*self.scale,self.ox+(x+w)*self.scale,self.oy+(y+h)*self.scale,fill=fill,outline=outline,width=line)

    def text(self,x,y,value,size=18,color='#243654',anchor='w',bold=False):
        self.picture.create_text(self.ox+x*self.scale,self.oy+y*self.scale,text=value,anchor=anchor,fill=color,
            font=('Microsoft YaHei UI',-max(11,round(size*self.scale)),'bold' if bold else 'normal'))

    def arrow(self,x1,y1,x2,y2):
        self.picture.create_line(self.ox+x1*self.scale,self.oy+y1*self.scale,self.ox+x2*self.scale,self.oy+y2*self.scale,
            fill=BLUE,width=3,arrow='last',arrowshape=(12,14,6))

    def highlight(self,box):
        x,y,w,h=box; self.rect(x-5,y-5,w+10,h+10,fill='',outline=BLUE,line=3)
        self.arrow(x+w+38,y+h/2,x+w+8,y+h/2)

    def tick(self,x,y):
        self.picture.create_line(self.ox+x*self.scale,self.oy+(y+6)*self.scale,
            self.ox+(x+5)*self.scale,self.oy+(y+11)*self.scale,
            self.ox+(x+15)*self.scale,self.oy+y*self.scale,fill=BLUE,width=3)

    def table(self,x,y,width,headers,rows):
        cell=width/len(headers)
        for r,values in enumerate([headers]+rows):
            self.rect(x,y+r*40,width,40,'#E2EEFF' if r==0 else '#FFFFFF' if r%2 else '#F2F7FD')
            for c,value in enumerate(values):
                self.text(x+(c+.5)*cell,y+r*40+20,str(value),18,anchor='center',bold=r==0)

    def draw_failed(self):
        self.text(35,40,'如果有失败文件：手动处理或反馈给作者',26,bold=True)
        self.rect(35,80,350,285)
        self.text(55,110,'分散在不同位置的失败文件',21,bold=True)
        for n,(folder,name) in enumerate((('实验 A 文件夹','样品_A'),('实验 B 文件夹','样品_B'),('实验 C 文件夹','样品_C'))):
            y=153+n*67
            self.text(55,y,folder,18,color='#637A9D')
            self.text(75,y+28,name+('.cex' if self.mode=='battery' else '.txt'),20)
        self.arrow(398,215,567,215)
        self.text(483,170,'弹窗选择「是」',19,BLUE,'center',True)
        self.text(483,249,'复制副本',19,BLUE,'center')
        self.rect(580,80,385,285,'#E8F4EF')
        self.text(604,112,'本批结果 / 提取失败文件',22,bold=True)
        for n,name in enumerate(('样品_A','样品_B','样品_C')):
            self.text(617,167+n*49,name+('.cex' if self.mode=='battery' else '.txt'),21)
        self.rect(607,312,323,36,'#FFFFFF')
        self.text(768,331,'打开失败文件夹',20,BLUE,'center',True)
        self.text(35,400,'反馈失败文件 → 查看清单 → 同意并发送 → 作者排查',22,BLUE,bold=True)
        self.text(35,434,'经 FormSubmit 转发至 2315379890@qq.com；可留邮箱接收修复消息。',18)
        self.text(35,462,'原文件保留。超过附件上限时，可打开反馈包文件夹手动发送。',17,color='#637A9D')

    def draw_text_example(self):
        self.text(35,30,'转换示意 · 示例数值仅用于说明',17,color='#637A9D')
        if self.index==1:
            self.text(35,76,'全选：自动识别后，各按各的规则转换',25,bold=True)
            for n,(name,mark,kind,out) in enumerate((
                ('阻抗.txt','A.C. Impedance','EIS 阻抗','阻抗数据 + −Z″'),
                ('伏安.txt','Cyclic Voltammetry','CV 循环伏安','电压、电流，按圈并排'),
                ('测量.csv','逗号 / 制表符等分列','普通表格','每个字段占一个单元格'))):
                y=129+n*92
                self.rect(35,y,345,75); self.text(53,y+23,name,22,bold=True); self.text(53,y+54,mark,18,color='#637A9D')
                self.arrow(389,y+37,459,y+37)
                self.rect(473,y,492,75,'#EAF3FF'); self.tick(490,y+16); self.text(517,y+23,kind,22,BLUE,bold=True); self.text(490,y+54,out,19)
            self.text(35,435,'每个源文件只转换一次。只想处理 CV 时，保留 CV，取消另外两项。',21,bold=True)
        elif self.index==2:
            self.text(35,74,'源文件：CHI 阻抗文本',23,bold=True)
            self.text(35,110,'A.C. Impedance',19,color='#637A9D')
            self.table(35,140,420,['f','Z′','Z″','|Z|','相位'],[['1000','10','−5','11.18','−26.57'],['100','12','−8','14.42','−33.69']])
            self.text(35,298,'频率：Hz；阻抗：Ω；相位：°',18)
            self.text(35,337,'例如 Z″ = −5，则 −Z″ = 5',20,BLUE,bold=True)
            self.arrow(463,195,529,195)
            self.text(545,74,'默认输出：原始列 + 新增 −Z″',22,bold=True)
            self.table(545,100,420,['f','Z′','Z″','|Z|','相位','−Z″'],[['1000','10','−5','11.18','−26.57','5'],['100','12','−8','14.42','−33.69','8']])
            self.text(545,263,'勾选「仅导出 Z′、−Z″」',22,bold=True)
            self.table(545,285,420,['Z′ / Ω','−Z″ / Ω'],[['10','5'],['12','8']])
            self.text(35,449,'想保留全部数据用默认；只需要阻抗图的两列时，再勾选此项。',20)
        elif self.index==3:
            self.text(35,74,'源文件：CHI 循环伏安文本',23,bold=True)
            self.text(35,109,'Cyclic Voltammetry',19,color='#637A9D')
            self.table(35,135,420,['Potential/V','Current/A'],[['0.10','0.001'],['0.20','0.002'],['…','…'],['0.10','0.003'],['0.20','0.004']])
            self.arrow(463,230,529,230)
            self.text(545,74,'默认输出：每圈一组列',23,bold=True)
            self.text(548,113,'第 1 圈',20,BLUE,bold=True)
            self.text(778,113,'第 2 圈',20,BLUE,bold=True)
            self.table(545,135,190,['电压 / V','电流 / A'],[['0.10','0.001'],['0.20','0.002'],['…','…']])
            self.table(775,135,190,['电压 / V','电流 / A'],[['0.10','0.003'],['0.20','0.004'],['…','…']])
            self.text(545,332,'中间空一列，方便逐圈复制画图。',20)
            self.text(545,370,'取消「按圈并排」→ 保留左侧连续排列。',19)
            self.text(35,421,'以上为排版示意，省略了中间记录。末尾不足一圈的数据也保留。',19)
            self.text(35,453,'识别需要 High E / Low E 等电压边界参数；缺失时保留整段，不猜测圈数。',18,color='#637A9D')
        elif self.index==4:
            self.text(35,76,'源文件：逗号分隔文本',24,bold=True)
            self.rect(35,109,420,232)
            for n,line in enumerate(('编号,电压,电流','001,0.10,0.001','002,0.20,0.002')):
                self.text(55,151+n*58,line,24)
            self.arrow(463,210,529,210)
            self.text(545,76,'Excel：每项一格，每列可复制',23,bold=True)
            self.table(545,109,420,['编号','电压','电流'],[['001','0.10','0.001'],['002','0.20','0.002']])
            self.text(35,386,'分隔符：示例选「逗号」；TAB 分隔选「制表符」。',21)
            self.text(35,422,'表头：示例第一行为标题；首行就是数据时选「无表头」。',21)
            self.text(545,304,'编号 001 保留前导零。',20,BLUE,bold=True)
            self.text(545,341,'程序按原始行顺序输出。',20)
        elif self.index==5:
            self.text(35,75,'设置：1.5～2.2 V，选择「最小电流」',24,bold=True)
            self.table(35,119,420,['电位 / V','电流 / A'],[['1.6','−0.001'],['1.8','−0.002'],['2.0','−0.0015']])
            self.text(35,321,'这一圈取到：1.8 V，−0.002 A',21,BLUE,bold=True)
            self.text(35,365,'按记录取极值，未做峰拟合。',20)
            self.arrow(463,230,529,230)
            self.text(545,75,'额外输出：峰分析.xlsx',24,bold=True)
            self.text(545,112,'工作表「电流+电位」',20)
            self.table(545,134,420,['文件','第1圈电流 / A','对应电位 / V'],[['CV样品','−0.002','1.8']])
            self.text(545,266,'工作表「logI」',20)
            self.table(545,288,420,['文件','对应电位 / V','log10|I(A)|'],[['CV样品','1.8','−2.69897']])
            self.text(35,422,'多圈、多个区间会增加对应列；同一电压的正扫和反扫记录一起比较。',19)
            self.text(35,455,'区间内没有记录时留空；电流为 0 时，logI 留空。',18,color='#637A9D')
        elif self.index==6:
            self.text(35,74,'输入：EIS_A.txt、EIS_B.txt、CV_C.txt',24,bold=True)
            for x,title,count,lines in (
                (35,'全部文件合并','1 个 Excel',('文本数据.xlsx','  ├ EIS_A 工作表','  ├ EIS_B 工作表','  └ CV_C 工作表')),
                (350,'按类型合并（默认）','2 个 Excel',('EIS数据.xlsx','  ├ EIS_A 工作表','  └ EIS_B 工作表','CV数据.xlsx','  └ CV_C 工作表')),
                (665,'每个文件单独','3 个 Excel',('0001_EIS_A.xlsx','0002_EIS_B.xlsx','0003_CV_C.xlsx','每本内各有一个工作表'))):
                self.rect(x,115,300,288)
                self.text(x+18,148,title,22,bold=True); self.text(x+18,186,count,22,BLUE,bold=True)
                for n,line in enumerate(lines):self.text(x+18,232+n*31,line,18)
            self.text(35,443,'工作表按源文件命名；每个文件单独导出时，文件名前加序号以避免重名。',19)

    def draw(self, width=None, height=None):
        self.picture.delete('all')
        w,h=max(1,width or self.picture.winfo_width()),max(1,height or self.picture.winfo_height())
        self.scale=min(w/1000,h/480); self.ox=(w-1000*self.scale)/2; self.oy=(h-480*self.scale)/2
        if w<20 or h<20:return
        if self.index==len(self.steps)-1:
            self.draw_failed(); return
        if self.mode=='text' and self.index in range(1,7):
            self.draw_text_example(); return
        scene=self.index if self.mode=='battery' else {0:0,7:3,8:4}[self.index]
        if scene==4:
            self.rect(30,45,455,370); self.rect(30,45,455,45,'#E7F0FF')
            self.text(52,67,'本批结果文件夹',22,bold=True)
            self.text(55,124,'选择需要画图的 Excel',18,color='#637A9D')
            self.rect(55,170,400,72,'#E9F4FF',BLUE,2)
            self.rect(73,187,40,40,'#16845A'); self.text(93,207,'X',24,'white','center',True)
            self.text(130,205,'循环数据.xlsx' if self.mode=='battery' else 'CV数据.xlsx（示例）',22)
            self.text(55,294,'电池：一个测试文件一个工作表',18)
            self.text(55,326,'文本：按选择的合并方式生成文件',18)
            self.rect(570,45,400,370); self.text(595,80,'支持文件上传的 AI 对话',22,bold=True)
            self.rect(595,120,350,108,'#F0F5FC'); self.text(615,156,'把 Excel 拖到这里',22,color=BLUE,bold=True)
            self.text(615,194,'再补充你的绘图要求',18)
            self.rect(595,270,350,110,'#E9F4FF')
            self.text(615,299,'例如：以循环号为横轴，' if self.mode=='battery' else '例如：以电压为横轴，',18)
            self.text(615,330,'放电比容量为纵轴绘制曲线。' if self.mode=='battery' else '电流为纵轴，绘制 CV 曲线。',18)
            self.arrow(460,205,580,172); return
        self.rect(25,42,950,396)
        self.rect(25,42,145,396,'#EAF2FF')
        self.text(42,77,'电池数据工具',18,bold=True)
        self.rect(35,104 if self.mode=='battery' else 155,125,40,'#D8E9FF')
        self.text(45,125,'电池文件提取',17,color=BLUE if self.mode=='battery' else '#637A9D')
        self.text(45,175,'TXT 转 Excel',17,color=BLUE if self.mode=='text' else '#637A9D')
        self.text(45,227,'使用说明',17)
        self.text(45,329,'程序更新',17,bold=True)
        self.rect(35,347,125,34,'#D8E9FF');self.text(97,364,'检查更新',17,BLUE,'center')
        self.tick(37,396);self.text(58,402,'自动检查更新',14)
        self.text(190,78,'电池文件提取' if self.mode=='battery' else 'TXT 转 Excel',24,bold=True)
        self.rect(190,106,490,65,'#EDF5FF')
        self.text(205,126,'拖入文件或文件夹',18,bold=True)
        self.rect(401,121,132,35,'#E0EDFF'); self.text(467,139,'选择文件夹',17,BLUE,'center')
        self.rect(543,121,121,35,BLUE); self.text(603,139,'添加文件',17,'white','center')
        self.rect(190,192,490,35,'#F0F5FC'); self.text(205,210,'文件名称',17); self.text(527,210,'处理状态',17)
        for row in range(3):
            y=253+row*43
            self.rect(202,y-8,17,17,'#EDF3FB',BLUE)
            if row != 1: self.tick(203,y-7)
            self.text(232,y,f'样品_{row+1:02d}.'+('cex' if self.mode=='battery' else 'txt'),18)
            failed=self.index==5 and row==1
            self.rect(521,y-14,143,29,'#E4F6ED' if scene>=3 else '#F0F3F8')
            self.text(592,y,'未勾选' if row==1 else '已完成' if scene>=3 else '等待处理',16,'#247559' if scene>=3 and row!=1 else '#627798','center')
        self.rect(190,368,490,52,'#EFF5FD'); self.text(205,394,'已勾选 2 个 · 只处理勾选项',16)
        self.rect(487,379,177,31,'#E2EDFF'); self.text(575,395,'打开失败文件夹',16,BLUE,'center')
        self.rect(706,60,250,365,'#F8FAFE'); self.text(724,81,'导出设置' if self.mode=='battery' else '转换设置',22,bold=True)
        labels=('循环号','充电比容量','放电比容量','充放电效率') if self.mode=='battery' else ('EIS 阻抗','CV 循环伏安','普通表格')
        for n,label in enumerate(labels):
            self.tick(726,118+n*32); self.text(752,124+n*32,label,18)
        if self.mode=='text': self.text(724,220,'合并：按类型合并 ▾',18)
        self.text(724,248,'保存位置',18,bold=True)
        self.rect(724,264,213,34,'#E9F0FA'); self.text(736,282,'选择位置',17,BLUE)
        self.rect(724,321,213,41,BLUE); self.text(830,342,'开始提取' if self.mode=='battery' else '开始转换',20,'white','center',True)
        self.rect(724,377,213,32,'#E0ECFF'); self.text(830,394,'打开结果文件夹',17,BLUE,'center')
        boxes=((190,106,490,65),(718,104,227,122),(718,257,227,47),(718,314,227,54),(718,370,227,46),(481,373,189,43))
        self.highlight(boxes[scene])
