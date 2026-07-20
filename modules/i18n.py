"""Runtime localization for the FRHEED desktop interface."""

from __future__ import annotations

from collections import OrderedDict
import re

from PyQt6 import QtCore, QtGui, QtWidgets


ENGLISH = "en_US"
SIMPLIFIED_CHINESE = "zh_CN"
TRADITIONAL_CHINESE = "zh_TW"
DEFAULT_LANGUAGE = ENGLISH

LANGUAGE_NAMES = OrderedDict((
    (ENGLISH, "English"),
    (SIMPLIFIED_CHINESE, "简体中文"),
    (TRADITIONAL_CHINESE, "繁體中文"),
))


# English source strings are stable translation keys. Keeping the catalog in
# Python avoids an external lrelease step in source and frozen builds.
_CATALOG: dict[str, tuple[str, str]] = {
    "&File": ("文件(&F)", "檔案(&F)"),
    "&Camera": ("相机(&C)", "相機(&C)"),
    "&View": ("查看(&V)", "檢視(&V)"),
    "&Language": ("语言(&L)", "語言(&L)"),
    "&Guide": ("引导(&G)", "導覽(&G)"),
    "Change Base Directory": ("更改基础目录", "變更基礎目錄"),
    "Open Base Directory": ("打开基础目录", "開啟基礎目錄"),
    "Open the configured FRHEED base directory": ("打开已配置的 FRHEED 基础目录", "開啟已設定的 FRHEED 基礎目錄"),
    "Open Screenshot/Recording Directory": ("打开截图/录制目录", "開啟截圖/錄製目錄"),
    "Open the active sample directory where screenshots and videos are saved": ("打开当前保存截图和视频的样品目录", "開啟目前儲存截圖和影片的樣品目錄"),
    "Unable to open directory": ("无法打开目录", "無法開啟目錄"),
    "The active screenshot and recording directory is not available.": ("当前截图和录制目录不可用。", "目前截圖和錄製目錄不可用。"),
    "Raw Sequence Recording": ("原始序列录制", "原始序列錄製"),
    "Start TIFF Raw Sequence": ("开始 TIFF 原始序列", "開始 TIFF 原始序列"),
    "Start NPY Raw Sequence": ("开始 NPY 原始序列", "開始 NPY 原始序列"),
    "Stop Raw Sequence": ("停止原始序列", "停止原始序列"),
    "System Notifications": ("系统通知", "系統通知"),
    "Send Test Notification": ("发送测试通知", "傳送測試通知"),
    "Show FRHEED": ("显示 FRHEED", "顯示 FRHEED"),
    "Test notification": ("测试通知", "測試通知"),
    "FRHEED system notifications are working.": ("FRHEED 系统通知工作正常。", "FRHEED 系統通知運作正常。"),
    "System notifications unavailable": ("系统通知不可用", "系統通知不可用"),
    "Enable system notifications and check the operating system notification settings.": ("请启用系统通知，并检查操作系统的通知设置。", "請啟用系統通知，並檢查作業系統的通知設定。"),
    "FRHEED is using in-app notifications instead.": ("FRHEED 正在改用界面内通知。", "FRHEED 正在改用介面內通知。"),
    "Enable system notifications": ("启用系统通知", "啟用系統通知"),
    "FRHEED uses system notifications for capture, analysis, and camera status updates.": ("FRHEED 使用系统通知提示截图、分析和相机状态更新。", "FRHEED 使用系統通知提示截圖、分析和相機狀態更新。"),
    "FRHEED encountered {count} errors": ("FRHEED 发生 {count} 个错误", "FRHEED 發生 {count} 個錯誤"),
    "Open Live Logs for details.": ("打开实时日志查看详情。", "開啟即時日誌查看詳情。"),
    "Exit": ("退出", "結束"),
    "Change Source": ("切换相机来源", "切換相機來源"),
    "Simulate RHEED": ("模拟 RHEED", "模擬 RHEED"),
    "Capture": ("截图", "擷取影像"),
    "Record": ("录制", "錄製"),
    "Stop": ("停止", "停止"),
    "Frame saved": ("当前帧已保存", "目前影格已儲存"),
    "Video recording started": ("视频录制已开始", "影片錄製已開始"),
    "Video recording stopped": ("视频录制已停止", "影片錄製已停止"),
    "ROI plot started": ("ROI 曲线绘制已开始", "ROI 曲線繪製已開始"),
    "ROI plot stopped": ("ROI 曲线绘制已停止", "ROI 曲線繪製已停止"),
    "ROI intensity data collection and plotting are running.": ("ROI 强度数据采集与曲线绘制正在运行。", "ROI 強度資料擷取與曲線繪製正在執行。"),
    "ROI intensity data collection and plotting have stopped.": ("ROI 强度数据采集与曲线绘制已停止。", "ROI 強度資料擷取與曲線繪製已停止。"),
    "FFT started": ("FFT 绘制已开始", "FFT 繪製已開始"),
    "FFT stopped": ("FFT 绘制已停止", "FFT 繪製已停止"),
    "The live FFT spectrum is running.": ("实时 FFT 频谱正在绘制。", "即時 FFT 頻譜正在繪製。"),
    "The live FFT spectrum has stopped.": ("实时 FFT 频谱绘制已停止。", "即時 FFT 頻譜繪製已停止。"),
    "ROI editing locked": ("ROI 编辑已锁定", "ROI 編輯已鎖定"),
    "Stop ROI Plot and FFT before adding or adjusting ROI frames.": ("请先停止 ROI 曲线和 FFT，再新增或调整 ROI 框。", "請先停止 ROI 曲線和 FFT，再新增或調整 ROI 框。"),
    "Replot": ("重新绘图", "重新繪圖"),
    "Add Rectangle": ("添加矩形", "新增矩形"),
    "Colormap": ("色图", "色彩映射"),
    "CAMERA": ("相机", "相機"),
    "Live viewport": ("实时画面", "即時畫面"),
    "SIGNAL": ("信号", "訊號"),
    "ROI intensity": ("ROI 强度", "ROI 強度"),
    "TOOLS": ("工具", "工具"),
    "Experiment controls": ("实验控制", "實驗控制"),
    "SPECTRUM": ("频谱", "頻譜"),
    "Frequency domain": ("频域分析", "頻域分析"),
    "LiveData": ("实时数据", "即時資料"),
    "OldData": ("历史数据", "歷史資料"),
    "No historical ROI data yet. Start and stop ROI Plot to create a snapshot.": ("暂无历史 ROI 数据。启动并停止 ROI 曲线后会在此保存快照。", "暫無歷史 ROI 資料。啟動並停止 ROI 曲線後會在此儲存快照。"),
    "Data {number:02d}": ("数据 {number:02d}", "資料 {number:02d}"),
    "Peaks:": ("峰数：", "峰數："),
    "Peaks": ("峰数", "峰數"),
    "How peak count works": ("峰数如何使用", "峰數如何使用"),
    "Click the live ROI plot twice to place two guide lines. Peak count is the number of oscillation periods between them; frequency = peak count / time interval. Shift-click the plot to clear the guide lines.": ("在实时 ROI 曲线上点击两次以放置两条参考线。峰数表示两条线之间包含的振荡周期数；频率 = 峰数 ÷ 时间间隔。按住 Shift 点击图表可清除参考线。", "在即時 ROI 曲線上點擊兩次以放置兩條參考線。峰數表示兩條線之間包含的振盪週期數；頻率 = 峰數 ÷ 時間間隔。按住 Shift 點擊圖表可清除參考線。"),
    "Live ROI intensity": ("实时 ROI 强度", "即時 ROI 強度"),
    "Period": ("周期", "週期"),
    "Dominant oscillation": ("主振荡频率", "主振盪頻率"),
    "Frequency spectrum": ("频率谱", "頻率譜"),
    "Annotate": ("标注", "標註"),
    "Anno": ("标注", "標註"),
    "Image Settings": ("图像设置", "影像設定"),
    "Setup": ("设置", "設定"),
    "Color": ("色图", "色彩"),
    "Timer": ("计时器", "計時器"),
    "Notes": ("备注", "備註"),
    "Simulation": ("模拟", "模擬"),
    "Sim": ("模拟", "模擬"),
    "Guide": ("引导", "導覽"),
    "Getting Started": ("开始使用", "開始使用"),
    "Learn the core analysis workflow in a short guided practice. Your workspace is restored when the tour ends.": ("通过简短的交互引导学习核心分析流程。引导结束时会恢复原工作状态。", "透過簡短的互動導覽學習核心分析流程。導覽結束時會復原原工作狀態。"),
    "Guided tour": ("使用引导", "使用導覽"),
    "Ready to start": ("可以开始", "可以開始"),
    "Tour in progress": ("引导进行中", "導覽進行中"),
    "Tour viewed": ("已查看引导", "已查看導覽"),
    "Simulation RHEED  ·  ROI frames  ·  Live ROI plot  ·  FFT  ·  X/Y axis zoom  ·  Camera parameters": ("模拟 RHEED  ·  ROI 框  ·  实时 ROI 曲线  ·  FFT  ·  X/Y 轴缩放  ·  相机参数", "模擬 RHEED  ·  ROI 框  ·  即時 ROI 曲線  ·  FFT  ·  X/Y 軸縮放  ·  相機參數"),
    "You can move to the next step at any time or skip the tour and restart it here later.": ("您可随时进入下一步，也可跳过引导后再从此处重新开始。", "您可隨時進入下一步，也可略過導覽後再從此處重新開始。"),
    "Start Guided Tour": ("开始使用引导", "開始使用導覽"),
    "Skip Tour": ("跳过引导", "略過導覽"),
    "Back": ("上一步", "上一步"),
    "Next": ("下一步", "下一步"),
    "Finish": ("完成", "完成"),
    "Step {current} of {total}": ("第 {current} / {total} 步", "第 {current} / {total} 步"),
    "Welcome to FRHEED": ("欢迎使用 FRHEED", "歡迎使用 FRHEED"),
    "This short tour introduces the core analysis workflow. You can use Next at any time, or skip and restart the tour later from the Guide menu.": ("这个简短引导将介绍核心分析流程。您可随时点击“下一步”，或跳过后再从顶部“引导”菜单重新开始。", "這個簡短導覽將介紹核心分析流程。您可隨時點擊「下一步」，或略過後再從頂部「導覽」選單重新開始。"),
    "Start with Simulation RHEED": ("从模拟 RHEED 开始", "從模擬 RHEED 開始"),
    "Enable the synthetic RHEED source so you can practice without occupying an industrial camera. The previous simulation state will be restored when the tour ends.": ("启用合成 RHEED 画面，即可在不占用工业相机的情况下练习。引导结束时会恢复原模拟状态。", "啟用合成 RHEED 畫面，即可在不佔用工業相機的情況下練習。導覽結束時會復原原模擬狀態。"),
    "Draw an ROI frame": ("绘制 ROI 框", "繪製 ROI 框"),
    "Drag on the camera viewport to create a rectangle around an intensity feature. ROI coordinates are stored in the original camera frame, so preview resizing does not move the analysis region.": ("在相机预览区拖动，在目标亮度特征周围创建矩形。ROI 坐标保存于原始相机帧中，因此缩放预览不会移动分析区域。", "在相機預覽區拖曳，在目標亮度特徵周圍建立矩形。ROI 座標儲存於原始相機影格中，因此縮放預覽不會移動分析區域。"),
    "Plot ROI intensity": ("绘制 ROI 强度曲线", "繪製 ROI 強度曲線"),
    "Select ROI Plot to collect and display intensity from the current ROI. Select it again to stop. ROI editing remains locked while ROI Plot or FFT is active.": ("点击“ROI 曲线”以采集并显示当前 ROI 的强度，再次点击即可停止。ROI 曲线或 FFT 运行时，ROI 编辑会保持锁定。", "點擊「ROI 曲線」以擷取並顯示目前 ROI 的強度，再次點擊即可停止。ROI 曲線或 FFT 執行時，ROI 編輯會保持鎖定。"),
    "Open the live FFT spectrum": ("打开实时 FFT 频谱", "開啟即時 FFT 頻譜"),
    "FFT becomes available after ROI Plot has collected data. Select FFT to display the dominant frequency spectrum, and select it again to stop.": ("ROI 曲线采集到数据后 FFT 即可使用。点击 FFT 显示主频频谱，再次点击即可停止。", "ROI 曲線擷取到資料後 FFT 即可使用。點擊 FFT 顯示主頻頻譜，再次點擊即可停止。"),
    "Adjust the X axis": ("调整 X 轴", "調整 X 軸"),
    "Drag the horizontal axis to zoom only X. Double-click the axis to restore its automatic range. Shift+Wheel is the matching shortcut.": ("拖动横轴可仅缩放 X 轴，双击横轴可恢复自动范围，Shift+滚轮是对应的快捷操作。", "拖曳橫軸可僅縮放 X 軸，雙擊橫軸可復原自動範圍，Shift+滾輪是對應的快捷操作。"),
    "Adjust the Y axis": ("调整 Y 轴", "調整 Y 軸"),
    "Drag the vertical axis to zoom only Y. Double-click to restore its automatic range. Option/Alt+Wheel does the same, and both gestures also work on FFT.": ("拖动纵轴可仅缩放 Y 轴，双击可恢复自动范围。Option/Alt+滚轮效果相同，这些操作也适用于 FFT。", "拖曳縱軸可僅縮放 Y 軸，雙擊可復原自動範圍。Option/Alt+滾輪效果相同，這些操作也適用於 FFT。"),
    "Adjust camera parameters": ("调整相机参数", "調整相機參數"),
    "Image Settings exposes the parameters supported by the connected camera. Exposure, Gain, Gamma and Black Level are applied immediately; values changed during this tour are restored afterwards.": ("“图像设置”会显示已连接相机支持的参数。曝光、增益、伽马和黑电平会立即生效；本次引导中改变的值会在结束后恢复。", "「影像設定」會顯示已連線相機支援的參數。曝光、增益、Gamma 和黑階會立即生效；本次導覽中變更的值會在結束後復原。"),
    "Core workflow complete": ("核心流程已完成", "核心流程已完成"),
    "You can now enable Simulation, draw source-stable ROI frames, plot intensity and FFT data, adjust either plot axis, and tune available camera parameters. Finish restores your previous workspace.": ("您现在已了解如何启用模拟、绘制原图坐标稳定的 ROI、绘制强度与 FFT 数据、单独调整图表坐标轴，以及修改可用相机参数。点击完成后将恢复原工作状态。", "您現在已了解如何啟用模擬、繪製原圖座標穩定的 ROI、繪製強度與 FFT 資料、單獨調整圖表座標軸，以及修改可用相機參數。點擊完成後將復原原工作狀態。"),
    "No preview frame is available yet. Enable Simulation RHEED or connect a camera before drawing an ROI.": ("当前还没有预览帧。请先启用模拟 RHEED 或连接相机，再绘制 ROI。", "目前尚無預覽影格。請先啟用模擬 RHEED 或連接相機，再繪製 ROI。"),
    "FFT is waiting for ROI Plot data; you may continue and return later.": ("FFT 正在等待 ROI 曲线数据；您可先继续，稍后再返回。", "FFT 正在等待 ROI 曲線資料；您可先繼續，稍後再返回。"),
    "The current camera exposes no adjustable parameters here. This step remains informational.": ("当前相机没有在此提供可调参数，本步仅作说明。", "目前相機沒有在此提供可調參數，本步僅作說明。"),
    "Use Next when you are ready.": ("准备好后点击“下一步”。", "準備好後點擊「下一步」。"),
    "Action completed. Continue when ready.": ("操作已完成，准备好后继续。", "操作已完成，準備好後繼續。"),
    "No adjustable setting is available for this camera.": ("当前相机没有可调设置。", "目前相機沒有可調設定。"),
    "Try the highlighted action, or continue without changing anything.": ("尝试执行高亮操作，或不做修改直接继续。", "嘗試執行高亮操作，或不做變更直接繼續。"),
    "Guided tour unavailable": ("暂无法开始引导", "暫時無法開始導覽"),
    "Stop recording, ROI Plot and FFT before starting the guided tour.": ("请先停止录制、ROI 曲线和 FFT，再开始使用引导。", "請先停止錄製、ROI 曲線和 FFT，再開始使用導覽。"),
    "The camera changed during the tour; previous parameters were not restored.": ("引导期间相机已变更，因此未恢复原参数。", "導覽期間相機已變更，因此未復原原參數。"),
    "Guided tour ended with restore issues": ("引导已结束，但恢复时出现问题", "導覽已結束，但復原時發生問題"),
    "Some workspace values could not be restored. Check the application status before continuing.": ("部分工作状态无法恢复。继续前请检查软件状态。", "部分工作狀態無法復原。繼續前請檢查軟體狀態。"),
    "Guided tour completed": ("使用引导已完成", "使用導覽已完成"),
    "Guided tour skipped": ("已跳过使用引导", "已略過使用導覽"),
    "Your previous workspace has been restored. Restart the tour from the Guide menu at any time.": ("原工作状态已恢复。您可随时从顶部“引导”菜单重新开始。", "原工作狀態已復原。您可隨時從頂部「導覽」選單重新開始。"),
    "FFT": ("FFT", "FFT"),
    "Sample": ("样品", "樣品"),
    "Sample:": ("样品：", "樣品："),
    "Orientation": ("晶向", "晶向"),
    "Orientation:": ("晶向：", "晶向："),
    "Growth Layer": ("生长层", "生長層"),
    "Growth Layer:": ("生长层：", "生長層："),
    "Notes:": ("备注：", "備註："),
    "Sample:  {value}": ("样品：  {value}", "樣品：  {value}"),
    "Orientation:  {value}": ("晶向：  {value}", "晶向：  {value}"),
    "Growth Layer:  {value}": ("生长层：  {value}", "生長層：  {value}"),
    "Notes:  {value}": ("备注：  {value}", "備註：  {value}"),
    "Edit": ("编辑", "編輯"),
    "Preview": ("预览", "預覽"),
    "Not set": ("未填写", "未填寫"),
    "Good contrast ({ratio:.1f}:1)": ("对比度良好 ({ratio:.1f}:1)", "對比度良好 ({ratio:.1f}:1)"),
    "Low contrast ({ratio:.1f}:1)": ("对比度偏低 ({ratio:.1f}:1)", "對比度偏低 ({ratio:.1f}:1)"),
    "Background": ("背景", "背景"),
    "Text": ("文字", "文字"),
    "Image Processing": ("图像处理", "影像處理"),
    "Preview transformations do not change raw frame analysis.": ("预览变换不会改变原始帧分析。", "預覽變換不會改變原始影格分析。"),
    "Camera Parameters": ("相机参数", "相機參數"),
    "Available ranges come from the connected camera.": ("可用范围由当前相机决定。", "可用範圍由目前相機決定。"),
    "Defaults": ("默认参数", "預設參數"),
    "Use the current camera values when this camera type reconnects.": ("该类相机重新连接时使用当前参数。", "此類相機重新連接時使用目前參數。"),
    "Profiles": ("配置方案", "設定檔"),
    "Load a saved setup or replace it with the current values.": ("加载已保存的配置，或用当前参数覆盖。", "載入已儲存的設定，或用目前參數覆蓋。"),
    "Invert Image": ("反相图像", "反相影像"),
    "Un-Invert Image": ("取消图像反相", "取消影像反相"),
    "Set Background": ("设置背景", "設定背景"),
    "Background Set": ("已设置背景", "已設定背景"),
    "Clear Background": ("清除背景", "清除背景"),
    "No Background Set": ("未设置背景", "未設定背景"),
    "Exposure": ("曝光时间", "曝光時間"),
    "Gain": ("增益", "增益"),
    "Gamma": ("伽马", "Gamma"),
    "Black Level": ("黑电平", "黑階"),
    "Set Default Conditions": ("设为默认参数", "設為預設參數"),
    "Profile": ("配置", "設定檔"),
    "Name": ("名称", "名稱"),
    "Profile 1": ("配置 1", "設定檔 1"),
    "Profile 2": ("配置 2", "設定檔 2"),
    "Profile 3": ("配置 3", "設定檔 3"),
    "Load": ("加载", "載入"),
    "Save": ("保存", "儲存"),
    "Gray": ("灰度", "灰階"),
    "Green": ("绿色", "綠色"),
    "Hot": ("热力", "熱度"),
    "Seismic": ("红蓝", "紅藍"),
    "Stern": ("星光", "星光"),
    "Ocean": ("海洋", "海洋"),
    "Earth": ("大地", "大地"),
    "Terrain": ("地形", "地形"),
    "Spectral": ("光谱", "光譜"),
    "Helix": ("螺旋", "螺旋"),
    "Select {name} colormap": ("选择 {name} 色图", "選擇 {name} 色彩映射"),
    "Stopwatch": ("秒表", "碼表"),
    "Start": ("开始", "開始"),
    "Pause": ("暂停", "暫停"),
    "Resume": ("继续", "繼續"),
    "Reset": ("重置", "重設"),
    "Hours": ("小时", "小時"),
    "Minutes": ("分钟", "分鐘"),
    "Seconds": ("秒", "秒"),
    "Time's Up": ("时间到", "時間到"),
    "Record experiment notes here...": ("在此记录实验备注…", "在此記錄實驗備註…"),
    "Clear": ("清空", "清除"),
    "Save Notes": ("保存备注", "儲存備註"),
    "Experiment Notes": ("实验备注", "實驗備註"),
    "Simulation Control": ("模拟控制", "模擬控制"),
    "Use the synthetic RHEED source without changing analysis tools.": ("使用合成 RHEED 信号源，分析工具保持不变。", "使用合成 RHEED 訊號源，分析工具保持不變。"),
    "Oscillation Parameters": ("振荡参数", "振盪參數"),
    "Enable synthetic spacing or intensity oscillations independently.": ("可独立启用间距或强度振荡。", "可獨立啟用間距或強度振盪。"),
    "Spot Spacing Oscillation": ("斑点间距振荡", "斑點間距振盪"),
    "Spot Intensity Oscillation": ("斑点强度振荡", "斑點強度振盪"),
    "Frequency": ("频率", "頻率"),
    "Performance Test": ("性能测试", "效能測試"),
    "Accelerate simulated oscillations and virtual elapsed time.": ("加速模拟振荡和虚拟经过时间。", "加速模擬振盪和虛擬經過時間。"),
    "Enable RHEED Simulation": ("启用 RHEED 模拟", "啟用 RHEED 模擬"),
    "Disable RHEED Simulation": ("停用 RHEED 模拟", "停用 RHEED 模擬"),
    "Open RHEED Shutter": ("打开 RHEED 快门", "開啟 RHEED 快門"),
    "Close RHEED Shutter": ("关闭 RHEED 快门", "關閉 RHEED 快門"),
    "Spot Spacing Oscillation Frequency": ("斑点间距振荡频率", "斑點間距振盪頻率"),
    "Spot Intensity Oscillation Frequency": ("斑点强度振荡频率", "斑點強度振盪頻率"),
    "Random Variance": ("随机波动", "隨機波動"),
    "Performance Test Mode": ("性能测试模式", "效能測試模式"),
    "Frequency Multiplier: ": ("频率倍数：", "頻率倍數："),
    "Virtual Time Speed: ": ("虚拟时间速度：", "虛擬時間速度："),
    "Multiply simulated oscillation frequencies and plotted time for performance testing.": ("倍增模拟振荡频率和绘图时间，用于性能测试。", "倍增模擬振盪頻率和繪圖時間，用於效能測試。"),
    "Accelerate plotted time during simulation performance testing.": ("在模拟性能测试中加速绘图时间。", "在模擬效能測試中加速繪圖時間。"),
    "Change active user": ("更改当前用户", "變更目前使用者"),
    "Change sample": ("更改样品", "變更樣品"),
    "Open data folder": ("打开数据目录", "開啟資料目錄"),
    "Data directory": ("数据目录", "資料目錄"),
    "Autoscale": ("自动缩放", "自動縮放"),
    "Auto": ("自动", "自動"),
    "Fit": ("适配", "適配"),
    "Auto Scale": ("自动缩放", "自動縮放"),
    "Pan Image": ("平移画面", "平移畫面"),
    "Pan": ("平移", "平移"),
    "ROI Frames": ("ROI 框", "ROI 框"),
    "ROI Box": ("ROI 框", "ROI 框"),
    "ROIs": ("ROI 框", "ROI 框"),
    "Show ROI Boxes": ("显示 ROI 框", "顯示 ROI 框"),
    "Show ROI": ("显示 ROI", "顯示 ROI"),
    "Move": ("移动", "移動"),
    "Move ROI Boxes": ("移动 ROI 框", "移動 ROI 框"),
    "Move ROI": ("移动 ROI", "移動 ROI"),
    "ROI Color": ("ROI 颜色", "ROI 顏色"),
    "Colour": ("颜色", "顏色"),
    "Draw ROI Box": ("绘制 ROI 框", "繪製 ROI 框"),
    "Draw ROI": ("绘制 ROI", "繪製 ROI"),
    "Draw": ("绘制", "繪製"),
    "Save Frame": ("保存当前帧", "儲存目前畫面"),
    "Record Video": ("录制视频", "錄製影片"),
    "ROI Plot": ("ROI 曲线", "ROI 曲線"),
    "Automatically fit the camera image to the preview area": ("自动使相机画面适应预览区域", "自動使相機畫面符合預覽區域"),
    "Enable the pointer tool, then drag the enlarged camera image to pan it": ("启用鼠标指针工具后，左键拖动放大后的相机画面", "啟用滑鼠指標工具後，按住左鍵拖曳放大後的相機畫面"),
    "Camera view and ROI controls: wheel over the image to zoom at the pointer. Enable Pan Image to drag the enlarged image. Disable it to draw or edit ROI boxes.": ("相机画面与 ROI 控制：在画面上滚动滚轮可围绕指针缩放。启用“平移画面”后可拖动画面；关闭后可绘制或编辑 ROI 框。", "相機畫面與 ROI 控制：在畫面上滾動滾輪可圍繞指標縮放。啟用「平移畫面」後可拖曳畫面；關閉後可繪製或編輯 ROI 框。"),
    "Show or hide ROI frames on the camera preview": ("显示或隐藏相机预览中的 ROI 框", "顯示或隱藏相機預覽中的 ROI 框"),
    "Enable moving existing ROI frames": ("启用已有 ROI 框的移动操作", "啟用已有 ROI 框的移動操作"),
    "Cycle the active ROI drawing color": ("切换当前绘制 ROI 使用的颜色", "切換目前繪製 ROI 使用的顏色"),
    "Save the current camera frame to the active sample directory": ("将当前相机画面保存到活动样品目录", "將目前相機畫面儲存到活動樣品目錄"),
    "Start or stop video recording in the active sample directory": ("开始或停止向活动样品目录录制视频", "開始或停止向活動樣品目錄錄製影片"),
    "Stop video recording and finish the current video file": ("停止录制并完成当前视频文件", "停止錄製並完成目前影片檔案"),
    "Start or stop plotting intensity from the selected ROI frames": ("开始或停止绘制所选 ROI 框的强度曲线", "開始或停止繪製所選 ROI 框的強度曲線"),
    "Start or stop the live FFT spectrum": ("开始或停止实时 FFT 频谱", "開始或停止即時 FFT 頻譜"),
    "Fit the camera image to the preview area": ("使相机画面适应预览区域", "使相機畫面符合預覽區域"),
    "Fit camera image to preview": ("使相机画面适应预览区域", "使相機畫面符合預覽區域"),
    "Toggle ROI visibility": ("显示或隐藏 ROI", "顯示或隱藏 ROI"),
    "Move existing ROIs": ("移动现有 ROI", "移動現有 ROI"),
    "Cycle active ROI color": ("切换当前 ROI 颜色", "切換目前 ROI 顏色"),
    "Zoom": ("缩放", "縮放"),
    "Save the current frame": ("保存当前帧", "儲存目前影格"),
    "Plot selected regions": ("绘制选定区域数据", "繪製選定區域資料"),
    "Record video": ("录制视频", "錄製影片"),
    "Toggle FFT": ("显示或隐藏 FFT", "顯示或隱藏 FFT"),
    "Plot": ("绘图", "繪圖"),
    "Auto XY": ("XY 自动", "XY 自動"),
    "Auto X": ("X 自动", "X 自動"),
    "Auto Y": ("Y 自动", "Y 自動"),
    "Fit both plot axes": ("自动适应两个坐标轴", "自動符合兩個座標軸"),
    "Fit the X axis": ("自动适应 X 轴", "自動符合 X 軸"),
    "Fit the Y axis": ("自动适应 Y 轴", "自動符合 Y 軸"),
    "Toggle plot rendering without stopping data collection": ("切换绘图显示，但不中断数据采集", "切換繪圖顯示，但不中斷資料擷取"),
    "Toggle plot rendering": ("切换绘图显示", "切換繪圖顯示"),
    "Plot display options": ("绘图显示选项", "繪圖顯示選項"),
    "Wheel: zoom both axes. Shift+Wheel: zoom X only. Option/Alt+Wheel: zoom Y only. Drag an axis to zoom that axis; double-click an axis to auto-range it.": ("滚轮：缩放双轴；Shift+滚轮：仅缩放 X 轴；Alt/Option+滚轮：仅缩放 Y 轴。拖动坐标轴可单轴缩放，双击恢复自动范围。", "滾輪：縮放雙軸；Shift+滾輪：僅縮放 X 軸；Alt/Option+滾輪：僅縮放 Y 軸。拖曳座標軸可單軸縮放，雙擊恢復自動範圍。"),
    "Display limit": ("显示点数上限", "顯示點數上限"),
    "Off": ("关闭", "關閉"),
    "Drag an axis to zoom; double-click it to reset.": ("拖动坐标轴可缩放；双击可重置。", "拖曳座標軸可縮放；雙擊可重設。"),
    "Drag to zoom X axis; double-click to auto range": ("拖动缩放 X 轴；双击恢复自动范围", "拖曳縮放 X 軸；雙擊恢復自動範圍"),
    "Drag to zoom Y axis; double-click to auto range": ("拖动缩放 Y 轴；双击恢复自动范围", "拖曳縮放 Y 軸；雙擊恢復自動範圍"),
    "Time (s)": ("时间 (s)", "時間 (s)"),
    "Time ({unit})": ("时间 ({unit})", "時間 ({unit})"),
    "Intensity (Counts/Pixel)": ("强度（计数/像素）", "強度（計數/像素）"),
    "Frequency (Hz)": ("频率 (Hz)", "頻率 (Hz)"),
    "FFT Amplitude (a.u.)": ("FFT 幅值 (a.u.)", "FFT 振幅 (a.u.)"),
    "No camera detected": ("未检测到相机", "未偵測到相機"),
    "Capture FPS: {value}": ("采集 FPS：{value}", "擷取 FPS：{value}"),
    "Display FPS: {value}": ("显示 FPS：{value}", "顯示 FPS：{value}"),
    "Data FPS: {value}": ("数据 FPS：{value}", "資料 FPS：{value}"),
    "Video FPS: {value}": ("视频 FPS：{value}", "影片 FPS：{value}"),
    "Connected to USB camera": ("已连接通用 USB 相机", "已連接通用 USB 相機"),
    "Connected to Basler camera": ("已连接 Basler 相机", "已連接 Basler 相機"),
    "Connected to HikRobot PoE camera": ("已连接海康机器人 PoE 相机", "已連接海康機器人 PoE 相機"),
    "Connected to HikRobot USB camera": ("已连接海康机器人 USB 相机", "已連接海康機器人 USB 相機"),
    "Acquiring simulation frame": ("正在采集模拟画面", "正在擷取模擬畫面"),
    "Colormap: Gray": ("色图：灰度", "色彩映射：灰階"),
    "Camera stream paused": ("相机画面流已暂停", "相機畫面串流已暫停"),
    "Camera stream resumed": ("相机画面流已恢复", "相機畫面串流已恢復"),
    "The camera has been released for use by other applications.": ("相机已释放，可供其他应用程序使用。", "相機已釋放，可供其他應用程式使用。"),
    "The camera stream is connected to FRHEED again.": ("相机画面流已重新连接到 FRHEED。", "相機畫面串流已重新連接到 FRHEED。"),
    "Stop video recording before pausing the camera stream.": ("请先停止视频录制，再暂停相机画面流。", "請先停止影片錄製，再暫停相機畫面串流。"),
    "Stop raw sequence recording before pausing the camera stream.": ("请先停止原始序列录制，再暂停相机画面流。", "請先停止原始序列錄製，再暫停相機畫面串流。"),
    "No active camera stream to pause.": ("没有可暂停的相机画面流。", "沒有可暫停的相機畫面串流。"),
    "Failed to pause camera stream.": ("无法暂停相机画面流。", "無法暫停相機畫面串流。"),
    "Failed to resume {camera_type} stream.": ("无法恢复 {camera_type} 画面流。", "無法恢復 {camera_type} 畫面串流。"),
    "Reconnect the selected camera and resume live preview.": ("重新连接所选相机并恢复实时预览。", "重新連接所選相機並恢復即時預覽。"),
    "Stop the live stream and release the current camera for other software.": ("停止实时画面并释放相机，供其他软件使用。", "停止即時畫面並釋放相機，供其他軟體使用。"),
    "Release the camera for another application, or reconnect it to FRHEED.": ("释放相机供其他程序使用，或重新连接到 FRHEED。", "釋放相機供其他程式使用，或重新連接到 FRHEED。"),
    "Pause or resume camera stream": ("暂停或恢复相机画面流", "暫停或恢復相機畫面串流"),
    "Current colormap: Gray": ("当前色图：灰度", "目前色彩映射：灰階"),
    "Current colormap: {name}": ("当前色图：{name}", "目前色彩映射：{name}"),
    "Skipped preview frames: 0 ": ("跳过的预览帧：0 ", "略過的預覽影格：0 "),
    "Skipped preview frames: {count} ": ("跳过的预览帧：{count} ", "略過的預覽影格：{count} "),
    "FRHEED application version": ("FRHEED 应用版本", "FRHEED 應用程式版本"),
    "Live Application Logs": ("实时应用日志", "即時應用程式日誌"),
    "Open live application logs": ("打开实时应用日志", "開啟即時應用程式日誌"),
    "Open the real-time application log viewer": ("打开实时应用日志查看器", "開啟即時應用程式日誌檢視器"),
    "Logs": ("日志", "日誌"),
    "Logs ({count})": ("日志（{count}）", "日誌（{count}）"),
    "Runtime events from the camera, analysis pipeline, and user interface.": ("实时显示相机、分析管线和用户界面的运行事件。", "即時顯示相機、分析管線和使用者介面的執行事件。"),
    "All levels": ("全部级别", "全部層級"),
    "Info and above": ("信息及以上", "資訊及以上"),
    "Warnings and above": ("警告及以上", "警告及以上"),
    "Errors only": ("仅错误", "僅錯誤"),
    "Search logs": ("搜索日志", "搜尋日誌"),
    "Auto-scroll": ("自动滚动", "自動捲動"),
    "Clear View": ("清空视图", "清空檢視"),
    "Copy Visible": ("复制可见日志", "複製可見日誌"),
    "Open Log Folder": ("打开日志目录", "開啟日誌目錄"),
    "Showing {visible} of {total} entries · {errors} errors": ("显示 {visible}/{total} 条 · {errors} 个错误", "顯示 {visible}/{total} 筆 · {errors} 個錯誤"),
    "Application Error": ("应用程序错误", "應用程式錯誤"),
    "FRHEED encountered an error": ("FRHEED 遇到错误", "FRHEED 遇到錯誤"),
    "{count} error events in this alert": ("本次提醒包含 {count} 个错误事件", "本次提醒包含 {count} 個錯誤事件"),
    "View Live Logs": ("查看实时日志", "檢視即時日誌"),
    "Dismiss": ("关闭提醒", "關閉提醒"),
    "Show camera and display diagnostics": ("显示相机与画面诊断信息", "顯示相機與畫面診斷資訊"),
    "Camera and Display Diagnostics": ("相机与显示诊断", "相機與顯示診斷"),
    "Current acquisition, rendering, and display state.": ("当前采集、渲染与显示状态。", "目前擷取、渲染與顯示狀態。"),
    "Camera": ("相机", "相機"),
    "Serial number": ("序列号", "序號"),
    "Frame rates": ("帧率", "影格率"),
    "Preview buffer": ("预览缓冲区", "預覽緩衝區"),
    "Not available": ("暂无数据", "暫無資料"),
    "Copy Diagnostics": ("复制诊断信息", "複製診斷資訊"),
    "Close": ("关闭", "關閉"),
    "Capture FPS: camera frames received by FRHEED. Display FPS: preview refresh rate. Data FPS: ROI live-plot data update rate from capture frames. Video FPS: frames written to the recording file from capture frames. These are downstream rates, not guaranteed camera acquisition FPS.": ("采集 FPS：FRHEED 接收的相机帧率；显示 FPS：预览刷新率；数据 FPS：由采集帧生成的 ROI 曲线更新率；视频 FPS：写入录像文件的帧率。这些是下游速率，不代表相机保证的采集帧率。", "擷取 FPS：FRHEED 接收的相機影格率；顯示 FPS：預覽更新率；資料 FPS：由擷取影格產生的 ROI 曲線更新率；影片 FPS：寫入錄影檔的影格率。這些是下游速率，不代表相機保證的擷取影格率。"),
    "ROI controls:\nDrag to draw. Enable Move to reposition.\nRight-drag an edge to resize; middle-click changes color; Delete removes.": ("ROI 操作：\n拖动绘制；启用移动模式后可调整位置。\n右键拖动边缘可缩放；中键切换颜色；Delete 删除。", "ROI 操作：\n拖曳繪製；啟用移動模式後可調整位置。\n右鍵拖曳邊緣可縮放；中鍵切換顏色；Delete 刪除。"),
    "Camera preview and ROI editor": ("相机预览与 ROI 编辑器", "相機預覽與 ROI 編輯器"),
    "Select Camera": ("选择相机", "選擇相機"),
    "Camera Source": ("相机来源", "相機來源"),
    "Choose a camera backend. Industrial cameras continue to use their vendor SDK.": ("选择相机来源。工业相机仍通过厂商 SDK 连接。", "選擇相機來源。工業相機仍透過廠商 SDK 連接。"),
    "Connect a standard UVC camera through OpenCV": ("通过 OpenCV 连接标准 UVC 相机", "透過 OpenCV 連接標準 UVC 相機"),
    "Connect a Basler industrial camera through pylon": ("通过 pylon 连接 Basler 工业相机", "透過 pylon 連接 Basler 工業相機"),
    "Search or enter a HikRobot GigE camera IP": ("搜索或输入海康机器人 GigE 相机 IP", "搜尋或輸入海康機器人 GigE 相機 IP"),
    "Connect a HikRobot USB3 Vision camera through MVS": ("通过 MVS 连接海康机器人 USB3 Vision 相机", "透過 MVS 連接海康機器人 USB3 Vision 相機"),
    "Generic USB Camera": ("通用 USB 相机", "通用 USB 相機"),
    "Generic Basler Camera": ("Basler 工业相机", "Basler 工業相機"),
    "HikRobot PoE Camera": ("海康机器人 PoE 相机", "海康機器人 PoE 相機"),
    "HikRobot USB Camera": ("海康机器人 USB 相机", "海康機器人 USB 相機"),
    "No USB cameras detected": ("未检测到通用 USB 相机", "未偵測到通用 USB 相機"),
    "USB camera not available. Please reconnect and try again.": ("USB 相机不可用，请重新连接后再试。", "USB 相機不可用，請重新連接後再試。"),
    "No Basler cameras detected": ("未检测到 Basler 相机", "未偵測到 Basler 相機"),
    "Basler camera not available. Please reconnect and try again.": ("Basler 相机不可用，请重新连接后再试。", "Basler 相機不可用，請重新連接後再試。"),
    "No HikRobot PoE cameras detected": ("未检测到海康机器人 PoE 相机", "未偵測到海康機器人 PoE 相機"),
    "No HikRobot USB cameras detected": ("未检测到海康机器人 USB 相机", "未偵測到海康機器人 USB 相機"),
    "HikRobot PoE unavailable": ("海康机器人 PoE 不可用", "海康機器人 PoE 不可用"),
    "HikRobot USB unavailable": ("海康机器人 USB 不可用", "海康機器人 USB 不可用"),
    "HikRobot PoE camera not available. Please reconnect and try again.": ("海康机器人 PoE 相机不可用，请重新连接后再试。", "海康機器人 PoE 相機不可用，請重新連接後再試。"),
    "Failed to connect HikRobot PoE camera {ip} via host {host}.": ("无法通过主机网卡 {host} 连接海康机器人 PoE 相机 {ip}。", "無法透過主機網路介面卡 {host} 連接海康機器人 PoE 相機 {ip}。"),
    "Failed to connect HikRobot USB camera {device}.": ("无法连接海康机器人 USB 相机 {device}。", "無法連接海康機器人 USB 相機 {device}。"),
    "Cancel": ("取消", "取消"),
    "Cancel camera selection": ("取消相机选择", "取消相機選擇"),
    "{name} (Current)": ("{name}（当前）", "{name}（目前）"),
    "Search / Refresh": ("搜索 / 刷新", "搜尋 / 重新整理"),
    "Adapter:": ("网卡：", "網路介面卡："),
    "All adapters": ("所有网卡", "所有網路介面卡"),
    "Unknown adapter": ("未知网卡", "未知網路介面卡"),
    "{host} ({count} cameras)": ("{host}（{count} 台相机）", "{host}（{count} 台相機）"),
    "{host} (local adapter)": ("{host}（本机网卡）", "{host}（本機網路介面卡）"),
    "{host} (remembered adapter)": ("{host}（已记忆网卡）", "{host}（已記憶網路介面卡）"),
    "Camera IP:": ("相机 IP：", "相機 IP："),
    "Example: 10.16.50.63": ("示例：10.16.50.63", "範例：10.16.50.63"),
    "Connect by IP": ("按 IP 连接", "依 IP 連接"),
    "Connect Selected": ("连接所选相机", "連接所選相機"),
    "Search HikRobot PoE cameras by adapter, or connect by camera IP:": ("按网卡搜索海康机器人 PoE 相机，或输入相机 IP 连接：", "依網路介面卡搜尋海康機器人 PoE 相機，或輸入相機 IP 連接："),
    "Select a HikRobot USB3 Vision camera discovered by the MVS SDK:": ("选择 MVS SDK 检测到的海康机器人 USB3 Vision 相机：", "選擇 MVS SDK 偵測到的海康機器人 USB3 Vision 相機："),
    "No HikRobot PoE cameras detected for the selected adapter. Refresh or enter the camera IP manually.": ("所选网卡未发现海康机器人 PoE 相机。请刷新或手动输入相机 IP。", "所選網路介面卡未發現海康機器人 PoE 相機。請重新整理或手動輸入相機 IP。"),
    "No HikRobot PoE cameras detected. Refresh or enter the camera IP manually.": ("未发现海康机器人 PoE 相机。请刷新或手动输入相机 IP。", "未發現海康機器人 PoE 相機。請重新整理或手動輸入相機 IP。"),
    "No HikRobot PoE cameras were found on adapter {host}. Refresh or enter the camera IP manually.": ("网卡 {host} 上未发现海康机器人 PoE 相机。请刷新或手动输入相机 IP。", "網路介面卡 {host} 上未發現海康機器人 PoE 相機。請重新整理或手動輸入相機 IP。"),
    "No HikRobot USB cameras detected. Refresh after connecting the camera.": ("未发现海康机器人 USB 相机。连接相机后请刷新。", "未發現海康機器人 USB 相機。連接相機後請重新整理。"),
    "Invalid IP": ("IP 无效", "IP 無效"),
    "Please enter a valid IPv4 camera address.": ("请输入有效的 IPv4 相机地址。", "請輸入有效的 IPv4 相機位址。"),
    "Change User": ("更改用户", "變更使用者"),
    "User name used for the data folder:": ("用于数据目录的用户名：", "用於資料目錄的使用者名稱："),
    "Use a folder-safe user name without path separators.": ("请输入不含路径分隔符的有效用户名。", "請輸入不含路徑分隔符的有效使用者名稱。"),
    "Use User": ("使用该用户", "使用此使用者"),
    "User name contains invalid characters for folder creation.": ("用户名包含无法用于创建目录的字符。", "使用者名稱包含無法用於建立目錄的字元。"),
    "Change Sample": ("更改样品", "變更樣品"),
    "Sample name used for the data folder:": ("用于数据目录的样品名称：", "用於資料目錄的樣品名稱："),
    "Use a folder-safe sample name without path separators.": ("请输入不含路径分隔符的有效样品名称。", "請輸入不含路徑分隔符的有效樣品名稱。"),
    "Use Sample": ("使用该样品", "使用此樣品"),
    "Sample name contains invalid characters for folder creation.": ("样品名称包含无法用于创建目录的字符。", "樣品名稱包含無法用於建立目錄的字元。"),
    "Alert": ("提示", "提示"),
    "Notice": ("提示", "提示"),
    "Warning": ("警告", "警告"),
    "Caution": ("注意", "注意"),
    "Error": ("错误", "錯誤"),
    "Config option not found or has invalid value.": ("配置项不存在或值无效。", "設定項目不存在或值無效。"),
    "Please select a base directory for saving files.": ("请选择用于保存文件的基础目录。", "請選擇用於儲存檔案的基礎目錄。"),
    "Select Base Directory": ("选择基础目录", "選擇基礎目錄"),
    "No base directory": ("未设置基础目录", "未設定基礎目錄"),
    "Raw sequence recording is already running.": ("原始序列正在录制。", "原始序列正在錄製。"),
    "Raw sequence recording requires a live camera frame.": ("录制原始序列需要实时相机画面。", "錄製原始序列需要即時相機畫面。"),
    "No raw sequence recording is active.": ("当前没有原始序列录制任务。", "目前沒有原始序列錄製工作。"),
    "Raw sequence recording stopped with errors.": ("原始序列录制已停止，但发生错误。", "原始序列錄製已停止，但發生錯誤。"),
    "Failed to start raw {format} sequence.": ("无法开始 {format} 原始序列录制。", "無法開始 {format} 原始序列錄製。"),
    "Failed to start raw {format} sequence:\n{error_type}: {error}": ("无法开始 {format} 原始序列录制：\n{error_type}: {error}", "無法開始 {format} 原始序列錄製：\n{error_type}: {error}"),
    "Recording raw {format} sequence to {name}": ("正在将 {format} 原始序列录制到 {name}", "正在將 {format} 原始序列錄製到 {name}"),
    "Raw sequence saved: {frames} frames ({format})": ("原始序列已保存：{frames} 帧（{format}）", "原始序列已儲存：{frames} 影格（{format}）"),
    "Video recording requires a live camera frame.": ("录制视频需要实时相机画面。", "錄製影片需要即時相機畫面。"),
    "Failed to start video recording.": ("无法开始视频录制。", "無法開始影片錄製。"),
    "Recording video to {filename} @ {fps} FPS": ("正在录制视频到 {filename}，帧率 {fps} FPS", "正在錄製影片到 {filename}，影格率 {fps} FPS"),
    "Video saved as {filename}": ("视频已保存为 {filename}", "影片已儲存為 {filename}"),
    "Image saved as {filename}": ("图像已保存为 {filename}", "影像已儲存為 {filename}"),
    "Failed to set USB camera exposure.": ("无法设置 USB 相机曝光时间。", "無法設定 USB 相機曝光時間。"),
    "Saved notes as {filename}": ("备注已保存为 {filename}", "備註已儲存為 {filename}"),
    "Current recording duration: {duration}": ("当前录制时长：{duration}", "目前錄製時長：{duration}"),
    "ROI move mode enabled": ("已启用 ROI 移动模式", "已啟用 ROI 移動模式"),
    "ROI draw mode enabled": ("已启用 ROI 绘制模式", "已啟用 ROI 繪製模式"),
    "Image pan mode enabled": ("已启用画面平移模式", "已啟用畫面平移模式"),
    "Are you sure you want to clear the current notes?": ("确定要清空当前备注吗？", "確定要清除目前備註嗎？"),
    "Are you sure you wish to overwrite the current profile?": ("确定要覆盖当前配置吗？", "確定要覆寫目前設定檔嗎？"),
    "Please enter a profile name before saving.": ("保存前请输入配置名称。", "儲存前請輸入設定檔名稱。"),
    "A profile with that name already exists.\nPlease choose a unique name.": ("已存在同名配置。\n请选择唯一名称。", "已存在同名設定檔。\n請選擇唯一名稱。"),
}

_ALIASES = {
    "en": ENGLISH,
    "en_us": ENGLISH,
    "english": ENGLISH,
    "zh": SIMPLIFIED_CHINESE,
    "zh_cn": SIMPLIFIED_CHINESE,
    "zh_hans": SIMPLIFIED_CHINESE,
    "simplified_chinese": SIMPLIFIED_CHINESE,
    "简体中文": SIMPLIFIED_CHINESE,
    "zh_tw": TRADITIONAL_CHINESE,
    "zh_hant": TRADITIONAL_CHINESE,
    "traditional_chinese": TRADITIONAL_CHINESE,
    "繁體中文": TRADITIONAL_CHINESE,
    "繁体中文": TRADITIONAL_CHINESE,
}

_current_language = DEFAULT_LANGUAGE


def normalize_language(value: str | None) -> str:
    value = str(value or "").strip()
    if value in LANGUAGE_NAMES:
        return value
    key = value.lower().replace("-", "_").replace(" ", "_")
    return _ALIASES.get(key, DEFAULT_LANGUAGE)


def set_language(value: str | None) -> str:
    global _current_language
    _current_language = normalize_language(value)
    return _current_language


def current_language() -> str:
    return _current_language


def tr(source: str, *args, language: str | None = None, **kwargs) -> str:
    source = str(source)
    code = normalize_language(language) if language is not None else _current_language
    translated = source
    values = _CATALOG.get(source)
    if values is not None:
        if code == SIMPLIFIED_CHINESE:
            translated = values[0]
        elif code == TRADITIONAL_CHINESE:
            translated = values[1]
    elif match := re.fullmatch(r"Data (\d+)", source):
        if code == SIMPLIFIED_CHINESE:
            translated = f"数据 {match.group(1)}"
        elif code == TRADITIONAL_CHINESE:
            translated = f"資料 {match.group(1)}"
    if args or kwargs:
        try:
            translated = translated.format(*args, **kwargs)
        except (IndexError, KeyError, ValueError):
            pass
    return translated


def source_text(value: str) -> str:
    value = str(value)
    if value in _CATALOG:
        return value
    for source, translations in _CATALOG.items():
        if value in translations:
            return source
    if match := re.fullmatch(r"(?:数据|資料) (\d+)", value):
        return f"Data {match.group(1)}"
    return value


def set_text(obj, source: str, *args, **kwargs) -> None:
    obj._frheed_i18n_text_source = str(source)
    obj._frheed_i18n_text_args = tuple(args)
    obj._frheed_i18n_text_kwargs = dict(kwargs)
    obj.setText(tr(source, *args, **kwargs))


def set_tooltip(obj, source: str, *args, **kwargs) -> None:
    obj._frheed_i18n_tooltip_source = str(source)
    obj._frheed_i18n_tooltip_args = tuple(args)
    obj._frheed_i18n_tooltip_kwargs = dict(kwargs)
    obj.setToolTip(tr(source, *args, **kwargs))


def _translate_property(obj, getter_name: str, setter_name: str, storage: str) -> None:
    getter = getattr(obj, getter_name, None)
    setter = getattr(obj, setter_name, None)
    if not callable(getter) or not callable(setter):
        return
    current = getter()
    if not isinstance(current, str) or not current:
        return
    stored = getattr(obj, storage, None)
    value_storage = storage.removesuffix("_source")
    candidate = source_text(current)
    if stored is not None and hasattr(obj, f"{value_storage}_args"):
        source = stored
    elif candidate in _CATALOG:
        source = candidate
    elif stored is not None and current == tr(stored):
        source = stored
    else:
        source = current
    setattr(obj, storage, source)
    args = getattr(obj, f"{value_storage}_args", ())
    kwargs = getattr(obj, f"{value_storage}_kwargs", {})
    setter(tr(source, *args, **kwargs))


def retranslate_widget_tree(root: QtCore.QObject) -> None:
    objects = [root, *root.findChildren(QtCore.QObject)]
    skip_text_names = {"userLabel", "sampleLabel", "activePathLabel"}
    for obj in objects:
        name = obj.objectName() if hasattr(obj, "objectName") else ""
        if isinstance(obj, (QtWidgets.QLabel, QtWidgets.QAbstractButton, QtGui.QAction)):
            if name not in skip_text_names:
                _translate_property(obj, "text", "setText", "_frheed_i18n_text_source")
        if isinstance(obj, QtWidgets.QGroupBox):
            _translate_property(obj, "title", "setTitle", "_frheed_i18n_title_source")
        if isinstance(obj, QtWidgets.QMenu):
            _translate_property(obj, "title", "setTitle", "_frheed_i18n_title_source")
        if isinstance(obj, QtWidgets.QWidget):
            _translate_property(obj, "windowTitle", "setWindowTitle", "_frheed_i18n_window_title_source")
        if isinstance(obj, QtWidgets.QWidget):
            _translate_property(obj, "toolTip", "setToolTip", "_frheed_i18n_tooltip_source")
            _translate_property(obj, "accessibleName", "setAccessibleName", "_frheed_i18n_accessible_source")
        if isinstance(obj, (QtWidgets.QLineEdit, QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)):
            _translate_property(obj, "placeholderText", "setPlaceholderText", "_frheed_i18n_placeholder_source")
        if isinstance(obj, (QtWidgets.QSpinBox, QtWidgets.QDoubleSpinBox)):
            _translate_property(obj, "specialValueText", "setSpecialValueText", "_frheed_i18n_special_value_source")
        retranslate = getattr(obj, "retranslate", None)
        if (
            callable(retranslate)
            and obj.__class__.__module__.startswith("modules.")
        ):
            retranslate()


def install_language_menu(window, on_change=None) -> QtGui.QActionGroup:
    menu = getattr(window, "menuLanguage", None)
    if menu is None:
        menu = QtWidgets.QMenu(tr("&Language"), window.menuBar())
        menu.setObjectName("menuLanguage")
        window.menuBar().addMenu(menu)
        window.menuLanguage = menu
    menu.clear()
    group = QtGui.QActionGroup(window)
    group.setExclusive(True)
    actions = {}
    for code, label in LANGUAGE_NAMES.items():
        action = QtGui.QAction(label, window)
        action.setObjectName(f"language_{code}")
        action.setCheckable(True)
        action.setData(code)
        action.setChecked(code == _current_language)

        def activate(checked=False, language_code=code):
            if not checked:
                return
            if on_change is not None:
                on_change(language_code)
            else:
                set_language(language_code)
                retranslate_widget_tree(window)

        action.triggered.connect(activate)
        group.addAction(action)
        menu.addAction(action)
        actions[code] = action
    window.languageActionGroup = group
    window.languageActions = actions
    return group


def sync_language_menu(window) -> None:
    actions = getattr(window, "languageActions", {})
    action = actions.get(_current_language)
    if action is not None:
        action.setChecked(True)


def supported_languages() -> tuple[str, ...]:
    return tuple(LANGUAGE_NAMES)
