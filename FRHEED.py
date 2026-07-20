# -*- coding: utf-8 -*-
'''
FRHEED
Author: Elliot Young
'''

import os
import sys
import time
import datetime
import traceback
import multiprocessing as mp

from loguru import logger

os.environ.setdefault('QT_API', 'pyqt6')

from modules import i18n, version
from modules.logging_utils import setup_logging

try:
    from modules.ui.dependencies import validate_ui_dependencies
    validate_ui_dependencies()
except Exception as exc:
    ModernUi = None
    MODERN_UI_IMPORT_ERROR = exc
else:
    # Import UI-dependent business modules only after the Fluent namespace and
    # exact package versions have been validated.
    from modules import cameras, utils, build, guifuncs, mpl_compat
    from modules.ui.guided_tour import GuidedTourController
    from modules.ui.log_viewer import GuiLogController
    from modules.ui.modern_main import ModernUi
    from modules.ui.system_notifications import SystemNotificationController
    MODERN_UI_IMPORT_ERROR = None
from modules.qt_compat import (
    QApplication,
    QMainWindow,
    QMessageBox,
    QObject,
    QRunnable,
    QTimer,
    QThreadPool,
    pyqtSlot,
    pyqtSignal,
)

# =============================================================================
# IMPORTANT: Import compiled resources
# resources_rc.py is kept as a PyQt6-compatible generated resource module.
# =============================================================================
try:
    import resources_rc
except ImportError:
    logger.warning("resources_rc.py not found. Icons may be missing.")

# Give Windows 10 information so it can set the taskbar icon correctly
app_id = 'FRHEED.FRHEED.FRHEED.FRHEED'
if sys.platform.startswith('win'):
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        logger.info("Unable to set Windows app user model ID.")

class FRHEED(QMainWindow):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        if ModernUi is None:
            message = (
                'The modern FRHEED UI dependencies could not be imported.\n\n'
                f'{type(MODERN_UI_IMPORT_ERROR).__name__}: {MODERN_UI_IMPORT_ERROR}\n\n'
                'Install the platform requirements with uv and restart FRHEED.'
            )
            QMessageBox.critical(self, 'FRHEED UI dependency error', message)
            raise RuntimeError(message) from MODERN_UI_IMPORT_ERROR

        self.app = app or QApplication.instance()
        if self.app is None:
            raise RuntimeError('QApplication instance is required')
        self.logController = getattr(self.app, 'frheedLogController', None)
        self.configfile, self.config = utils.getConfig()
        i18n.set_language(self.config['Default'].get('language', i18n.DEFAULT_LANGUAGE))

        ModernUi().setupUi(self)
        self.setWindowTitle(version.display_title())
        self.show()
        
        # Build components of UI that don't depend on camera selection
        build.core_ui(self)
        
        # Set base location if it doesn't exist
        configured_basepath = self.config['Default'].get('path', '')
        if (
            not utils.is_valid_directory_path(configured_basepath)
            or not os.path.exists(configured_basepath)
        ):
            utils.setBasepath(self)
            
        # Check config options for base save location
        self.basepath = self.config['Default'].get('path', '')
        
        # Check to make sure the basepath is valid
        test = os.path.join(self.basepath, '')
        if not utils.is_valid_directory_path(test):
            utils.setBasepath(self)
            
        # Check to make sure the user directory is valid and exists
        self.user = self.config['Default'].get('user', '')
        test = os.path.join(self.basepath, self.user, '')
        if self.user == '' or not utils.is_valid_directory_path(test):
            utils.setUser(self, changesample = False)
        elif not os.path.exists(test):
            os.makedirs(test, exist_ok=True)
        self.user = self.config['Default'].get('user', getattr(self, 'user', ''))
            
        # Check to make sure the sample directory is valid and exists
        self.sample = self.config['Default'].get('sample', '')
        test = os.path.join(self.basepath, self.user, self.sample, '')
        if self.sample == '' or not utils.is_valid_directory_path(test):
            utils.setSample(self)
        elif not os.path.exists(test):
            os.makedirs(test, exist_ok=True)
        self.sample = self.config['Default'].get('sample', getattr(self, 'sample', ''))
        
        # Set the path that collected data will be saved into
        self.activepath = os.path.join(self.basepath, self.user, self.sample, '')
        utils.refreshPathState(self)
        logger.info("Base directory: {}", self.basepath)
        
        # Update user and sample text
        self.sampleLabel.setText(self.sample)
        self.userLabel.setText(self.user)
        
        # Set up the default colormap
        try:
            self.cmap = mpl_compat.get_cmap(self.config['Default']['colormap'])
        except Exception:
            logger.exception("Failed to load configured colormap. Falling back to gist_gray.")
            self.cmap = mpl_compat.get_cmap('gist_gray')
        guifuncs.updateColormapSelection(self, self.cmap.name)
        
        # No camera selected by default
        self.camtype = None
        self.cam = None
        self.system = None
        self.usb_cam = None
        self.cam_list = None
        self.HIK_cam = None
        
        self.camtype, self.cam = cameras.autoConnect()
        if self.camtype == 'Basler':
            logger.success("Basler camera selected.")
            self.system = self.cam
        elif cameras.normalize_camera_type(self.camtype) == 'HikRobotPoE':
            logger.success("HikRobot PoE camera selected.")
        elif self.camtype == 'HikRobotUSB':
            logger.success("HikRobot USB camera selected.")
        elif self.camtype == 'USB':
            logger.success("USB camera selected.")
            self.usb_cam = self.cam
        else:
            logger.warning("No camera detected. Starting GUI without live stream.")
        
        # Build camera-related components of the UI
        build.camera_ui(self)
        
        # Build the main menu
        build.mainmenu(self, self.system)
        
        # Create threadpool
        self.threadpool = QThreadPool()
        self.threadpool.setMaxThreadCount(os.cpu_count())
        maxthreads = self.threadpool.maxThreadCount()
        logger.info("Maximum number of threads: {}", maxthreads)
              
        # Start displaying the camera feed when a camera is available
        if self.cam is not None and self.camtype is not None:
            self.frame_thread()
        else:
            self.camerastatus.setText(i18n.tr('No camera detected'))
            self.fpsstatus.setText('FPS: ')

        self.guidedTour = GuidedTourController(self)
        self.retranslateUi()
        QTimer.singleShot(650, self.guidedTour.startIfNeeded)

    def changeLanguage(self, language_code):
        language_code = i18n.set_language(language_code)
        if hasattr(self, 'config') and hasattr(self, 'configfile'):
            self.config['Default']['language'] = language_code
            utils.writeConfig(self.configfile, self.config)
        self.retranslateUi()

    def setSystemNotificationsEnabled(self, enabled):
        self.config['Default']['system_notifications'] = (
            'true' if enabled else 'false'
        )
        try:
            utils.writeConfig(self.configfile, self.config)
        except Exception:
            logger.exception("Failed to save the system notification preference.")

    def requestSystemNotificationPermission(self):
        if getattr(self, 'closing', False):
            return
        controller = getattr(self, 'systemNotificationController', None)
        if controller is None:
            return
        guided_tour = getattr(self, 'guidedTour', None)
        if guided_tour is not None and guided_tour.isActive():
            QTimer.singleShot(1000, self.requestSystemNotificationPermission)
            return
        if not controller.permission_request_is_needed():
            return
        guifuncs.showInAppOperationNotice(
            self,
            i18n.tr('Enable system notifications'),
            i18n.tr(
                'FRHEED uses system notifications for capture, analysis, and camera status updates.'
            ),
            level='info',
            duration=5000,
        )
        QTimer.singleShot(600, controller.request_permission)

    def retranslateUi(self):
        i18n.retranslate_widget_tree(self)
        i18n.sync_language_menu(self)
        for name in ('livePlotAxes', 'fftPlotAxes'):
            plot = getattr(self, name, None)
            if plot is not None and hasattr(plot, 'retranslate'):
                plot.retranslate()
        if hasattr(self, 'streamToggleButton'):
            guifuncs.updateStreamToggleButton(self)
        if hasattr(self, 'fpsstatus'):
            guifuncs.updateStatusFpsText(self)
        guided_tour = getattr(self, 'guidedTour', None)
        if guided_tour is not None:
            guided_tour.retranslate()
        notification_controller = getattr(
            self,
            'systemNotificationController',
            None,
        )
        if notification_controller is not None:
            notification_controller.retranslate()
        responsive = getattr(self, 'responsiveUi', None)
        if responsive is not None:
            responsive.applyNow(force=True)
        self.updateWindowTitle()

    def updateWindowTitle(self):
        basepath = getattr(self, 'basepath', '') or ''
        if basepath:
            display_path = os.path.normpath(os.path.abspath(os.path.expanduser(basepath)))
        else:
            display_path = i18n.tr('No base directory')
        self.setWindowTitle(f'{version.display_title()} [{display_path}]')
        path_label = getattr(self, 'activePathLabel', None)
        if path_label is not None:
            path_label.setText(display_path)
        
    def frame_thread(self):
        if getattr(self, 'running', False):
            return
        if self.cam is None and not self.enableSimulationButton.isChecked():
            self.running = False
            self.camerastatus.setText(i18n.tr('No camera detected'))
            return
        self.running = True
        pipeline_token = guifuncs.startFramePipeline(self)

        capture_worker = Worker(guifuncs.captureLoop, self, pipeline_token=pipeline_token)
        display_worker = Worker(guifuncs.displayLoop, self, pipeline_token=pipeline_token)
        display_worker.signals.renderframe.connect(self.handle_render_result)
        capture_worker.signals.recframe.connect(self.save_video)
        capture_worker.signals.plotframe.connect(self.calc_thread)
        capture_worker.signals.capturestats.connect(self.handle_capture_stats)
        self.frame_workers = [capture_worker, display_worker]
        self.threadpool.start(capture_worker)
        self.threadpool.start(display_worker)
        
    def update_pixmap(self):
        if self.qim is not None:
            self.cameraViewport.set_frame(
                self.qim,
                source_shape=self.frame_source_shape,
            )

    def handle_render_result(self, result):
        guifuncs.applyRenderResult(self, result)

    def handle_capture_stats(self, fps):
        guifuncs.noteCaptureFps(self, fps)
        
    def finished_notice(self, **kwargs):
        return
        
    def calc_thread(self, frame):
        guifuncs.enqueuePlotFrame(self, frame)
        
    def plot_thread(self, **kwargs):
        guifuncs.startPlotTimer(self)
        
    def append_plot_points(self, payload):
        if not self.plotting or not self.liveplotButton.isChecked():
            return
        t = payload.get('t')
        updated = False
        for col, value in payload.get('points', {}).items():
            if col in self.shapes:
                self.shapes[col]['time'].append(t)
                self.shapes[col]['data'].append(value)
                updated = True
        if updated:
            metadata_keys = (
                'source_frame_id',
                'camera_frame_id',
                'timestamp_wall',
                'timestamp_monotonic',
                'camera_timestamp_raw',
                'camera_timestamp_seconds',
                'camera_type',
                'camera_serial',
                'pixel_format',
                'metadata',
            )
            frame_metadata = {key: payload.get(key) for key in metadata_keys if key in payload}
            if frame_metadata:
                if not hasattr(self, 'plot_frame_metadata'):
                    self.plot_frame_metadata = []
                self.plot_frame_metadata.append(frame_metadata)
            guifuncs.notePlotDataFrame(self)
        
    def fft_thread(self):
        guifuncs.scheduleFFT(self)
        
    def grab_frame(self):
        worker = Worker(guifuncs.captureImage, self)
        worker.signals.result.connect(self.handle_capture_result)
        self.threadpool.start(worker)

    def handle_capture_result(self, filename):
        if not filename:
            return
        guifuncs.showOperationNotice(
            self,
            'Frame saved',
            'Image saved as {filename}',
            level='success',
            filename=filename,
        )
        
    def save_video(self, frame):
        # Write the frame to file
        if self.writer is None:
            logger.info("Skipping video frame write because recorder is not initialized.")
            return
        try:
            self.writer.write(frame)
        except Exception:
            logger.exception("Failed to write video frame.")
            return
        guifuncs.noteVideoFrameWritten(self)
        
        # Show the recording time in the statusbar
        if self.recording:
            rectime = (time.time() - self.recstart)
            disptime = str(datetime.timedelta(seconds=rectime))[:-5]
            i18n.set_text(
                self.mainstatus,
                'Current recording duration: {duration}',
                duration=disptime,
            )
      
    def alarm_thread(self):
        if not self.beeping:
            self.beeping = True
            worker = Worker(utils.playAlarm, self)
            self.threadpool.start(worker)
        
    def resizeEvent(self, event):
        super().resizeEvent(event)
        viewport = getattr(self, 'cameraViewport', None)
        if viewport is not None:
            viewport.position_overlay_button()

    def closeEvent(self, event, **kwargs):
        if getattr(self, 'closing', False):
            if hasattr(event, 'accept'):
                event.accept()
            return

        guided_tour = getattr(self, 'guidedTour', None)
        if guided_tour is not None:
            guided_tour.shutdown()
        self.closing = True
        notification_controller = getattr(
            self,
            'systemNotificationController',
            None,
        )
        if notification_controller is not None:
            notification_controller.shutdown()
        self.beeping = False
        self.running = False
        guifuncs.stopFramePipeline(self)
        self.plotting = False
        self.plot_analysis_active = False
        guifuncs.stopPlotTimer(self)
        guifuncs.stopPlotProcess(self)
        guifuncs.stopFFTTimer(self)
        guifuncs.stopFFTProcess(self)
        if self.recording:
            self.recording = False
            try:
                if self.writer is not None and self.writer.isOpened():
                    self.writer.release()
                    logger.success("Released video writer.")
            except Exception:
                logger.exception("Failed to release video writer.")
            finally:
                self.writer = None
                self.vidname = None
        if getattr(self, 'raw_recording', False) or getattr(self, 'raw_recorder', None) is not None:
            guifuncs.stopRawSequence(self, quiet=True)
        try:
            if self.camtype == 'Basler':
                cameras.Basler().disconnect(self.cam)
            elif cameras.normalize_camera_type(self.camtype) == 'HikRobotPoE':
                cameras.HikRobot().disconnect(self.cam)
            elif self.camtype == 'HikRobotUSB':
                cameras.HikRobotUSB().disconnect(self.cam)
            elif self.camtype == 'USB':
                cameras.USB().disconnect(self.cam)
        except Exception:
            logger.exception("Failed to disconnect camera during shutdown.")
        self.threadpool.clear()
        self.threadpool.waitForDone(3000)
        if hasattr(event, 'accept'):
            event.accept()
        logger.info("Exiting application.")
        self.app.quit()
        
class WorkerSignals(QObject):
    ready = pyqtSignal()
    renderframe = pyqtSignal(object)
    plotready = pyqtSignal()
    recframe = pyqtSignal(object)
    plotframe = pyqtSignal(object)
    capturestats = pyqtSignal(object)
    plotdata = pyqtSignal(object)
    finished = pyqtSignal()
    error = pyqtSignal(tuple)
    result = pyqtSignal(object)
  
class Worker(QRunnable):
    def __init__(self, fn, *args, **kwargs):
        super(Worker, self).__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()
        
        self.kwargs['ready'] = self.signals.ready
        self.kwargs['renderframe'] = self.signals.renderframe
        self.kwargs['recframe'] = self.signals.recframe
        self.kwargs['plotframe'] = self.signals.plotframe
        self.kwargs['capturestats'] = self.signals.capturestats
        self.kwargs['plotdata'] = self.signals.plotdata
        self.kwargs['finished'] = self.signals.finished
        self.kwargs['error'] = self.signals.error
        self.kwargs['plotready'] = self.signals.plotready
        
    @pyqtSlot()
    def run(self):
        parent = self.args[0] if self.args else None

        def parent_closing():
            return getattr(parent, 'closing', False)

        def emit_signal(name, *args):
            try:
                signal = getattr(self.signals, name)
            except RuntimeError as error:
                if guifuncs.isQtDeletedError(error):
                    return False
                raise
            return guifuncs.safeSignalEmit(signal, *args)

        try:
            self.running = True
            result = self.fn(*self.args, **self.kwargs)
        except Exception as error:
            if parent_closing():
                return
            if guifuncs.isQtDeletedError(error):
                return
            exctype, value = sys.exc_info()[:2]
            logger.exception("Worker execution failed.")
            emit_signal('error', (exctype, value, traceback.format_exc()))
        else:
            if not parent_closing():
                emit_signal('result', result)
        finally:
            if not parent_closing():
                emit_signal('finished')

def main():
    mp.freeze_support()
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName('FRHEED')
    app.setOrganizationName('FRHEED')
    if MODERN_UI_IMPORT_ERROR is not None:
        message = (
            'The modern FRHEED UI dependencies could not be imported.\n\n'
            f'{type(MODERN_UI_IMPORT_ERROR).__name__}: {MODERN_UI_IMPORT_ERROR}\n\n'
            'Install the platform requirements with uv and restart FRHEED.'
        )
        logger.error(message.replace('\n', ' '))
        QMessageBox.critical(None, 'FRHEED UI dependency error', message)
        return 1

    log_dir = utils.getLogPath()
    try:
        setup_logging(log_dir)
    except Exception as exc:
        QMessageBox.critical(
            None,
            'FRHEED logging error',
            'FRHEED could not initialize its log files.\n\n'
            f'{type(exc).__name__}: {exc}\n\n'
            f'Log folder: {log_dir}',
        )
        return 1
    frozen_app = utils.isFrozenApp()
    log_controller = GuiLogController(
        app,
        log_dir=log_dir,
        aggregate_errors=frozen_app,
    )
    notification_controller = None
    app.frheedLogController = log_controller
    logger.success("Logging initialized.")
    logger.info("FRHEED version: {}", version.display_version())
    try:
        window = FRHEED(app)
        log_controller.set_parent_window(window)
    except Exception as exc:
        log_controller.error_popups_enabled = False
        logger.exception("FRHEED startup failed.")
        QMessageBox.critical(
            None,
            "FRHEED startup failed",
            "FRHEED could not finish startup.\n\n"
            f"{type(exc).__name__}: {exc}\n\n"
            f"Logs: {utils.getLogPath()}",
        )
        log_controller.shutdown()
        return 1

    if not frozen_app:
        window.actionSystemNotifications.setVisible(False)
        window.actionTestSystemNotification.setVisible(False)
        window.notificationMenuSeparatorAfter.setVisible(False)
    else:
        try:
            notifications_enabled = window.config['Default'].getboolean(
                'system_notifications',
                fallback=True,
            )
            notification_controller = SystemNotificationController(
                app,
                enabled=notifications_enabled,
            )
            app.frheedSystemNotificationController = notification_controller
            notification_controller.set_parent_window(window)
            notification_controller.set_log_callback(log_controller.show_log_window)
            notification_controller.set_in_app_callback(
                lambda title, content, level, duration: (
                    guifuncs.showInAppOperationNotice(
                        window,
                        title,
                        content,
                        level=level,
                        duration=duration,
                    )
                )
            )
            notification_controller.bind_file_actions(
                window.actionSystemNotifications,
                window.actionTestSystemNotification,
            )
            notification_controller.enabledChanged.connect(
                window.setSystemNotificationsEnabled
            )
            log_controller.set_notification_controller(notification_controller)
            notification_controller.permissionRequestNeeded.connect(
                window.requestSystemNotificationPermission
            )
            QTimer.singleShot(
                1200,
                lambda: notification_controller.refresh_permission(force=True),
            )
        except Exception as exc:
            logger.warning("System notifications are unavailable: {}", exc)
            window.actionSystemNotifications.setChecked(False)
            window.actionSystemNotifications.setEnabled(False)
            window.actionTestSystemNotification.setEnabled(False)
    try:
        return app.exec()
    finally:
        if notification_controller is not None:
            notification_controller.shutdown()
        log_controller.shutdown()

if __name__ == '__main__':
    raise SystemExit(main())
