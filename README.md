# 电池数据处理工具

新威 **NDAX**、蓝电 **CEX** 批量提取循环数据；**TXT / CSV / TSV** 整理成 Excel。Windows 64 位本地运行，无需安装 Python。

**[下载 v0.5.7 程序＋离线图解](https://github.com/culture-medium/battery-data-tool/releases/download/v0.5.7/BatteryDataTool-0.5.7-Windows-x64.zip)** · [只下载 EXE](https://github.com/culture-medium/battery-data-tool/releases/download/v0.5.7/BatteryDataTool-0.5.7-Windows-x64.exe) · [完整操作图解](docs/guide.md) · [校验值](https://github.com/culture-medium/battery-data-tool/releases/download/v0.5.7/SHA256.txt)

解压后双击 **电池数据处理工具.exe**，只保留这个程序也能运行。不会操作时，打开包内 **使用图解.html**，跟着图片逐步操作。左下角可检查更新，发现新版后点击「更新并重启」；旧程序有备份，设置和结果保留。

## 新威、蓝电：提取什么，怎样操作

![电池文件提取：添加文件夹、选择指标和保存位置、开始提取；输出循环号、充放电比容量和效率](docs/images/battery-overview.png)

[查看电池提取 6 步图解 →](docs/guide.md#battery)

## TXT 转 Excel

**目前主要用辰华工作站（CHI）的数据验证。其他厂商的数据不保证转换成功，可将文件发至 [2315379890@qq.com](mailto:2315379890@qq.com)，我会继续完善兼容性。**

![TXT 操作总览：选择类型和合并方式，再选择保存位置并开始转换](docs/images/text-overview.png)

### EIS：转换前后

![辰华 EIS 原始文本与完整列、绘图两列的 Excel 输出对照](docs/images/text-03.png)

### CV：转换前后

![辰华 CV 连续电压电流记录，转换为各圈横向并排的 Excel 列](docs/images/text-04.png)

<details>
<summary>普通 TXT / CSV / TSV：看分列示例</summary>

![普通文本按分隔符整理成 Excel 单元格，保留编号前导零](docs/images/text-05.png)

</details>

[查看 TXT 转换 10 步图解 →](docs/guide.md#text)

## 如果有文件提取失败

可选择集中复制，方便统一手动处理；原文件保留。也可点击「反馈失败文件」，查看清单并勾选后点击「同意并发送」，经 FormSubmit 转发给作者；每次发送前都会说明上传内容。也可以把文件发到 **[2315379890@qq.com](mailto:2315379890@qq.com)**。我会根据文件排查问题，修复后把能正确处理这类文件的程序发回给你。

<details>
<summary>查看失败文件整理图解</summary>

![如果有文件提取失败，可确认后集中复制，并打开失败文件夹统一处理](docs/images/battery-06.png)

</details>

蓝电尾圈异常时，仅在边界可确认、前面循环通过检查后保留前面的数据。界面标明「部分提取 · 跳过尾圈」，Excel 橙色标签及首列表头附说明；正常单向尾圈保留，中间错误仍报错。「更多设置」可关闭尾圈兜底。

格式兼容还在完善，建议先与原软件导出表核对。文件提取成功率不代表数值准确率；其中跳过尾圈的文件数会单独显示。

---

程序版本 **0.5.7** · 支持更多蓝电暂停续测记录，增加尾圈兜底、在线更新及经用户同意的异常文件反馈。

[本次更新与验证范围](https://github.com/culture-medium/battery-data-tool/releases/tag/v0.5.7) · [历史下载](https://github.com/culture-medium/battery-data-tool/tree/main/downloads)

[统计口径、源码运行与验证范围](docs/technical.md) · [详细参数说明](docs/parameters.txt) · [第三方组件与许可证](THIRD_PARTY_NOTICES.md)
