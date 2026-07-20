# FRHEED Session Changes

Date: 2026-05-06

Session logging:

- This document is maintained continuously during the current work session.
- Future code and behavior changes from this session should be appended here and mirrored in `SESSION_CHANGES_CN.md`.

## Goals

- Upgrade the project from Python 3.12-era dependencies to Python 3.14 support.
- Move the GUI stack from PyQt5 to PyQt6.
- Keep `FRHEED.py` runnable in the `FHREED` conda environment.
- Improve LiveData intensity calculation performance without changing the full-history plot display behavior.

## Environment

- Conda root: `C:/Users/ASUS/anaconda3`
- Working Python 3.12 environment: `FHREED2`
- Upgraded Python 3.14 environment: `FHREED`
- Verified Python version: `Python 3.14.4`

## Dependency Changes

Updated `requirements.txt` for Python 3.14:

- Upgraded NumPy/Matplotlib stack:
  - `numpy==2.4.4`
  - `matplotlib==3.10.9`
  - `scipy==1.17.1`
- Upgraded runtime packages:
  - `opencv-python==4.13.0.92`
  - `pathvalidate==3.3.1`
  - `pillow==12.2.0`
  - `pypylon==26.4.1`
  - `vispy==0.16.1`
- Replaced PyQt5 dependencies with PyQt6:
  - Removed `PyQt5`, `PyQt5-Qt5`, `PyQt5-sip`, `pyqt5ac`
  - Added `PyQt6==6.11.0`, `PyQt6-Qt6==6.11.0`, `PyQt6-sip==13.11.1`

Purpose:

- Resolve old NumPy/Matplotlib constraints that blocked Python 3.14.
- Use wheels compatible with Python 3.14 on Windows.
- Remove the PyQt5 runtime dependency after migrating code to PyQt6.

## Threadpool Sizing

Adjusted threadpool initialization in `FRHEED.py`:

```python
# Create threadpool
self.threadpool = QThreadPool()
self.threadpool.setMaxThreadCount(os.cpu_count())
maxthreads = self.threadpool.maxThreadCount()
print(f'Maximum number of threads: {maxthreads}')
```

Purpose:

- Replace the previous fixed `8` thread limit with the machine's CPU count.
- Let the application scale better across different hardware without hard-coding a conservative ceiling.

## Matplotlib Compatibility

Added `modules/mpl_compat.py`.

Purpose:

- Replace deprecated/removed `matplotlib.cm` APIs.
- Support newer Matplotlib colormap registration and lookup.
- Keep custom `frheed_green` colormap working.

Changed files:

- `FRHEED.py`
- `modules/build.py`
- `modules/guifuncs.py`
- `modules/mpl_compat.py`

## PyQt6 Migration

Added `modules/qt_compat.py`.

Purpose:

- Centralize PyQt6 imports.
- Provide compatibility aliases for PyQt5-style constants used by generated UI code and hand-written modules.
- Keep legacy generated UI files usable without regenerating the `.ui` files immediately.
- Force pyqtgraph/qimage2ndarray to use PyQt6.

Changed files:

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

Important fixes:

- Replaced `app.exec_()` with `app.exec()`.
- Added a safe `QDialog.exec_()` wrapper for PyQt6 because directly aliasing `exec_ = exec` caused an unbound-method error.
- Updated `resources_rc.py` to import `PyQt6.QtCore`.
- Replaced a `qproperty-icon` stylesheet update with `QPushButton.setIcon(...)` to avoid Qt6 tooltip warnings.

## Runtime Fixes

Fixed:

- `TypeError: exec(self): first argument of unbound method must have type 'QDialog'`

Cause:

- PyQt6 SIP methods do not bind correctly when assigned directly as aliases in some cases.

Fix:

- Implemented Python wrapper functions for `QDialog.exec_()` and `QApplication.exec_()` in `modules/qt_compat.py`.

## FFT Button Icon Sync

Updated the FFT toolbar button so it mirrors the LiveData button state behavior:

- Added a checked-state icon for `fftButton` using `stop plot icon.png`.
- Kept the disabled-state icon as `update plot icon disabled.png`.
- Applied the same icon setup in the generated UI file and in `modules/build.py` as a runtime fallback.

Purpose:

- Make FFT start/pause behavior visually consistent with LiveData.
- Give the user immediate feedback when FFT is running versus paused.

Changed files:

- `gui/FRHEED.ui`
- `UiMainApp_ui.py`
- `modules/build.py`

Fixed:

- `QTipLabel ... does not have a property named "icon"`

Cause:

- Qt6 applies/validates stylesheet properties more strictly, and a `qproperty-icon` rule could reach tooltip internals.

Fix:

- Changed `cycleColors(...)` to update the button icon via `setIcon(QIcon(...))`.

Fixed:

- `qimage2ndarray` trying to import PyQt5 after PyQt5 was removed.

Cause:

- `qimage2ndarray` defaults to `PyQt5` unless a Qt driver is selected before import.

Fix:

- Set `QT_DRIVER=PyQt6` before importing `qimage2ndarray`.

Fixed graceful shutdown errors during window close:

- `RuntimeError: wrapped C/C++ object of type QLabel has been deleted`
- `RuntimeError: wrapped C/C++ object of type WorkerSignals has been deleted`

Cause:

- Background workers could still emit UI updates while the Qt widgets and worker signal objects were already being torn down.

Fix:

- Added a `closing` flag to stop live streaming and analysis loops early.
- Wrapped Qt widget access and signal emission in safe helpers that ignore the expected deleted-object RuntimeError during shutdown.
- Made `Worker.run(...)` skip result/error/finished emissions once shutdown begins.

## LiveData Intensity Performance Work

Original issue:

- `calculateIntensities(...)` was launched as a new `QRunnable` for every plotted frame.
- Worker threads directly appended to `self.shapes`.
- Long-running plots could accumulate large histories and become expensive to update.

Implemented:

- Replaced per-frame intensity workers with a persistent analysis worker.
- Added a latest-frame queue with `maxsize=1`.
- Old frames are dropped if analysis cannot keep up, so processing stays near real time.
- Added `append_plot_points(...)` in `FRHEED.py` so calculated results are merged back on the main Qt thread.
- Added ROI slice/bounds caching.
- Added integral-image rectangle summation for larger/multiple ROIs.
- Added plot timer state in `modules/build.py`.
- Moved plot refresh to a `QTimer` path instead of a long-running plot loop that processes Qt events manually.

Changed files:

- `FRHEED.py`
- `modules/build.py`
- `modules/guifuncs.py`

Purpose:

- Reduce threadpool churn.
- Avoid analysis backlog.
- Keep UI responsive during live plotting.
- Reduce repeated ROI coordinate work.
- Accelerate rectangular intensity summation when appropriate.

## Reverted/Adjusted Performance Behavior

Initially implemented:

- `updatePlots(...)` only sent the recent visible time window to `setData(...)`.

Reverted by request:

- Full-history plot display was restored.
- `updatePlots(...)` now sends the full `t_arr` and `data_arr` to `setData(...)` again.

Kept:

- Persistent worker.
- Latest-frame queue.
- Main-thread result merge.
- ROI cache.
- Integral-image summation.

Reason:

- The user wants the chart to display the overall time range, not only the most recent segment.

## Validation Performed

Passed:

- `pip check`
- Python 3.14 `py_compile` on main modules
- Key dependency import checks
- PyQt6 import checks
- `qimage2ndarray` with PyQt6
- Integral-image rectangle sum matched NumPy slice sum
- Fake ROI/fake frame LiveData flow test
- `FRHEED.py` startup test in `FHREED`

Observed but not considered failures:

- OpenCV warning about `VIDEOIO(DSHOW)` when no USB camera is available.
- Basler/USB camera not found messages when no camera is connected.

## Current Notes

- The application now runs on Python 3.14 with PyQt6 in the `FHREED` environment.
- Full-history LiveData plotting is preserved.
- Full histories are still stored, while the live display path uses stable peak down-sampling for long sessions.

## Reverted Display Down-Sampling

Initially implemented after the LiveData work:

- Full `self.shapes[col]['time']` and `self.shapes[col]['data']` histories were preserved.
- `updatePlots(...)` down-sampled only the arrays sent to pyqtgraph for display.
- Added `downsamplePeak(...)` and `self.plot_max_display_points = 5000`.

Reverted by request:

- Removed `downsamplePeak(...)`.
- Removed `self.plot_max_display_points`.
- Restored `updatePlots(...)` to pass full `t_arr` and `data_arr` to pyqtgraph.

Reason:

- The user wants full-detail plot rendering without display-side down-sampling.

## Stable Peak Display Down-Sampling

Re-applied after display jitter was reported:

- Added `downsampleStablePeak(...)`.
- Added `self.plot_max_display_points = 5000`.
- Added a Live Data UI setting named `Display Limit`.
- `updatePlots(...)` now keeps complete `time/data` histories but down-samples only the arrays passed to pyqtgraph.
- Buckets are anchored at the start of the data and use power-of-two bucket sizes, so small appends do not repartition the whole trace.
- Each bucket keeps min/max points in time order to preserve peaks.
- `Display Limit` controls the down-sampling threshold; `Off` disables display down-sampling.

Purpose:

- Reduce long-session plot rendering cost while avoiding the vertical jitter caused by moving bucket boundaries.

Demo:

![Display Limit UI](imgs/1.png)

Validation:

- Synthetic spike `999.0` was preserved after down-sampling.
- Appending 20 points to a 10000-point trace kept the existing down-sampled prefix stable.
- Startup test confirmed `Display Limit` defaults to `5000` and `Off` sets the limit to `0`.
- Large-data test improved chart refresh from about `30fps` to `60-70fps`.

## RHEED Simulation Performance Test Mode

Implemented:

- Added runtime UI controls on the Simulation tab:
  - `Performance Test Mode`
  - `Frequency Multiplier`
- The test controls are disabled until RHEED Simulation is enabled.
- In normal simulation mode, the simulated brightness oscillation uses `intensityFrequencySpinbox`.
- In test mode, the simulated oscillation frequency is multiplied by `simulationTestMultiplierSpinbox`.
- Default multiplier: `10x`; allowed range: `1x` to `100x`.

Purpose:

- Allow stress testing LiveData plotting with faster simulated oscillations.
- Keep normal simulation behavior available when test mode is off.

Demo:

![Performance Test Mode UI](imgs/2.png)

Validation:

- `py_compile` passed.
- Startup test confirmed the new UI controls are created and enabled with Simulation.
- Multiplier test returned the default `10.0` value when test mode was checked.

## FFT calculation and continuous refresh

Date: 2026-05-07

- Problem: Clicking "Perform FFT calculation on most recent data" sometimes produced a blank/black FFT plot.

- Root causes:
  - `calculateFFT` sometimes performed list in-place arithmetic and assumed a valid non-zero sample spacing; short or malformed inputs could trigger exceptions and prevent the FFT line from being updated.
  - `liveFFT` used an aggressive rate limiter which could return early on single button presses, so a one-off FFT request might be skipped.

- Fixes implemented:
  - Convert `x`/`y` data to NumPy arrays and validate minimum sample count before FFT.
  - Compute sample spacing as `(x[-1]-x[0])/(N-1)` and guard against zero/negative spacing.
  - Use a Hanning window sized to the number of samples (`np.hanning(numsamples)`) before `np.fft.rfft`.
  - Make `liveFFT` perform the calculation for explicit button clicks; only apply rate limiting when an explicit `rate` argument is provided.

- Continuous refresh:
  - Added an FFT toggle that starts/stops a `QTimer` for continuous FFT updates (default 200 ms interval).
  - The FFT toolbar button now toggles continuous updates; a single click still computes a single FFT.
  - The FFT timer is stopped during application shutdown to avoid background updates after UI teardown.

- FFT display down-sampling:
  - Added `self.fft_max_display_points = 5000`.
  - Added an FFT tab UI setting named `Display Limit`, matching the Live Data control style.
  - FFT results keep full `freq/psd` arrays in `self.shapes[color]['fft_freq']` and `self.shapes[color]['fft_psd']`.
  - Only the arrays sent to `fftline.setData(...)` are down-sampled.
  - Reused `downsampleStablePeak(...)` so FFT peaks are preserved and display buckets stay stable.
  - `Off` disables FFT display down-sampling.

- Plot display toggles:
  - Added `Show Plot` checkboxes for both LiveData and FFT plots.
  - Turning off LiveData display skips curve rendering while data collection and storage continue.
  - Turning off FFT display keeps cached FFT results but skips `fftline.setData(...)`, improving UI smoothness when the FFT chart is not needed.
  - Turning display back on redraws the latest available data.

Changed files:
- `modules/guifuncs.py`
- `modules/build.py`
- `FRHEED.py`

Notes:
- Default FFT refresh interval is 200 ms; change `self.fft_timer.setInterval(...)` in `modules/build.py` to adjust.
- These changes make FFT plotting reliable when using "Plot intensity from selected region" followed by FFT.
- Startup test confirmed the FFT `Display Limit` defaults to `5000` and `Off` sets the limit to `0`.
- Synthetic FFT peak tests confirmed peak values are preserved after display down-sampling.
- Startup test confirmed both plot display checkboxes default to on and can be toggled off cleanly.

## Multiprocessing Overhaul: Shared-Memory Ring Buffer and Batch Workers

Date: 2026-05-07, updated 2026-05-08

Problem:

- Intensity and FFT work previously ran through Qt thread workers and could not fully use multiple CPU cores because of the GIL.
- Per-frame worker creation added scheduling overhead.
- A one-process-per-ROI model could use multiple cores, but only up to the number of active ROIs.
- FFT used a single analysis process and calculated multiple color traces sequentially.

Architecture:

- Moved analysis work to Python multiprocessing workers.
- Kept Qt widgets, camera access, and plot mutation in the main process.
- Kept camera frames in a shared-memory ring buffer so workers receive lightweight frame metadata rather than serialized frame arrays.
- Added configurable maximum analysis process controls on the LiveData and FFT plot tabs.

## Loguru Logging Integration

Date: 2026-05-11

Implemented:

- Added `modules/logging_utils.py` to configure loguru console/file sinks.
- Replaced print statements and bare exception handlers with loguru logging.
- Logged worker and multiprocessing exceptions in analysis helpers.
- Added loguru to `requirements.txt`.

Changed files:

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
- The default maximum uses the machine CPU count; both controls stay synchronized.
- Workers are created on demand: actual worker count is `min(max_processes, current_task_count)`.
- LiveData now uses an on-demand worker pool consuming batch ROI tasks from a shared queue.
- Each active ROI is submitted as one batch task; ROI splitting was removed to avoid merge overhead and visual timing ambiguity.
- FFT now starts multiple worker processes; each color trace is submitted as an independent FFT task.

Changed files:

- `modules/mp_analysis.py`
- `modules/guifuncs.py`
- `modules/build.py`
- `FRHEED.py`

Important functions:

- `roi_batch_loop(...)`: batch ROI worker that reads shared memory and returns completed ROI points.
- `buildPlotTasks(...)`: converts active ROIs into batch tasks.
- `setAnalysisProcessCount(...)`: applies and synchronizes the user-selected maximum process count.
- `fft_loop(...)`: now supports job IDs and parallel per-trace FFT tasks.

Validation:

- Python 3.14 `py_compile` passed.
- GUI startup confirmed max-process controls default to CPU count and synchronize between LiveData and FFT tabs.
- Synthetic ROI task test confirmed each ROI maps to one worker task.
- Windows spawn test confirmed multiple ROI batch workers can read shared memory and produce the correct summed result.
- Windows spawn test confirmed multiple FFT workers can process separate color traces from one queue.

Notes:

- This maximizes core usage when there is enough batch work, especially multiple active ROIs or multiple FFT traces.
- A single ROI is intentionally not split across cores; add more ROIs or FFT traces to increase parallel work.
- The configured value is an upper limit; idle workers are not pre-created when fewer tasks are available.
- Plot rendering still happens in the main process; the separate `Show Plot` switches remain useful when UI rendering becomes the limiting factor.

## Pyqtgraph Native Display Down-Sampling

Updated after replacing the custom display down-sampling path with pyqtgraph's built-in rendering-side support:

- Replaced LiveData, filtered, and FFT `PlotCurveItem` instances with `PlotDataItem`.
- Enabled `clipToView` so pyqtgraph can clip data to the visible x-range before drawing.
- Enabled `skipFiniteCheck` because generated time/intensity and FFT arrays are expected to be finite numeric arrays.
- Kept anti-aliasing disabled for lower per-frame draw cost.
- Removed the custom `downsampleStablePeak(...)` display-array preprocessing from LiveData and FFT rendering.
- LiveData and FFT now pass complete arrays to `setData(...)`; pyqtgraph performs display-side `peak` down-sampling internally.
- `Display Limit` now controls the approximate target displayed point count by adjusting pyqtgraph's `autoDownsampleFactor`.
- Setting `Display Limit` to `Off` disables pyqtgraph auto-down-sampling while retaining `clipToView`.

Purpose:

- Use the library-supported high-density curve path instead of maintaining a separate custom min/max sampling implementation.
- Preserve full application-side data history while letting pyqtgraph optimize the visible representation.

## Simulation Virtual Time Speed

Added a virtual-time stress-test control to the Simulation tab:

- Added `Virtual Time Speed` under `Performance Test Mode`.
- The control is enabled only when RHEED Simulation is enabled.
- When `Performance Test Mode` is off, LiveData timestamps continue to use real elapsed time.
- When `Performance Test Mode` is on, LiveData timestamps use `real_elapsed_time * Virtual Time Speed`.
- ROI worker processes now receive the main-process `plot_time` value, so worker scheduling latency does not affect plotted time.
- The simulated RHEED brightness oscillator also uses the same virtual simulation clock.

Purpose:

- Let long-duration chart behavior be tested quickly without waiting for real hours of acquisition.
- Keep real camera acquisition unaffected because the multiplier is gated behind Simulation performance test mode.

## VisPy Plot Backend

Replaced the pyqtgraph plot backend with a VisPy-backed compatibility layer after checking the official VisPy SceneCanvas, Qt embedding, Line visual, and PanZoomCamera documentation.

Implemented:

- Added `modules/fastplot_compat.py`.
- The new plot widget embeds `vispy.scene.SceneCanvas.native` in the existing Qt UI.
- Curve rendering uses `scene.visuals.Line` on a `PanZoomCamera` view.
- Existing app code keeps using a small pyqtgraph-like API: `PlotWidget`, `PlotDataItem`, `InfiniteLine`, `mkPen`, `setData`, `addItem`, `setXRange`, `enableAutoRange`, and `listDataItems`.
- Updated `modules/build.py`, `modules/guifuncs.py`, `modules/utils.py`, and `modules/addtab.py` to import the VisPy compatibility layer.
- Updated `gui/FRHEED.ui` and `UiMainApp_ui.py`, and confirmed `FRHEED_ui.py` already resolves promoted plot widgets to `modules.fastplot_compat.PlotWidget`.
- Replaced `pyqtgraph==0.14.0` with `vispy==0.16.1` in `requirements.txt`.

Validation:

- Installed VisPy in the `FRHEED` conda environment.
- Standalone compatibility smoke test created a plot, line, and vertical marker successfully.
- `py_compile` passed for the main entry point, generated UI files, and modified modules.
- `FRHEED.py` startup test passed with VisPy plot widgets initialized.

Notes:

- Manual cursor readout and two-point frequency markers are preserved through the compatibility layer.
- Vertical marker dragging is represented by the compatibility API, but the current VisPy implementation does not yet implement interactive drag movement.

## VisPy Plot Layout Fixes

Updated the VisPy plot compatibility layer after UI testing showed excessive empty space around LiveData and FFT plots:

- Replaced the internal VisPy `AxisWidget` grid with a Qt-managed layout.
- The VisPy `SceneCanvas` now expands directly inside the available plot area.
- Added a lightweight Qt-painted x-axis widget for x tick values and x-axis title/unit.
- Added a rotated Qt y-axis title widget and removed y tick values from both plots.
- LiveData labels: `Time (s)` and `Intensity (Counts/Pixel)`.
- FFT labels: `Frequency (Hz)` and `FFT Amplitude (a.u.)`.
- Data refresh no longer resets the camera while the user is zooming or panning the plot.

Validation:

- Full UI size probe confirmed LiveData and FFT canvases expand close to their parent plot widget sizes.
- Camera preservation smoke test confirmed incoming data does not reset a user-active zoom rectangle.
- `py_compile` and `FRHEED.py` startup tests passed.

## VisPy Plot Control Row and Bottom Layout Fixes

Date: 2026-05-11

Adjusted the VisPy-based plot UI after replacing the chart backend:

- Removed the plot auto-range button from the top toolbar.
- Moved auto-range buttons into the LiveData and FFT control rows so they sit next to `Show Plot`.
- Reused the `update plot` icon for the new auto-range buttons.
- Changed `resetPlotAutoRange(...)` to accept a specific plot, so LiveData and FFT can be reset independently without changing the auto-range behavior itself.
- Relaxed the bottom plot area sizing so the Annotation, Camera Settings, and FFT region can expand more naturally instead of showing unnecessary scrollbars.

Purpose:

- Keep the existing auto-range logic intact while placing the controls where users expect them.
- Improve the bottom panel's resize behavior after the VisPy layout changes.

Changed files:

- `modules/build.py`
- `modules/guifuncs.py`

## VisPy Auto-Range and ROI Release Guards

Date: 2026-05-11

Fixed two regressions introduced during the VisPy migration and chart refresh work:

- Auto-range mode now refreshes the VisPy line visuals before applying the updated camera range, so LiveData and FFT curves continue extending normally even after the display-side down-sampling threshold is reached.
- The plot refresh path now merges repeated redraw work and reuses cached down-sampled data, which keeps long-running charts responsive after they accumulate large histories.
- The old Python-loop peak down-sampling path was replaced with a cached NumPy-based implementation, reducing the latency spike that appeared after the plot reached higher point counts.
- The ROI drawing state now initializes `beginpos`, `endpos`, `currpos`, and `draw_started` up front, and left-button release only writes ROI coordinates when a valid draw session actually started.

Validation:

- Long-array smoke tests confirmed that auto-range continues to extend to the newest sample while the user is not manually zooming.
- Manual zoom persistence tests confirmed user-driven camera views are preserved during later data updates.
- Startup tests passed after the ROI release guard, and the `beginpos` AttributeError no longer occurs.

## LiveData Time Axis Auto Units

Date: 2026-05-11

Added automatic unit selection for time-based x-axes in the VisPy compatibility layer:

- Axes labeled `Time (s)` now keep their underlying data in seconds but display ticks using the unit that best matches the current visible span.
- Short spans display seconds.
- Medium spans display minutes.
- Long spans display hours.
- Very long spans display days.
- Non-time axes, such as the FFT `Frequency (Hz)` axis, are unchanged.

Validation:

- Axis smoke tests confirmed `90 s -> Time (s)`, `1800 s -> Time (min)`, `10800 s -> Time (h)`, and `259200 s -> Time (days)`.
- FFT axis smoke test confirmed `Frequency (Hz)` keeps its raw unit.

## FFT Reset on LiveData Restart

Date: 2026-05-11

Cleared stale FFT state whenever LiveData is started again after a pause:

- Added `clearFFTData(...)`.
- LiveData startup now clears cached `fft_freq` / `fft_psd` arrays.
- Existing FFT line visuals are cleared from the plot.
- Pending FFT task and result queues are drained so old jobs cannot redraw stale spectra after the new LiveData run begins.
- FFT display settings and user controls are preserved.

Purpose:

- Prevent FFT plots from mixing results from the previous LiveData run with the newly restarted acquisition.

Validation:

- Object-level smoke test confirmed cached FFT arrays, FFT line points, and queued FFT tasks/results are cleared.
- `py_compile` passed.

## Analysis Process Model Simplification

Date: 2026-05-11

Simplified the multiprocessing design after profiling showed the bottleneck is not per-ROI intensity calculation:

- Replaced the LiveData worker pool with one `FRHEEDLiveDataProcess`.
- Replaced the FFT worker pool with one `FRHEEDFFTProcess`.
- Removed the one-process-per-ROI path and the later shared worker-pool path.
- LiveData still uses the shared-memory ring buffer, but each queued frame now sends all active ROI tasks to the single LiveData process at once.
- FFT now sends all active color traces in one job to the single FFT process instead of splitting each trace into separate worker jobs.
- Removed the LiveData and FFT `Max Processes` UI controls because worker count is no longer configurable.
- Removed the related max-process state and synchronization code from `modules/build.py` and `modules/guifuncs.py`.

Purpose:

- Keep CPU-heavy analysis out of the main UI process.
- Avoid process-pool scheduling overhead that did not improve the measured bottleneck.
- Make the runtime architecture easier to reason about: main process, LiveData analysis process, and FFT analysis process.

Changed files:

- `modules/mp_analysis.py`
- `modules/guifuncs.py`
- `modules/build.py`

Validation:

- Python 3.14 `py_compile` passed for `FRHEED.py`, `modules/build.py`, `modules/guifuncs.py`, and `modules/mp_analysis.py`.
- LiveData loop smoke test confirmed one queued frame can return multiple ROI values from shared memory in one result payload.
- FFT smoke test confirmed `_calculate_fft(...)` still returns frequency and PSD arrays after the worker-pool simplification.

## FFT Single-Process Display Fix

Date: 2026-05-11

Fixed a regression introduced by simplifying FFT from a worker pool to one process:

- Continuous FFT refresh was submitting new jobs faster than the single FFT process could finish them.
- `fft_latest_job_id` advanced before earlier results returned, so `drainFFTResults(...)` treated those valid results as stale and skipped drawing them.
- Added `fft_job_pending` / `fft_pending_job_id` state so only one FFT job is in flight at a time.
- FFT job IDs now advance only after a job is successfully queued.
- `drainFFTResults(...)` clears the pending state when the matching result arrives, then updates the FFT line data.
- `fft_loop(...)` now returns an empty result payload for invalid/no-result jobs so pending state cannot get stuck forever.
- Moved FFT scheduling back onto the main Qt thread: `startFFTTimer(...)` now calls `scheduleFFT(...)` directly instead of creating a `QThreadPool` worker.
- `FRHEED.fft_thread()` is now a thin wrapper around `guifuncs.scheduleFFT(...)`, so old call sites also avoid touching FFT timers and plot state from a background thread.
- When FFT receives the first valid data after an empty plot, the FFT plot is returned to auto-range so valid line data is not hidden by a stale camera range.

Validation:

- Python 3.14 `py_compile` passed.
- FFT worker-to-display smoke test confirmed frequency/PSD results are written into the FFT line and trigger a plot update.
- FFT enqueue smoke test confirmed a second timer tick does not enqueue another job while one is pending.
- VisPy FFT plot smoke test confirmed `setFFTLineData(...)` makes the line visible and updates the x/y range for fresh FFT data.

## Camera Source Switching Fix

Date: 2026-05-11

Fixed source switching when the active camera is Basler:

- The source selection dialog no longer probes USB immediately while an open Basler camera is still held by FRHEED.
- When Basler is active, the USB button remains enabled and the USB probe is deferred until the user actually selects USB.
- Selecting USB now stops the live stream briefly, releases the Basler camera, clears the current camera reference, then opens the USB camera.
- Selecting Basler from USB uses the same stop-stream-before-release flow.
- Removed duplicate clicked-signal disconnect handlers that could release the opposite camera twice.
- Basler disconnect now tolerates the absence of a pending grab result when closing the camera.

Purpose:

- Allow users to switch from Basler back to USB even if USB probing fails while Basler is still occupying the camera backend.

Validation:

- Python 3.14 `py_compile` passed.
- Dialog smoke test confirmed that, while Basler is active, opening the source dialog does not call `USB().connectCam()` and the USB button remains enabled.

## HikRobot Camera Support

Date: 2026-05-11

Added optional HikRobot camera support using the `DIYer22/hik_camera` library:

- Added optional `HikCamera` import with both supported import styles: `from hik_camera import HikCamera` and `from hik_camera.hik_camera import HikCamera`.
- Added `HikRobot` camera adapter with `connectCam()`, `stream()`, `select()`, and `disconnect()` methods.
- Added HikRobot discovery through `HikCamera.get_all_ips()`.
- Added `HikRobot` to auto-connect ordering and `camera_type` handling.
- Added a third source-selection button: `HikRobot Camera`.
- HikRobot frames from `robust_get_frame()` are converted to grayscale before entering the existing FRHEED image pipeline.
- Added shutdown cleanup for active HikRobot cameras.
- Added status-bar text for connected HikRobot cameras.
- Kept `hik-camera==0.2.15` as an optional dependency note in `requirements.txt` instead of a hard requirement.

Dependency note:

- Full `pip install hik-camera==0.2.15` failed in the current Python 3.14 Windows environment because transitive dependency `pidng` tried to build a native extension and needs Microsoft C++ Build Tools.
- Installing `hik-camera==0.2.15` and `boxx==0.10.16` with `--no-deps`, plus the pure-wheel `boxx` dependencies, allowed package installation but importing `HikCamera` still failed because the HikRobot MVS runtime DLL `MvCameraControl.dll` was not found.
- Required runtime environment variables on Windows:
  - `PATH` should include `C:\Program Files (x86)\Common Files\MVS\Runtime\Win64_x64`
  - `MVCAM_SDK_PATH` should point to `C:\Program Files (x86)\MVS`
- With those variables set, `ctypes.WinDLL(...)` can load `MvCameraControl.dll` successfully in the FRHEED conda environment.
- The application therefore treats HikRobot support as optional: if the library or MVS runtime is unavailable, HikRobot discovery returns no devices and existing USB/Basler paths keep working.

Validation:

- Python 3.14 `py_compile` passed.
- Fake HikCamera smoke test confirmed connect/stream/disconnect flow and RGB-to-grayscale conversion.
- Source dialog smoke test confirmed a detected fake HikRobot device enables the `HikRobot Camera` button.

Reference:

- `https://github.com/DIYer22/hik_camera`

## FFT Toolbar Icon Stability Fix

Date: 2026-05-11

Fixed another FFT toolbar icon state issue:

- Added an explicit `updateFFTButtonIcon(...)` helper that sets the FFT button icon from the current checked/enabled state.
- `toggleFFT(...)` now refreshes the icon before and after changing FFT runtime state.
- `updatePlots(...)` refreshes the icon after enabling/disabling the FFT button based on available LiveData.
- Added a `Disabled On` icon state for the FFT button in `modules/build.py`, `gui/FRHEED.ui`, and `UiMainApp_ui.py`.

Purpose:

- Avoid relying only on Qt's automatic icon state selection.
- Keep the FFT button visible and correct across enabled, disabled, running, and paused states.

Validation:

- Python 3.14 `py_compile` passed for `FRHEED.py`, `modules/build.py`, `modules/guifuncs.py`, and `UiMainApp_ui.py`.
- Minimal Qt smoke test confirmed FFT button pixmaps are non-empty for disabled/off, enabled/off, enabled/on, and disabled/on states.

## Loguru Pickling-Safe Camera Logging

Date: 2026-05-11

Fixed a logging crash caused by unpicklable camera exceptions in async Loguru handlers:

- Replaced `logger.opt(exception=True)` in `modules/cameras.py` camera paths with safe string-form logging (`{ExceptionType}: {message}`).
- Updated Basler failure paths (`connectCam`, `stream`, `disconnect`, and helper checks) to avoid serializing `_genicam.RuntimeException` objects.
- Updated USB and HikRobot failure paths in the same file to use the same pickling-safe pattern.

Root cause:

- Loguru is configured with `enqueue=True` in `modules/logging_utils.py`, so log records are sent through a multiprocessing queue.
- `_genicam.RuntimeException` from `pypylon` is not reliably picklable in this context, which caused Loguru handler `PicklingError` while logging camera exceptions.

Validation:

- Ran `python -c "from modules.cameras import Basler, list_hikrobot_devices; Basler().connectCam(); print('hik_devices', list_hikrobot_devices()); print('ok')"` in the FRHEED environment.
- Confirmed Basler no-device warning is logged normally and no Loguru handler serialization error appears.

## Nuitka Packaging Speed Tuning

Date: 2026-05-12

Optimized `scripts/package_nuitka_py313.ps1` for faster and more stable Nuitka packaging:

- Changed the default C backend parallelism from all logical CPUs to `min(cpu_count, 12)`.
- Added a `-Jobs` parameter so packaging parallelism can be tuned per machine, e.g. `-Jobs 8`, `-Jobs 12`, or `-Jobs 16`.
- Removed the broad `--include-package=vispy` option and kept explicit VisPy backend/data inclusion, allowing Nuitka to follow only actually imported VisPy modules.
- Added `--nofollow-import-to` exclusions for test, example, and unused Matplotlib backend modules.
- Added Nuitka no-include modes for pytest, unittest, IPython, dask, numba, and setuptools imports.
- Added data-file exclusions for packaged tests and examples.
- Added optional `-ShowScons`, `-UseClang`, `-LowMemory`, and `-DryRun` switches.

Purpose:

- Avoid memory and disk contention from `--jobs=32` on this large PyQt6/VisPy/SciPy/pypylon standalone build.
- Reduce the number of generated C files and avoid compiling unused test/example modules.
- Make it easier to diagnose slow final C compilation or link stages with `-ShowScons`.

Validation:

- Ran `scripts/package_nuitka_py313.ps1 -DryRun` successfully and confirmed the optimized Nuitka command expands correctly.

Follow-up fix:

- Removed the `mpl_toolkits` nofollow rule because Nuitka's Matplotlib plugin owns that module decision and reports a conflict when the user command overrides it.
- Added a packaging lock and existing-process check so duplicate FRHEED Nuitka builds do not run at the same time and compete for CPU/RAM during the 99.9% backend stage.
- Changed frozen UI loading to use the packaged `gui/FRHEED.ui` file directly and removed `--include-module=FRHEED_ui`, avoiding the 22 MB generated `module.FRHEED_ui.c` compile unit that was dominating the 99.9% Zig stage.
- Stopped the stale long-running Nuitka/Zig build that was still using the old `--jobs=32 --include-module=FRHEED_ui` command.
- Re-ran `-DryRun` and confirmed the active packaging command now uses `--jobs=12` and no longer includes `FRHEED_ui`.
- Tightened the duplicate-build process check to only consider actual `python.exe`, `pythonw.exe`, and `zig.exe` build processes, avoiding false positives from wrapper PowerShell commands.
- Removed the `--nofollow-import-to=*.testing` rule because it excludes `numpy.testing`, which SciPy/NumPy can touch during startup in the packaged app.
- Added `expat.dll` and `libexpat.dll` from the conda environment to the Nuitka data-file list so `pyexpat.pyd` can load when PyQt6 `uic.loadUiType(...)` parses the packaged `.ui` file.
- Copied those DLLs into the existing `FRHEED.dist` for immediate validation.
- Smoke-tested the built `FRHEED.exe`; it stayed running past startup and reached the normal no-camera GUI path without the expat traceback.


## Pre-allocated NumPy Array Memory Pool Optimization

Date: 2026-05-13

Problem:

- Long-running plots with millions of data points caused severe frame rate drops and CPU bottlenecking over hours of execution.
- The root cause was the usage of native Python list.append(...) for self.shapes[col]['time'] and data. Multiple million-item list conversions via 
p.asarray(...) each frame became extremely slow (O(N) operation).

Implemented:

- Added a FloatArrayBuffer class in modules/utils.py that relies on pre-allocated NumPy 
p.empty buffers.
- Uses a capacity-doubling strategy when full instead of incremental reallocations, drastically minimizing overhead.
- Provided an __array__ hook enabling zero-copy views into the data buffer for 
p.asarray(...), completely bypassing list conversion.
- Replaced [] for 'time' and 'data' in modules/build.py with instances of utils.FloatArrayBuffer().
- Updated modules/guifuncs.py to use .clear() instead of reassigning new lists (= []).
- Handled inter-process payload extraction using fast-path 
p.array(..., copy=True) instead of list(), reducing serialization/copy bottlenecks for the FFT jobs.

Purpose:

- Eliminate the hidden but massive O(N) list-to-array conversion cost per frame.
- Provide mathematically constant/smooth frame rates during extended acquisitions (lasting hours).

Changed files:

- modules/utils.py
- modules/build.py
- modules/guifuncs.py
