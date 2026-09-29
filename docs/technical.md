# 技术说明与验证范围

[返回图片首页](../README.md)

## 蓝电统计口径

- **先充后放**：效率为放电/充电；没有内部参考值时，保持率与上一圈放电量相比。
- **先放后充**：效率为充电/放电；没有内部参考值时，保持率与上一圈充电量相比。
- 有已核验内部参考值时，按参考值生效位置计算；工步配置指定首圈充电参考时，以首圈充电量为基准。首尾单向循环保留。
- 百分比超过 999% 时按蓝电软件显示为 0，原始容量/能量保留。该显示边界由本机原厂读取库对临时副本的独立实验核验，程序无需原厂库运行。
- 能量可下降或为负数，按工步末值保留，不取最大值、归零或据此重排。下降次数和原始记录位置保存在批次记录及 JSON 中；容量、时间和循环顺序仍独立检查。
- 无活性质量时导出容量 **mAh**、能量 **mWh**；有质量时导出比容量 **mAh/g**、比能量 **Wh/kg**。新威能量单位为 **Wh**。

默认读取文件内已核验设置。如出现「需确认口径」，选中文件，使用「更多操作 → 蓝电循环口径」，选择与蓝电软件一致的口径后重试。修改口径后必须重新提取。

程序保留文件原始工步顺序，检查循环计数、时间、方向、遗漏和重复分配。未知布局、量程或边界冲突会明确报错。已核验的静置暂停/恢复允许一个计时单位的回退，要求相应状态事件存在且容量/能量不变；保留原始记录顺序。

## 从源码运行

需要 Windows 和 Python 3.12。在项目目录执行：

```powershell
py -3.12 -m venv .build-venv
.\.build-venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.build-venv\Scripts\python.exe neware_app.py
```

打包为独立 EXE：

```powershell
.\build_integrated.ps1
```

生成文件位于 `release_build/BatteryDataTool_053.exe`，PyInstaller 会收集 TkDnD 本地库及第三方许可证。

## 测试与验证范围

不依赖实验数据的测试：

```powershell
.\.build-venv\Scripts\python.exe -m unittest test_neware_extract.LogicTests test_neware_batch test_app_preferences test_land_energy test_land_recovery test_land_terminal test_batch_feedback test_ui_layout -v
```

0.5.3 未修改提取核心。当前可用的 16 份原始文件共 **4,684 圈**，与已核验的 0.5.0 输出逐圈一致；默认和全字段工作簿共 **54,251 个数值单元格**逐项核对。另 4 份历史原始文件已不在原路径，因此没有计入本次重测。

0.5.0 独立 EXE 曾在本地回归 20 份电池文件，共 **5,566 圈**。其中 11 份的 **24,939 项用户参考指标**在参考显示精度下一致；另 9 份的 **18,110 项数值**与蓝电读取库在绝对或相对 2e-6 容差内一致。这 9 份未提供完整用户参考表，能量保持率未由该库接口独立核验。默认及全字段工作簿共 64,835 个数据单元格逐项核对。原始实验文件、参考答案、个人路径和提取结果不随仓库提供。

兼容已核验的暂停恢复回档及全零占位记录，严格匹配版本、设备、通道和连续状态事件；续测数据必须恢复至暂停前的时间和容量，否则明确报错。收尾电流异常需由后续静置及相同累计值核验。保留源记录顺序，不相加累计量、不取最大值替代末值。运行程序不依赖蓝电软件或读取库。

新增合成测试覆盖恢复序列损坏、截断续测、收尾方向、失败文件复制和目录按钮、勾选/键盘多选、文件去重、导航和窄窗口按钮换行。实际窗口目视检查由用户中止，最终版不声称完成全部页面及缩放比例的目视核验。

文件头统计标志的含义来自已核验 CEX 样本对照，尚无公开格式规范支撑，不能保证任意未来 CEX 文件都适用。旧计数布局也无法单靠结构检查证明原文件未丢失整圈；新版本和不同工步结构仍需官方导出表核验。

拖入测试覆盖 Windows TkDnD DLL 与 Tcl 回调，未模拟物理鼠标拖动。

## 项目结构

- `neware_app.py`：程序入口。
- `neware_extract.py`、`land_extract.py`、`land_statistics.py`：读取原始数据及核对循环口径。
- `neware_batch.py`、`neware_excel.py`：批处理、数值列和工作表导出。
- `text_extract.py`、`text_batch.py`：文本读取、CV 分圈/找峰及 Excel 写入。
- `battery_view.py`、`text_panel.py`、`text_view.py`、`help_guide.py`、`ui_common.py`、`ui_table.py`：界面与图解说明。

第三方组件说明与许可证见 [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) 和 `许可证/`。
