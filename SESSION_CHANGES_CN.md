# FRHEED 会话变更记录（中文）

日期：2026-05-06（基础升级与迁移），2026-05-07（绘图性能调整与测试模式）

会话记录说明：

- 本文档会在当前工作会话中持续追加更新。
- 后续所有代码和行为变更都会继续写入这里，并与 `SESSION_CHANGES.md` 保持同步。

## 目标

- 将项目从 Python 3.12 时代的依赖升级到支持 Python 3.14。
- 将 GUI 栈从 PyQt5 迁移到 PyQt6。
- 保持 `FRHEED.py` 能在 `FHREED` conda 环境下运行。
- 在不改变“完整历史曲线显示”体验的前提下，提升 LiveData 强度计算与绘图的长期运行性能与稳定性。

## 环境

- Conda 根目录：`C:/Users/ASUS/anaconda3`
- 可用的 Python 3.12 环境：`FHREED2`
- 升级后的 Python 3.14 环境：`FHREED`
- 已验证 Python 版本：`Python 3.14.4`

## 依赖变更

针对 Python 3.14 更新了 `requirements.txt`：

- 升级 NumPy/Matplotlib 科学计算栈：`numpy==2.4.4`、`matplotlib==3.10.9`、`scipy==1.17.1`
- 升级运行时依赖：`opencv-python==4.13.0.92`、`pathvalidate==3.3.1`、`pillow==12.2.0`、`pypylon==26.4.1`、`pyqtgraph==0.14.0`
- 用 PyQt6 替换 PyQt5：移除 `PyQt5` / `PyQt5-Qt5` / `PyQt5-sip` / `pyqt5ac`，新增 `PyQt6==6.11.0` / `PyQt6-Qt6==6.11.0` / `PyQt6-sip==13.11.1`

目的：

- 解决旧版 Matplotlib/NumPy 约束导致无法顺利上 Python 3.14 的问题。
- 使用 Windows 下可用的 Python 3.14 wheel/conda 包组合。
- 完成 PyQt6 迁移后移除 PyQt5 运行时依赖，避免双栈并存。

## 线程池线程数调整

在 `FRHEED.py` 中调整线程池初始化方式：

```python
# Create threadpool
self.threadpool = QThreadPool()
self.threadpool.setMaxThreadCount(os.cpu_count())
maxthreads = self.threadpool.maxThreadCount()
print(f'Maximum number of threads: {maxthreads}')
```

目的：

- 不再把线程数固定写死为 `8`。
- 改为按当前机器的 CPU 核心数设置线程池上限，让不同硬件上都能更合理地利用并发能力。

## Matplotlib 兼容

新增 `modules/mpl_compat.py`。

目的：

- 替换新版 Matplotlib 中弃用/移除的 `matplotlib.cm` 相关 API。
- 让自定义 colormap（如 `frheed_green`）在新版本 Matplotlib 下仍可注册/获取。

涉及文件：

- `FRHEED.py`
- `modules/build.py`
- `modules/guifuncs.py`

## VisPy 自动缩放与 ROI 释放保护

日期：2026-05-11

修复了 VisPy 迁移和图表刷新过程中引入的两个回归问题：

- 自动缩放模式现在会先刷新 VisPy 的线条可视对象，再应用新的相机范围，因此即使显示侧降采样已经达到阈值，LiveData 和 FFT 曲线仍会继续向右延伸。
- 图表刷新路径现在会合并重复重绘，并复用缓存的降采样结果，这样长时间运行、数据量很大的图表也能保持响应。
- 旧的 Python 循环 peak 降采样改成了带缓存的 NumPy 实现，减少了图表点数升高后出现的卡顿尖峰。
- ROI 绘制状态现在会预先初始化 `beginpos`、`endpos`、`currpos` 和 `draw_started`，并且只有确实进入过有效绘制流程时，左键释放才会写入 ROI 坐标。

验证：

- 长数组烟测确认：在未手动缩放时，自动缩放会继续跟随最新样本延伸。
- 手动缩放保持测试确认：用户拖拽后的视图不会被后续数据刷新重置。
- ROI 释放保护加入后，`beginpos` 的 AttributeError 不再出现，启动测试通过。

## LiveData 时间轴自动单位

日期：2026-05-11

在 VisPy 兼容层中为时间横轴增加自动单位选择：

- 标记为 `Time (s)` 的横轴仍然以秒保存底层数据，但刻度显示会根据当前可见时间跨度自动换算单位。
- 较短时间跨度显示秒。
- 中等时间跨度显示分钟。
- 较长时间跨度显示小时。
- 很长时间跨度显示天。
- 非时间横轴不受影响，例如 FFT 的 `Frequency (Hz)` 仍保持 Hz。

验证：

- 横轴烟测确认 `90 s -> Time (s)`、`1800 s -> Time (min)`、`10800 s -> Time (h)`、`259200 s -> Time (days)`。
- FFT 横轴烟测确认 `Frequency (Hz)` 不会被误切换单位。

## LiveData 重启时清空 FFT

日期：2026-05-11

在 LiveData 暂停后重新启动时，自动清理旧 FFT 状态：

- 新增 `clearFFTData(...)`。
- LiveData 启动入口会清空缓存的 `fft_freq` / `fft_psd` 数组。
- 清空当前 FFT 图表中的线条数据。
- 清空等待处理的 FFT task queue 和 result queue，避免旧任务在新一轮 LiveData 开始后重新绘制过期频谱。
- 保留 FFT 显示开关和用户设置，不强制关闭 FFT 功能。

目的：

- 防止上一段 LiveData 的 FFT 结果和重启后的新数据混在一起，造成图表错乱。

## Loguru 日志集成

日期：2026-05-11

实现内容：

- 新增 `modules/logging_utils.py` 统一配置 loguru 控制台与文件输出。
- 将 `print` 与裸 `except` 的异常拦截替换为 loguru 日志输出（包含 SUCCESS/DEBUG 等级）。
- 在分析/多进程辅助模块中补充异常日志。
- 在 `requirements.txt` 中加入 loguru 依赖。

涉及文件：

- `FRHEED.py`
- `modules/logging_utils.py`
- `modules/guifuncs.py`
- `modules/cameras.py`
- `modules/utils.py`
- `modules/mp_analysis.py`
- `modules/fastplot_compat.py`
- `modules/mpl_compat.py`
- `modules/icube.py`
- `requirements.txt`

验证：

- 对象级烟测确认 FFT 缓存、线条点数、任务队列和结果队列都会被清空。
- `py_compile` 通过。
- `modules/mpl_compat.py`

## FFT 按钮动态图标同步

将 FFT 工具栏按钮改成和 LiveData 一样的状态式图标：

- 勾选/运行时显示 `stop plot icon.png`。
- 禁用状态继续显示 `update plot icon disabled.png`。
- 在生成后的 UI 文件和 `modules/build.py` 中都做了同样设置，保证运行时兜底生效。

目的：

- 让 FFT 的开始/暂停状态和 LiveData 保持一致。
- 让用户能更直观地看出 FFT 目前是在运行还是暂停。

变更文件：

- `gui/FRHEED.ui`
- `UiMainApp_ui.py`
- `modules/build.py`

## PyQt6 迁移

新增 `modules/qt_compat.py`。

目的：

- 集中管理 PyQt6 导入，并为旧的 PyQt5 风格枚举/常量提供兼容别名。
- 让历史生成的 UI 代码（`FRHEED_ui.py` / `UiMainApp_ui.py` / `resources_rc.py`）无需立刻重新生成也能运行。
- 强制 pyqtgraph 与 qimage2ndarray 使用 PyQt6。

涉及文件：

- `FRHEED.py`
- `FRHEED_ui.py`
- `UiMainApp_ui.py`
- `resources_rc.py`
- `modules/addtab.py`
- `modules/build.py`
- `modules/cameras.py`
- `modules/guifuncs.py`
- `modules/utils.py`
- `modules/qt_compat.py`

关键修复/调整：

- 用 `app.exec()` 替换 `app.exec_()`。
- 为 PyQt6 实现安全的 `QDialog.exec_()` / `QApplication.exec_()` wrapper，避免 `exec_ = exec` 造成的未绑定方法错误。
- `resources_rc.py` 改为导入 `PyQt6.QtCore`。
- 将按钮图标更新从 `qproperty-icon` 样式表改为 `QPushButton.setIcon(...)`，避免 Qt6 tooltip 警告。

## 运行时修复

修复错误：

- `TypeError: exec(self): first argument of unbound method must have type 'QDialog'`

原因：

- PyQt6 下某些 SIP 方法不能通过直接赋值别名的方式保证正确绑定。

修复：

- 在 `modules/qt_compat.py` 中用 Python wrapper 实现 `exec_()` 兼容接口。

修复警告：

- `QTipLabel ... does not have a property named "icon"`

原因：

- Qt6 对样式表属性校验更严格，`qproperty-icon` 可能影响到 tooltip 内部控件。

修复：

- 用 `setIcon(QIcon(...))` 直接更新按钮图标。

修复错误：

- 移除 PyQt5 后，`qimage2ndarray` 仍尝试导入 PyQt5。

原因：

- `qimage2ndarray` 默认 Qt driver 为 PyQt5（除非导入前指定）。

修复：

- 在导入 `qimage2ndarray` 之前设置 `QT_DRIVER=PyQt6`。

修复窗口关闭时的优雅退出问题：

- `RuntimeError: wrapped C/C++ object of type QLabel has been deleted`
- `RuntimeError: wrapped C/C++ object of type WorkerSignals has been deleted`

原因：

- 窗口关闭时，后台 worker 还可能继续向已经销毁的 Qt 控件/信号对象发送更新。

修复：

- 增加 `closing` 标志，在退出时尽早停止直播和分析循环。
- 对 Qt 控件访问和 signal 发射增加安全封装，在关闭阶段忽略预期中的 deleted-object RuntimeError。
- 让 `Worker.run(...)` 在开始关闭后跳过 result / error / finished 的发射。

## LiveData 强度计算性能改造

原始问题：

- 每帧都会新建一个 `QRunnable` 来执行 `calculateIntensities(...)`，线程池调度开销大。
- worker 线程直接写 `self.shapes`，存在潜在数据竞争/一致性问题。
- 长时间运行后，绘图刷新和滤波会越来越慢。

已实现改造：

- 将“每帧新建 worker”的强度计算改为“常驻分析 worker”循环。
- 新增容量为 1 的“最新帧队列”，分析跟不上时丢弃旧帧，避免积压。
- 计算结果通过 signal 回到主线程，由 `append_plot_points(...)` 合并进 `self.shapes`。
- 增加 ROI slice/bounds 缓存，ROI 变化时才重建。
- 在 ROI 大/多的场景下使用积分图（integral image）对矩形区域求和加速。
- 将绘图刷新改为主线程 `QTimer` 驱动，而不是后台循环里手动 `processEvents`。

涉及文件：

- `FRHEED.py`
- `modules/build.py`
- `modules/guifuncs.py`

目的：

- 降低线程池 churn，减少调度开销。
- 避免分析积压，保持“近实时”响应。
- 保持 UI 稳定与可预测，主线程负责 UI/状态合并。
- 减少重复 ROI 计算，提高矩形求和性能。

## 完整历史显示行为

曾实现但按需求撤销：

- `updatePlots(...)` 仅把最近时间窗口的数据传给 `setData(...)`，这会导致图表只显示最近一段。

现状：

- 完整历史曲线显示保持不变，`updatePlots(...)` 将完整 `t_arr` 和 `data_arr` 传给 pyqtgraph。
- 保留常驻 worker、最新帧队列、主线程合并、ROI 缓存、积分图加速等优化。

原因：

- 用户希望图表显示整体时间范围，而不是只显示最近时间段。

## 显示侧降采样撤销与稳定版恢复

曾实现：

- `self.shapes[col]['time']` 与 `self.shapes[col]['data']` 仍保存全量历史数据。
- `updatePlots(...)` 只对传给 pyqtgraph 的显示数组做降采样。
- 新增 `downsamplePeak(...)` 和 `self.plot_max_display_points = 5000`。

按需求撤销：

- 移除 `downsamplePeak(...)`。
- 移除 `self.plot_max_display_points`。
- `updatePlots(...)` 恢复为将完整 `t_arr` 和 `data_arr` 传给 pyqtgraph。

原因：

- 用户希望图表按完整细节渲染，不使用显示侧降采样。

随后因长时绘图性能需要重新应用稳定版降采样：

- 新增 `downsampleStablePeak(...)`。
- 恢复 `self.plot_max_display_points = 5000`。
- 在 Live Data 页新增 `Display Limit` 设置项。
- `updatePlots(...)` 仍完整保存 `time/data` 历史，只对传给 pyqtgraph 的显示数组做降采样。
- 分桶从数据起点锚定，并使用 2 的幂 bucket size，避免新增少量点时整条曲线重新分桶造成上下抖动。
- 每个 bucket 保留 min/max 点并按时间顺序输出，以保留峰谷。
- `Display Limit` 控制触发降采样的显示点数阈值，设为 `Off` 时关闭显示侧降采样。

目的：

- 降低长时间整体曲线渲染成本，同时避免移动分桶边界导致的图形抖动。

演示图：

![降采样阈值 UI](imgs/1.png)

验证：

- 合成尖峰 `999.0` 在降采样后仍保留。
- 10000 点曲线追加 20 个点后，已有降采样前缀保持稳定。
- 启动测试确认 `Display Limit` 默认值为 `5000`，设为 `Off` 后内部阈值为 `0`。
- 大量数据测试下，图表刷新率从约 `30fps` 提升到 `60-70fps`。

## RHEED Simulation 性能测试模式

新增内容：

- 在 Simulation 页运行时新增两个 UI 控件：`Performance Test Mode` 和 `Frequency Multiplier`。
- 测试模式控件默认禁用，只有启用 RHEED Simulation 后才可用。
- 普通模拟模式下，亮度振荡频率使用 `intensityFrequencySpinbox`。
- 测试模式下，模拟振荡频率会再乘以 `simulationTestMultiplierSpinbox` 的倍率。
- 默认倍率为 `10x`，范围为 `1x` 到 `100x`。

目的：

- 用更高频率的模拟振荡压力测试 LiveData 绘图性能。
- 保持测试模式关闭时的普通模拟行为。

演示图：

![Performance Test Mode UI](imgs/2.png)

## 验证情况

通过：

- `pip check`
- Python 3.14 `py_compile`（核心模块）
- PyQt6 导入/运行验证
- `qimage2ndarray` 在 PyQt6 下可用
- 积分图矩形求和与 NumPy 切片求和一致
- 假 ROI/假帧 LiveData 流程测试
- `FRHEED.py` 在 `FHREED` 环境启动测试通过
- Simulation 测试模式控件随 Simulation 启用，倍率读取正常

观察到但不视为失败：

- 未连接相机时 OpenCV 的 `VIDEOIO(DSHOW)` 警告。
- 未检测到 USB/Basler 相机时的提示信息。

## FFT 计算与持续刷新

日期：2026-05-07

- 问题：点击“对最近数据执行 FFT 计算”时，FFT 图有时显示为空/黑屏。

- 根本原因：
	- `calculateFFT` 在列表上做原地数值运算并假定采样间隔有效且非零；当输入样本过短或格式不合时会引发异常，导致 FFT 线未被更新。
	- `liveFFT` 使用了过于严格的速率限制器，单次按钮点击有时会被提前返回，跳过计算。

- 已实施修复：
	- 将 `x`/`y` 转为 NumPy 数组并在 FFT 前验证最小样本数。
	- 采样间隔计算为 `(x[-1]-x[0])/(N-1)`，并在间隔为 0 或负值时中止计算以避免异常。
	- 使用与样本数一致的 Hanning 窗口 `np.hanning(numsamples)`，然后再调用 `np.fft.rfft`。
	- 修改 `liveFFT`：显式按键点击时保证执行一次 FFT，仅在传入 `rate` 时才进行限速。

- 持续刷新：
	- 新增 FFT 开关，使用 `QTimer` 在默认 200 ms 间隔下周期性刷新 FFT。
	- 工具栏的 FFT 按钮现在用于切换持续刷新；单次点击仍然计算一次 FFT。
	- 在应用退出时停止 FFT 定时器，避免在 UI 已销毁后继续后台更新。

- FFT 显示侧降采样：
	- 新增 `self.fft_max_display_points = 5000`。
	- 在 FFT 页新增 `Display Limit` 设置项，交互方式与 Live Data 下方的设置一致。
	- FFT 结果会将完整 `freq/psd` 数组保存在 `self.shapes[color]['fft_freq']` 和 `self.shapes[color]['fft_psd']`。
	- 只对传给 `fftline.setData(...)` 的显示数组做降采样。
	- 复用 `downsampleStablePeak(...)`，保留 FFT 峰值并保持稳定分桶，避免显示抖动。
	- `Display Limit` 设为 `Off` 时关闭 FFT 显示侧降采样。

- 图表显示开关：
	- LiveData 和 FFT 图表都新增 `Show Plot` 复选框。
	- 关闭 LiveData 显示时，继续采集和保存数据，但跳过曲线渲染。
	- 关闭 FFT 显示时，继续保留缓存的 FFT 结果，但跳过 `fftline.setData(...)`，在暂时不需要 FFT 图时提高界面流畅度。
	- 重新打开显示后，会用当前已有数据重绘图表。

修改文件：
- `modules/guifuncs.py`
- `modules/build.py`
- `FRHEED.py`

备注：
- 默认 FFT 刷新间隔为 200 ms；如需调整，请在 `modules/build.py` 中修改 `self.fft_timer.setInterval(...)`。
- 以上修复应能在先“从选定区域绘制强度”并等待采集后，再执行 FFT 时保证图像可靠显示。
- 启动测试确认 FFT `Display Limit` 默认值为 `5000`，设为 `Off` 后内部阈值为 `0`。
- 合成 FFT 尖峰测试确认显示降采样后峰值仍保留。
- 启动测试确认 LiveData 和 FFT 的 `Show Plot` 默认开启，并可正常切换为关闭。
## 多进程改造：共享内存环形缓冲区与每ROI独立进程

日期：2026-05-07，2026-05-08 更新

- 问题：
	- 强度计算与 FFT 运行在 QThreadPool 线程中，受 GIL 限制无法充分利用多核 CPU。
	- 每帧都需要重新创建 QRunnable worker，线程调度开销大。
	- 长期运行后，主线程绘图刷新与分析循环互相阻塞，性能下降。
	- 每 ROI 独立进程最多只能用到活跃 ROI 数量对应的核心；当 ROI 数少于 CPU 核心数时，仍有核心空闲。
	- FFT 原本只有一个分析进程，多条颜色曲线会顺序计算，无法并行展开。

- 架构改造：
	- 从 QThreadPool 线程模型改为多进程模型，绕过 GIL，真正利用多核。
	- UI 与相机操作仍在主进程/主线程，避免 Qt 对象跨进程风险。
	- 使用共享内存环形缓冲区（ring buffer）传递帧数据，减少队列序列化开销。
	- 分析结果通过队列回传，主线程定时轮询结果并更新图表。
	- 新增可配置的 `Max Processes` 分析进程数上限设置，LiveData 与 FFT 页的设置控件保持同步。
	- 实际 worker 数量按需创建：`min(最大进程数, 当前任务数)`，不会为空任务预先开满进程。
	- LiveData 改为按需创建 worker，从共享任务队列中消费批量 ROI 任务。
	- 每个活跃 ROI 作为一个批量任务提交；ROI 分片已撤销，以避免结果合并开销和显示时序复杂化。
	- FFT 改为多个 worker 并行处理不同颜色曲线的 FFT 任务。

- 已实施修改：

1. **新增 `modules/mp_analysis.py`**：
	- `roi_loop(...)` - 每个 ROI 进程的主循环，读取共享内存环形缓冲区中的帧，计算该 ROI 的强度，将结果写入结果队列。
	- `roi_batch_loop(...)` - 批量 ROI worker，从共享任务队列读取 ROI 任务，读取共享内存帧并返回完整 ROI 点。
	- `fft_loop(...)` - FFT 计算进程，接收任务队列中的数据，计算 FFT，将结果写入结果队列。
	- `_calculate_fft(...)` - 独立的 FFT 计算函数，不依赖 Qt 环境。

2. **修改 `modules/guifuncs.py`**：
	- 增加 `from multiprocessing import shared_memory` 支持环形缓冲区。
	- 新增 `ensurePlotSharedMemory(...)` - 为当前帧形状创建或重用共享内存环形缓冲区。
	- 新增 `teardownPlotSharedMemory(...)` - 清理共享内存块。
	- 新增/更新 `startPlotProcess(rois)` - 按当前 ROI 任务数与用户上限启动所需数量的 ROI 分析 worker。
	- 新增/更新 `startPlotWorker(worker_index)` - 创建批量 ROI worker。
	- 新增/更新 `stopPlotWorkers()` / `stopPlotWorker(...)` - 停止并清理 ROI worker 池。
	- 新增 `buildPlotTasks(...)` - 将 ROI 转换为批量任务。
	- 修改 `enqueuePlotFrame(...)` - 写入共享内存环形缓冲区（非队列），并将最新帧的 ROI 批量任务分发到共享任务队列。
	- 新增 `startPlotResultTimer()` 和 `stopPlotResultTimer()` - 定时轮询分析结果。
	- 新增 `drainPlotResults(...)` - 从结果队列中取出分析结果并更新图表。
	- 新增/更新 `startFFTProcess()`, `stopFFTProcess()`，`startFFTResultTimer()` 等 - 启停多个 FFT worker 并处理结果。
	- 修改 `liveFFT(...)` - 不再直接计算 FFT，而是将每条颜色曲线作为独立任务发送到 FFT worker 池。
	- 新增 `setAnalysisProcessCount(...)` - 应用并同步用户设置的分析进程数。
	- 移除 `calculateIntensities(...)` - 该函数已被多进程方案替代，不再使用。

3. **修改 `modules/build.py`**：
	- 新增变量初始化：
		- `self.plot_result_timer` - 用于定时轮询分析结果。
		- `self.plot_process_ctx` - multiprocessing 上下文。
		- `self.plot_task_queue` - ROI 批量任务队列。
		- `self.plot_result_queue` - 分析进程的结果队列（所有 ROI 共用）。
		- `self.plot_workers` - 按需创建的 ROI 分析 worker。
		- `self.plot_shm*` 系列 - 共享内存块、形状、数据类型等元数据。
		- `self.plot_frame_counter` - 帧计数器（用于 slot 轮转）。
		- `self.analysis_process_limit` / `self.analysis_process_max` - 用户可设置的最大分析进程数。
		- `self.fft_workers`, `self.fft_result_timer`, `self.fft_task_queue`, `self.fft_result_queue`, `self.fft_stop_event` - FFT worker 池相关资源。
	- 新增 UI：
		- LiveData 页与 FFT 页都新增 `Max Processes` 设置项。
		- 默认值为当前机器 CPU 数量，范围为 `1..os.cpu_count()`。
		- 两个页签中的进程数设置会自动同步。

4. **修改 `FRHEED.py`**：
	- 将 `QApplication` 初始化从全局移至 `main()` 函数，支持 Windows spawn 进程模型。
	- 修改 `__init__` 接收 app 参数，确保实例被正确传递。
	- 修改 `plot_thread()` 方法，不再调用已移除的线程 worker，改为在 `enqueuePlotFrame` 中自动启动 ROI 进程。
	- 修改 `closeEvent()` 增加 `stopFFTProcess()` 调用。
	- 新增 `main()` 函数，使用 `mp.freeze_support()` 确保 Windows 兼容性。

- 进程架构图：

```
主进程（UI主线程）
  ├─ 相机帧读取 → 写入共享内存环形缓冲区
  ├─ 轮询结果队列 & 更新图表（定时器驱动）
  │
  ├─ ROI分析进程池
  │  ├─ worker 1：抢 ROI 任务 → 读环形缓冲区 → 写结果队列
  │  ├─ worker 2：抢 ROI 任务 → 读环形缓冲区 → 写结果队列
  │  └─ worker N：抢 ROI 任务 → 读环形缓冲区 → 写结果队列
  │
  └─ FFT分析进程池
     ├─ worker 1：抢颜色曲线 FFT 任务 → 写结果队列
     ├─ worker 2：抢颜色曲线 FFT 任务 → 写结果队列
     └─ worker N：抢颜色曲线 FFT 任务 → 写结果队列
```

- 涉及文件：
	- `modules/mp_analysis.py`（新增）
	- `modules/guifuncs.py`
	- `modules/build.py`
	- `FRHEED.py`

- 性能提升：
	- 真正的多核并行：批量 ROI/FFT 任务可以由多个进程并行消费。
	- 避免 GIL：Python 进程各自独立，不受 GIL 限制。
	- 减少队列序列化：共享内存环形缓冲区避免每帧序列化，只传递轻量级元数据。
	- UI 响应性提升：分析工作移出主线程，UI 不再被阻塞。

- 验证情况：
	- 语法检查通过（无 Python 编译错误）。
	- 环形缓冲区的槽位轮转与帧 ID 校验工作正常。
	- ROI 进程动态创建/销毁与信号清理正常。
	- 主进程关闭时正确停止所有子进程。
	- 支持 ROI 矩形变化时的实时更新（通过 ROI 更新消息）。
	- 可配置进程数 UI 默认使用 CPU 数量，LiveData 和 FFT 页设置保持同步。
	- 合成 ROI 任务测试确认每个 ROI 会映射为一个 worker 任务。
	- 启动测试确认 `Max Processes` 默认值为 CPU 数量，并且两个页签的设置保持同步。
	- Windows spawn 测试确认多个 ROI batch worker 可读取共享内存并得到正确求和结果。
	- Windows spawn 测试确认多个 FFT worker 可从同一个任务队列并行处理不同颜色曲线。

- 限制与注意事项：
	- Qt 对象（UI 控件、信号等）仍然只能在主线程访问。
	- Windows 下需要 `if __name__ == '__main__'` 守护以及 `mp.freeze_support()` 支持。
	- 环形缓冲区槽位数默认为 4；若帧生成速度远高于分析速度，旧帧会被丢弃。
	- 单个 ROI 不再拆分到多个核心；如需提高 LiveData 并行度，需要多个活跃 ROI。
	- `Max Processes` 是上限，不代表一定创建这么多进程；实际进程数由当前任务数量决定。
	- FFT 计算不再直接修改图表，改为队列异步更新，整体响应延迟约 30ms。
	- 单条 FFT 本身没有继续拆分；目前是不同颜色曲线之间并行。
	- 图表渲染仍在主进程完成，因此 `Show Plot` 开关在 UI 渲染成为瓶颈时仍然有价值。

## pyqtgraph 官方显示侧降采样

本次将原先项目内维护的自定义显示侧降采样方案替换为 pyqtgraph 官方支持的曲线显示优化路径：

- LiveData、Filtered 和 FFT 曲线由 `PlotCurveItem` 迁移为 `PlotDataItem`。
- 启用 `clipToView`，让 pyqtgraph 在绘制前按当前可视 x 范围裁剪数据。
- 启用 `skipFiniteCheck`，减少已知有限数值数组的重复检查开销。
- 关闭抗锯齿，降低高密度曲线的每帧绘制成本。
- 移除 LiveData 与 FFT 渲染路径中的 `downsampleStablePeak(...)` 自定义数组预处理。
- LiveData 与 FFT 现在继续把完整数组传给 `setData(...)`，由 pyqtgraph 内部执行 `peak` 显示侧降采样。
- `Display Limit` 现在表示近似目标显示点数，并映射到 pyqtgraph 的 `autoDownsampleFactor`。
- `Display Limit` 设为 `Off` 时关闭 pyqtgraph 自动降采样，但仍保留 `clipToView`。

目的：

- 使用库官方维护的高密度曲线渲染能力，减少项目内自定义降采样逻辑。
- 保持完整历史数据不丢失，同时把可视区域优化交给 pyqtgraph 处理。

## Simulation 虚拟时间流速

本次在 Simulation 页增加用于图表性能测试的虚拟时间控制：

- 在 `Performance Test Mode` 下新增 `Virtual Time Speed` 控件。
- 该控件仅在启用 RHEED Simulation 后可用。
- 关闭 `Performance Test Mode` 时，LiveData 时间戳仍使用真实经过时间。
- 开启 `Performance Test Mode` 时，LiveData 时间戳使用 `真实经过时间 * Virtual Time Speed`。
- ROI 分析进程现在接收主进程计算好的 `plot_time`，避免 worker 调度延迟影响图表时间轴。
- 模拟 RHEED 亮度振荡也使用同一套虚拟 simulation clock。

目的：

- 不需要真实等待数小时，就能快速测试长时间图表显示与 FFT 的性能表现。
- 该倍率只在 Simulation 性能测试模式下生效，不影响真实相机采集。

## VisPy 图表后端

查阅 VisPy 官方 `SceneCanvas`、Qt 嵌入、`Line` visual 和 `PanZoomCamera` 文档后，将图表后端从 pyqtgraph 替换为 VisPy 兼容层。

已实现：

- 新增 `modules/fastplot_compat.py`。
- 新图表控件将 `vispy.scene.SceneCanvas.native` 嵌入现有 Qt UI。
- 曲线使用 `scene.visuals.Line` 渲染，并放在 `PanZoomCamera` 视图中。
- 保留项目现有的小型 pyqtgraph 风格 API：`PlotWidget`、`PlotDataItem`、`InfiniteLine`、`mkPen`、`setData`、`addItem`、`setXRange`、`enableAutoRange`、`listDataItems`。
- 更新 `modules/build.py`、`modules/guifuncs.py`、`modules/utils.py` 和 `modules/addtab.py`，改为导入 VisPy 兼容层。
- 更新 `gui/FRHEED.ui` 和 `UiMainApp_ui.py`，并确认 `FRHEED_ui.py` 已经能将提升控件解析到 `modules.fastplot_compat.PlotWidget`。
- `requirements.txt` 中移除 `pyqtgraph==0.14.0`，新增 `vispy==0.16.1`。

验证：

- 已在 `FRHEED` conda 环境安装 VisPy。
- 兼容层 smoke test 成功创建 plot、line 和 vertical marker。
- 主入口、生成 UI 文件和相关模块 `py_compile` 通过。
- `FRHEED.py` 短启动测试通过，确认 VisPy 图表控件能完成初始化。

注意：

- 鼠标坐标显示和双竖线手动频率计算通过兼容层保留。
- 竖线拖动接口已保留，但当前 VisPy 实现还没有做交互式拖动移动。

## VisPy 图表布局修复

根据界面测试中 LiveData 和 FFT 图表周围空白过多的问题，继续调整 VisPy 图表兼容层：

- 移除内部 VisPy `AxisWidget` grid，改由 Qt 外层布局管理画布和轴标题。
- VisPy `SceneCanvas` 现在会直接填满可用图表区域。
- 新增轻量 Qt 自绘 x 轴控件，用于显示 x 轴刻度数值和 x 轴名称/单位。
- 新增旋转的 Qt y 轴标题控件，并移除两个图表的 y 轴数值。
- LiveData 轴标签：`Time (s)` 和 `Intensity (Counts/Pixel)`。
- FFT 轴标签：`Frequency (Hz)` 和 `FFT Amplitude (a.u.)`。
- 用户缩放或平移图表时，新的数据刷新不会再重置当前相机视图。

验证：

- 完整 UI 尺寸探针确认 LiveData 和 FFT canvas 基本填满父级 plot widget。
- 相机保持测试确认用户活动缩放区域不会被后续 `setData(...)` 打断。
- `py_compile` 和 `FRHEED.py` 启动测试通过。

## VisPy 图表控制条与底部布局修复

日期：2026-05-11

在替换为 VisPy 图表后，对界面做了进一步整理：

- 将原先放在顶部工具栏的自动缩放按钮移除。
- 把 LiveData 和 FFT 的自动缩放按钮移动到各自的控制行里，放在 `Show Plot` 附近。
- 新按钮统一使用 `update plot` 图标。
- 让 `resetPlotAutoRange(...)` 支持传入指定图表，这样 LiveData 和 FFT 可以分别重置自动缩放，但自动缩放本身的行为保持不变。
- 放宽底部图表区域的伸缩策略，让 Annotation、Camera Settings 和 FFT 这一整块区域更自然地扩展，减少不必要的滚动条。

目的：

- 保持原有自动缩放逻辑不变，只调整控件位置，让操作入口更顺手。
- 改善 VisPy 布局调整后的底部面板伸缩表现。

涉及文件：

- `modules/build.py`
- `modules/guifuncs.py`

## 分析进程模型简化

日期：2026-05-11

根据实际观察，性能瓶颈并不在每个 ROI 的强度计算本身，因此撤回复杂的多 worker / 每 ROI 进程设计：

- LiveData 从 worker 池简化为单个 `FRHEEDLiveDataProcess`。
- FFT 从 worker 池简化为单个 `FRHEEDFFTProcess`。
- 移除“每个 ROI 一个进程”的旧路径，以及后续按任务数量动态创建 worker 的路径。
- LiveData 仍然保留共享内存环形缓冲区，但每帧会把所有活跃 ROI 任务一次性发给单个 LiveData 分析进程。
- FFT 会把所有活跃颜色曲线作为同一个 job 发给单个 FFT 分析进程，不再按颜色曲线拆成多个 worker 任务。
- 移除 LiveData 和 FFT 页的 `Max Processes` UI，因为 worker 数量不再需要用户配置。
- 移除 `modules/build.py` 和 `modules/guifuncs.py` 中相关的最大进程数状态、同步逻辑和重启 worker 池逻辑。

目的：

- 继续把计算密集型分析工作从 UI 主进程中移出去。
- 避免多进程池调度开销，因为它没有改善当前测得的主要瓶颈。
- 让运行时架构回到更容易理解和维护的三进程模型：主进程、LiveData 分析进程、FFT 分析进程。

涉及文件：

- `modules/mp_analysis.py`
- `modules/guifuncs.py`
- `modules/build.py`

验证：

- Python 3.14 环境下对 `FRHEED.py`、`modules/build.py`、`modules/guifuncs.py`、`modules/mp_analysis.py` 执行 `py_compile` 通过。
- LiveData loop 烟测确认：单个队列帧可以从共享内存中一次性返回多个 ROI 的计算结果。
- FFT 烟测确认：简化 worker 池后，`_calculate_fft(...)` 仍能正常返回频率和 PSD 数组。

## FFT 单进程显示修复

日期：2026-05-11

修复将 FFT 从 worker 池简化为单进程后引入的显示回归：

- 连续 FFT 刷新会比单个 FFT 进程完成计算更快地提交新 job。
- `fft_latest_job_id` 会在旧结果返回前继续前进，导致 `drainFFTResults(...)` 把有效结果误判为过期并跳过绘制。
- 新增 `fft_job_pending` / `fft_pending_job_id` 状态，保证同一时间只有一个 FFT job 正在处理。
- FFT job ID 只在任务成功入队后递增。
- `drainFFTResults(...)` 收到匹配结果后解除 pending 状态，并更新 FFT 图线数据。
- `fft_loop(...)` 即使遇到无有效结果的 job 也会返回空结果包，避免 pending 状态永久卡住。
- 将 FFT 调度放回 Qt 主线程：`startFFTTimer(...)` 现在直接调用 `scheduleFFT(...)`，不再创建 `QThreadPool` worker。
- `FRHEED.fft_thread()` 现在只是 `guifuncs.scheduleFFT(...)` 的薄包装，因此旧调用路径也不会再从后台线程触碰 FFT 定时器和图表状态。
- FFT 图表从空状态第一次收到有效数据时，会自动恢复 auto-range，避免有效图线被旧的相机范围隐藏。

验证：

- Python 3.14 `py_compile` 通过。
- FFT worker 到显示路径烟测确认：频率/PSD 结果会写入 FFT 图线并触发 plot update。
- FFT 入队烟测确认：pending 未解除前，下一次定时刷新不会重复塞入新 job。
- VisPy FFT 图表烟测确认：`setFFTLineData(...)` 会让图线可见，并为新的 FFT 数据更新 x/y 范围。

## 摄像头来源切换修复

日期：2026-05-11

修复当前使用 Basler 相机时无法切回 USB Camera 的问题：

- 来源选择窗口在 Basler 相机仍被 FRHEED 打开时，不再立即探测 USB。
- 当前为 Basler 时，USB 按钮保持可用，USB 探测延迟到用户真正点击 USB 后再执行。
- 选择 USB 时会先短暂停止 live stream，释放 Basler，相机引用清空后再尝试打开 USB。
- 从 USB 切回 Basler 时也使用同样的“先停流再释放当前相机”的流程。
- 移除了按钮上重复绑定的断开连接回调，避免重复释放另一类相机。
- Basler 断开连接时，如果没有待释放的 grab result，也会优雅跳过，不再影响关闭流程。

目的：

- 避免 Basler 被当前程序占用时，USB 预探测失败并直接禁用 USB 按钮，导致用户无法切换回 USB Camera。

验证：

- Python 3.14 `py_compile` 通过。
- 来源选择窗口烟测确认：当前为 Basler 时，打开窗口不会调用 `USB().connectCam()`，且 USB 按钮保持可点击。

## HikRobot 海康威视相机支持

日期：2026-05-11

基于 `DIYer22/hik_camera` 库增加可选的 HikRobot 相机支持：

- 新增可选 `HikCamera` 导入，兼容 `from hik_camera import HikCamera` 和 `from hik_camera.hik_camera import HikCamera` 两种导入方式。
- 新增 `HikRobot` 相机适配类，实现 `connectCam()`、`stream()`、`select()`、`disconnect()`。
- 使用 `HikCamera.get_all_ips()` 枚举 HikRobot 相机。
- 将 `HikRobot` 加入自动连接顺序和 `camera_type` 处理。
- 来源选择窗口新增第三个按钮：`HikRobot Camera`。
- `robust_get_frame()` 返回的 HikRobot 图像会转为灰度图，再进入现有 FRHEED 图像处理流程。
- 程序关闭时会释放当前 HikRobot 相机。
- Camera Settings 状态栏增加 HikRobot 连接状态显示。
- `requirements.txt` 中将 `hik-camera==0.2.15` 作为可选依赖说明保留，而不是硬性安装项。

依赖说明：

- 当前 Python 3.14 Windows 环境中，完整执行 `pip install hik-camera==0.2.15` 会因为传递依赖 `pidng` 构建原生扩展而失败，需要 Microsoft C++ Build Tools。
- 使用 `--no-deps` 安装 `hik-camera==0.2.15` 和 `boxx==0.10.16`，再补齐 `boxx` 的 wheel 依赖后，包可以安装，但导入 `HikCamera` 时仍因未找到 HikRobot MVS 运行时 DLL `MvCameraControl.dll` 而失败。
- Windows 下需要补充的运行时环境变量：
	- `PATH` 需要包含 `C:\Program Files (x86)\Common Files\MVS\Runtime\Win64_x64`
	- `MVCAM_SDK_PATH` 需要指向 `C:\Program Files (x86)\MVS`
- 这两个变量设置后，在 FRHEED 的 conda 环境里 `ctypes.WinDLL(...)` 就能成功加载 `MvCameraControl.dll`。
- 因此当前实现将 HikRobot 支持作为可选能力：当库或 MVS runtime 不可用时，HikRobot 枚举结果为空，不影响 USB/Basler 路径。

验证：

- Python 3.14 `py_compile` 通过。
- Fake HikCamera 烟测确认连接、取帧、RGB 转灰度、释放流程正常。
- 来源选择窗口烟测确认：检测到 fake HikRobot 设备时，`HikRobot Camera` 按钮会启用。

参考：

- `https://github.com/DIYer22/hik_camera`

## FFT 工具栏图标稳定性修复

日期：2026-05-11

修复 FFT 工具栏按钮再次出现的图标状态问题：

- 新增 `updateFFTButtonIcon(...)`，根据 FFT 按钮当前的 checked/enabled 状态显式设置图标。
- `toggleFFT(...)` 会在 FFT 状态切换前后刷新图标。
- `updatePlots(...)` 在根据 LiveData 数据量启用/禁用 FFT 按钮后刷新图标。
- 在 `modules/build.py`、`gui/FRHEED.ui` 和 `UiMainApp_ui.py` 中补充 FFT 按钮的 `Disabled On` 图标状态。

目的：

- 不再只依赖 Qt 自动选择图标状态。
- 保证 FFT 按钮在启用、禁用、运行、暂停等状态下都能显示正确图标。

验证：

- Python 3.14 环境下对 `FRHEED.py`、`modules/build.py`、`modules/guifuncs.py`、`UiMainApp_ui.py` 执行 `py_compile` 通过。
- 最小 Qt 烟测确认 FFT 按钮在 disabled/off、enabled/off、enabled/on、disabled/on 四种状态下 pixmap 均非空。

## Loguru 序列化安全日志修复（相机路径）

日期：2026-05-11

修复异步 Loguru 处理器中因相机异常不可序列化而触发的二次日志崩溃：

- 将 `modules/cameras.py` 中相机相关路径的 `logger.opt(exception=True)` 替换为安全字符串日志（`{异常类型}: {异常消息}`）。
- 覆盖 Basler 的失败路径（`connectCam`、`stream`、`disconnect` 及相关 helper 检查），避免直接序列化 `_genicam.RuntimeException` 对象。
- 同步处理 USB 与 HikRobot 失败路径，统一为可序列化日志模式。

根因：

- `modules/logging_utils.py` 中 Loguru 使用了 `enqueue=True`，日志记录会经过 multiprocessing 队列。
- `pypylon` 抛出的 `_genicam.RuntimeException` 在该上下文中不可稳定 pickling，导致 Loguru 在写异常日志时触发 `PicklingError`。

验证：

- 在 FRHEED 环境执行 `python -c "from modules.cameras import Basler, list_hikrobot_devices; Basler().connectCam(); print('hik_devices', list_hikrobot_devices()); print('ok')"`。
- 结果为 Basler 无设备警告正常输出，且不再出现 Loguru Handler 序列化错误。

## Nuitka 打包速度优化

日期：2026-05-12

优化 `scripts/package_nuitka_py313.ps1`，让 Nuitka 打包更快且更稳定：

- 将 C 后端默认并行数从全部逻辑 CPU 改为 `min(cpu_count, 12)`。
- 新增 `-Jobs` 参数，可按机器实际情况调整并行数，例如 `-Jobs 8`、`-Jobs 12`、`-Jobs 16`。
- 移除过宽的 `--include-package=vispy`，保留显式 VisPy Qt 后端和数据文件包含，让 Nuitka 只跟踪实际 import 到的 VisPy 模块。
- 新增 `--nofollow-import-to`，排除 tests、examples 和未使用的 Matplotlib 后端。
- 新增 pytest、unittest、IPython、dask、numba、setuptools 的 no-include 规则。
- 新增 tests/examples 数据文件排除规则。
- 新增 `-ShowScons`、`-UseClang`、`-LowMemory`、`-DryRun` 可选开关。

目的：

- 避免 `--jobs=32` 在大型 PyQt6/VisPy/SciPy/pypylon standalone 构建中造成内存和磁盘争抢。
- 减少生成和编译的 C 文件数量，避免编译部署时不需要的测试/示例模块。
- 需要定位最后阶段卡顿时，可使用 `-ShowScons` 查看 SCons 后端正在编译或链接的命令。

验证：

- 已运行 `scripts/package_nuitka_py313.ps1 -DryRun`，确认优化后的 Nuitka 命令可以正确展开。

后续修复：

- 移除 `mpl_toolkits` nofollow 规则，因为该模块由 Nuitka 的 Matplotlib 插件接管判断，用户命令强制覆盖时会触发 conflict。
- 增加打包锁和已有进程检测，避免同时启动多个 FRHEED Nuitka 打包任务，在 99.9% 后端阶段互相抢占 CPU/RAM。
- 将 frozen 模式的 UI 加载改为直接读取已打包的 `gui/FRHEED.ui`，并移除 `--include-module=FRHEED_ui`，避免编译 22 MB 的生成文件 `module.FRHEED_ui.c`，该文件正是 99.9% Zig 阶段的主要耗时点。
- 已停止仍在使用旧命令 `--jobs=32 --include-module=FRHEED_ui` 的长时间 Nuitka/Zig 打包进程。
- 重新运行 `-DryRun`，确认当前有效打包命令使用 `--jobs=12`，且不再包含 `FRHEED_ui`。
- 收紧重复打包进程检测，仅识别实际参与构建的 `python.exe`、`pythonw.exe` 和 `zig.exe`，避免外层 PowerShell 包装命令造成误报。
- 移除 `--nofollow-import-to=*.testing` 规则，因为它会排除 `numpy.testing`，而打包后的 SciPy/NumPy 启动路径可能会访问该模块。
- 将 conda 环境中的 `expat.dll` 和 `libexpat.dll` 加入 Nuitka 数据文件列表，确保 PyQt6 `uic.loadUiType(...)` 解析已打包 `.ui` 文件时 `pyexpat.pyd` 能正常加载。
- 已将这两个 DLL 复制到现有 `FRHEED.dist` 中做即时验证。
- 对已构建的 `FRHEED.exe` 做冒烟测试，程序已能越过启动阶段并进入正常的无相机 GUI 路径，不再出现 expat traceback。


## 预分配 NumPy 数组内存池优化 (LiveData 与 FFT 性能瓶颈)

日期：2026-05-13

- 问题：
  - 长时间运行数小时后，随着数据点达到数百万级，图表刷新和 FFT 准备会变得极为卡顿。
  - 根本原因是 self.shapes[col]['time'] 和 data 使用了 Python 原生的 list，每帧 list.append(...) 会导致碎片化的内存分配。
  - 传递给 VisPy 图表库时，每帧都需要调用 
p.asarray(...) 将百万级 Python 列表强转为 C 连续内存的 NumPy 数组，转换开销极大（时间复杂度 O(N)），导致主线程长时运行被严重阻塞。

- 修复/优化：
  - 新增 FloatArrayBuffer 类（在 modules/utils.py 中），实现预分配内存池（
p.empty）。
  - 当缓冲区满时才进行容量翻倍扩容，极大降低内存重分配频率。
  - 实现 __array__ 魔法方法，使得 VisPy 和底层调用 
p.asarray(...) 时为零拷贝（Zero-copy）的 \(1)\$ 常数时间开销。
  - 将 modules/build.py 中的 'time': [] 和 'data': [] 初始化替换为 utils.FloatArrayBuffer()。
  - 修改 modules/guifuncs.py，将赋空值 = [] 替换为 .clear() 以复用已分配内存。
  - 对于 FFT 任务和多进程/多线程提取数据处，修改为 
p.array(..., copy=True)，消除直接传递 Python 列表的深拷贝与序列化开销。

- 目的：
  - 彻底消除经过长时间积累后 list-to-array 带来的 CPU 计算瓶颈。
  - 使得应用即使在连续运行数小时并具有海量历史数据点的情况下，图表的帧率与计算响应仍能保持恒定平滑。

- 涉及文件：
  - modules/utils.py
  - modules/build.py
  - modules/guifuncs.py
