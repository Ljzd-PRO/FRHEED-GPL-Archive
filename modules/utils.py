# -*- coding: utf-8 -*-
'''
FRHEED

This is a real-time RHEED (Reflection High Energy Electron Diffraction)
analysis program designed for use with USB or FLIR GigE cameras.

Author: Elliot Young
        elliot.young1996@gmail.com
        
    Formerly:
        Materials Department
        University of California, Santa Barbara
        Chris Palmstrøm Research Group
        ecyoung@ucsb.edu

Originally created October 2018.

Github: https://github.com/ecyoung3/FRHEED

'''

# =============================================================================
#
# This module is used to set or change the base directory for FRHEED.
#
# =============================================================================

import os
import sys
import configparser
import getpass
import pathvalidate
import shutil
import subprocess
import tempfile
import threading
from . import fastplot_compat as pg
from .fastplot_compat import PlotWidget
import math
import numpy as np
from numpy.linalg import norm
import time

try:
    import winsound
except ImportError:
    winsound = None

from . import guifuncs, i18n
from .qt_compat import QtWidgets, QtGui, QtCore
from .ui.dialogs import prompt_validated_text
from .ui.theme import TOKENS
from loguru import logger

APP_NAME = 'FRHEED'
CONFIG_ENV = 'FRHEED_CONFIG_FILE'
CONFIG_DIR_ENV = 'FRHEED_CONFIG_DIR'
DATA_DIR_ENV = 'FRHEED_DATA_DIR'
LOG_DIR_ENV = 'FRHEED_LOG_DIR'


def getAppPath():
    """Returns the base application path, handling both dev and frozen (.exe) modes."""
    if isFrozenApp():
        executable_dir = os.path.dirname(os.path.abspath(sys.executable))
        if sys.platform == 'darwin':
            bundle_resources = os.path.abspath(
                os.path.join(executable_dir, os.pardir, 'Resources')
            )
            if os.path.isdir(bundle_resources):
                return bundle_resources

        # PyInstaller 6 one-folder bundles place data below _MEIPASS; Nuitka
        # standalone keeps it next to the executable.
        bundle_root = getattr(sys, '_MEIPASS', '')
        if bundle_root and os.path.isdir(bundle_root):
            return os.path.abspath(bundle_root)
        return executable_dir
    else:
        # If running as a script, we assume utils.py is in <root>/modules/utils.py
        # So we go up two levels to get to <root>
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def getAppResourcePath(*parts):
    """Resolve an application asset across source and frozen bundle layouts."""
    relative_path = os.path.join(*(os.fspath(part) for part in parts))
    if os.path.isabs(relative_path):
        raise ValueError('Application resource paths must be relative')

    roots = []

    def add_root(path):
        if path:
            normalized = os.path.abspath(os.fspath(path))
            if normalized not in roots:
                roots.append(normalized)

    add_root(getAppPath())
    if isFrozenApp():
        executable_dir = os.path.dirname(os.path.abspath(sys.executable))
        add_root(getattr(sys, '_MEIPASS', ''))
        if sys.platform == 'darwin':
            add_root(os.path.join(executable_dir, os.pardir, 'Resources'))
        # Nuitka app bundles historically placed root data beside the binary.
        add_root(executable_dir)

    candidates = [os.path.join(root, relative_path) for root in roots]
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return candidates[0]


def isFrozenApp():
    # PyInstaller sets sys.frozen, while Nuitka intentionally exposes the
    # module-level __compiled__ marker instead.
    return bool(
        getattr(sys, 'frozen', False)
        or globals().get('__compiled__') is not None
    )


def get_pathvalidate_platform():
    if sys.platform.startswith('win'):
        return 'Windows'
    if sys.platform == 'darwin':
        return 'macOS'
    if sys.platform.startswith('linux'):
        return 'Linux'
    return 'POSIX'


def is_valid_directory_path(path):
    if not path:
        return False
    try:
        return pathvalidate.is_valid_filepath(
            os.fspath(path),
            platform=get_pathvalidate_platform(),
        )
    except Exception as exc:
        logger.debug("Path validation failed for {}: {}: {}", path, type(exc).__name__, exc)
        return False


def is_valid_path_component(name):
    if not name or name in ('.', '..'):
        return False
    if '/' in name or '\\' in name:
        return False
    try:
        return pathvalidate.is_valid_filename(
            name,
            platform=get_pathvalidate_platform(),
        )
    except Exception as exc:
        logger.debug("Name validation failed for {}: {}: {}", name, type(exc).__name__, exc)
        return False


def getDefaultUserName():
    try:
        user = getpass.getuser()
    except Exception:
        user = ''
    user = user or os.environ.get('USER') or os.environ.get('USERNAME') or 'user'
    if is_valid_path_component(user):
        return user
    sanitized = pathvalidate.sanitize_filename(
        user,
        platform=get_pathvalidate_platform(),
    )
    sanitized = sanitized.replace('/', '').replace('\\', '').strip()
    return sanitized if is_valid_path_component(sanitized) else 'user'


def _standard_path(location):
    try:
        path = QtCore.QStandardPaths.writableLocation(location)
    except Exception:
        path = ''
    return path or ''


def getUserConfigDir():
    override = os.environ.get(CONFIG_DIR_ENV)
    if override:
        return os.path.abspath(os.path.expanduser(override))

    if sys.platform.startswith('win'):
        base = os.environ.get('APPDATA') or os.path.join(
            os.path.expanduser('~'),
            'AppData',
            'Roaming',
        )
    elif sys.platform == 'darwin':
        base = os.path.join(
            os.path.expanduser('~'),
            'Library',
            'Application Support',
        )
    else:
        base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(
            os.path.expanduser('~'),
            '.config',
        )
    return os.path.join(base, APP_NAME)


def getLogPath():
    override = os.environ.get(LOG_DIR_ENV)
    if override:
        return os.path.abspath(os.path.expanduser(override))

    if sys.platform.startswith('win'):
        base = os.environ.get('LOCALAPPDATA') or os.environ.get('APPDATA')
        if not base:
            base = os.path.join(os.path.expanduser('~'), 'AppData', 'Local')
        return os.path.join(base, APP_NAME, 'logs')
    if sys.platform == 'darwin':
        return os.path.join(os.path.expanduser('~'), 'Library', 'Logs', APP_NAME)

    base = os.environ.get('XDG_STATE_HOME') or os.path.join(
        os.path.expanduser('~'),
        '.local',
        'state',
    )
    return os.path.join(base, APP_NAME, 'logs')


def getDefaultDataPath():
    override = os.environ.get(DATA_DIR_ENV)
    if override:
        return os.path.abspath(os.path.expanduser(override))

    documents = _standard_path(QtCore.QStandardPaths.StandardLocation.DocumentsLocation)
    base = documents or os.path.expanduser('~')
    return os.path.join(base, APP_NAME)


def _defaultConfigText():
    return """
[Default]
camera_type = 
language = en_US
guided_tour_version = 0
system_notifications = true
hikrobot_serial = 
hikrobot_ip = 
hikrobot_host_ip =
hikrobot_usb_serial =
hikrobot_poe_exposure =
hikrobot_poe_gain =
hikrobot_poe_gamma =
hikrobot_poe_blacklevel =
hikrobot_usb_exposure =
hikrobot_usb_gain =
hikrobot_usb_gamma =
hikrobot_usb_blacklevel =
path = 
colormap = gist_gray
display_max_fps = 0
user = 
sample = 
flir_gamma = 0.6
flir_blacklevel = 0.0
flir_gain = 25.0
flir_exposure = 3500
usb_exposure = -4

[Profile 1]
profile_name = Profile 1
colormap = gist_gray
inverted = False
usb_exposure = -4
flir_exposure = 5000
flir_gamma = 0.6
flir_blacklevel = 0.0
flir_gain = 25.0
hikrobot_poe_exposure =
hikrobot_poe_gain =
hikrobot_poe_gamma =
hikrobot_poe_blacklevel =
hikrobot_usb_exposure =
hikrobot_usb_gain =
hikrobot_usb_gamma =
hikrobot_usb_blacklevel =

[Profile 2]
profile_name = Profile 2
colormap = gist_gray
inverted = False
usb_exposure = -4
flir_exposure = 5000
flir_gamma = 0.6
flir_blacklevel = 0.0
flir_gain = 25.0
hikrobot_poe_exposure =
hikrobot_poe_gain =
hikrobot_poe_gamma =
hikrobot_poe_blacklevel =
hikrobot_usb_exposure =
hikrobot_usb_gain =
hikrobot_usb_gamma =
hikrobot_usb_blacklevel =

[Profile 3]
profile_name = Profile 3
colormap = gist_gray
inverted = False
usb_exposure = -4
flir_exposure = 5000
flir_gamma = 0.6
flir_blacklevel = 0.0
flir_gain = 25.0
hikrobot_poe_exposure =
hikrobot_poe_gain =
hikrobot_poe_gamma =
hikrobot_poe_blacklevel =
hikrobot_usb_exposure =
hikrobot_usb_gain =
hikrobot_usb_gamma =
hikrobot_usb_blacklevel =
"""


def _defaultConfig():
    config = configparser.ConfigParser()
    config.read_string(_defaultConfigText())
    return config


def _ensureConfigDefaults(config):
    changed = False
    defaults = _defaultConfig()
    for section in defaults.sections():
        if not config.has_section(section):
            config.add_section(section)
            changed = True
        for key, value in defaults[section].items():
            if not config.has_option(section, key):
                config.set(section, key, value)
                changed = True
    return changed


def _ensureRuntimeDefaults(config):
    changed = False
    default = config['Default']

    basepath = default.get('path', '')
    if not is_valid_directory_path(basepath):
        default['path'] = getDefaultDataPath()
        changed = True

    user = default.get('user', '')
    if not is_valid_path_component(user):
        default['user'] = getDefaultUserName()
        changed = True

    sample = default.get('sample', '')
    if sample and not is_valid_path_component(sample):
        default['sample'] = ''
        changed = True

    language = i18n.normalize_language(default.get('language', ''))
    if default.get('language', '') != language:
        default['language'] = language
        changed = True

    return changed


def _resolveConfigPath(configname):
    override = os.environ.get(CONFIG_ENV)
    if override:
        return os.path.abspath(os.path.expanduser(override))

    if os.path.isabs(configname):
        return configname

    app_config_path = os.path.join(getAppPath(), configname)
    if not isFrozenApp():
        return app_config_path

    return os.path.join(getUserConfigDir(), configname)


def writeConfig(configfile, config):
    configfile = os.path.abspath(configfile)
    config_dir = os.path.dirname(configfile)
    os.makedirs(config_dir, exist_ok=True)
    file_descriptor, temporary_path = tempfile.mkstemp(
        prefix=f'.{os.path.basename(configfile)}.',
        suffix='.tmp',
        dir=config_dir,
        text=True,
    )
    try:
        with os.fdopen(file_descriptor, 'w', encoding='utf-8', newline='\n') as cfg:
            file_descriptor = None
            config.write(cfg)
            cfg.flush()
            os.fsync(cfg.fileno())
        os.replace(temporary_path, configfile)
    finally:
        if file_descriptor is not None:
            os.close(file_descriptor)
        if os.path.exists(temporary_path):
            os.unlink(temporary_path)


def _readConfig(config_path):
    config = configparser.ConfigParser()
    with open(config_path, 'r', encoding='utf-8-sig') as stream:
        config.read_file(stream)
    return config


def _backupInvalidConfig(config_path):
    timestamp = time.strftime('%Y%m%d-%H%M%S')
    backup_path = f'{config_path}.invalid-{timestamp}'
    suffix = 1
    while os.path.exists(backup_path):
        backup_path = f'{config_path}.invalid-{timestamp}-{suffix}'
        suffix += 1
    try:
        os.replace(config_path, backup_path)
    except OSError as exc:
        logger.warning(
            "Unable to back up invalid config {}: {}: {}",
            config_path,
            type(exc).__name__,
            exc,
        )
        return ''
    logger.warning("Invalid config backed up to {}", backup_path)
    return backup_path


def refreshPathState(parent):
    default = parent.config['Default']
    parent.basepath = default.get('path', getattr(parent, 'basepath', ''))
    parent.user = default.get('user', getattr(parent, 'user', ''))
    parent.sample = default.get('sample', getattr(parent, 'sample', ''))
    if parent.basepath and parent.user and parent.sample:
        parent.activepath = os.path.join(parent.basepath, parent.user, parent.sample, '')
    elif parent.basepath:
        parent.activepath = os.path.join(parent.basepath, '')
    if hasattr(parent, 'updateWindowTitle'):
        parent.updateWindowTitle()


def getConfig(configname: str = 'config.ini'):
    config_path = _resolveConfigPath(configname)
    app_config_path = os.path.join(getAppPath(), configname)

    config_exists = os.path.exists(config_path)
    source_path = config_path if config_exists else ''
    if not source_path and config_path != app_config_path and os.path.exists(app_config_path):
        # Upgrade from releases that incorrectly stored config.ini beside the
        # executable. Read it as a template, then write a fresh user-owned file.
        source_path = app_config_path

    config = _defaultConfig()
    load_failed = False
    if source_path:
        try:
            config = _readConfig(source_path)
        except (OSError, UnicodeError, configparser.Error) as exc:
            load_failed = True
            logger.warning(
                "Unable to read config {}: {}: {}. Restoring defaults.",
                source_path,
                type(exc).__name__,
                exc,
            )
            if source_path == config_path and os.path.exists(config_path):
                _backupInvalidConfig(config_path)
            config = _defaultConfig()

    defaults_changed = _ensureConfigDefaults(config)
    runtime_changed = _ensureRuntimeDefaults(config)
    if (
        not config_exists
        or source_path != config_path
        or load_failed
        or defaults_changed
        or runtime_changed
    ):
        writeConfig(config_path, config)
    return config_path, config

def setBasepath(parent, change: bool = False):
    parent.basepath = parent.config['Default'].get('path', '')
    user = parent.config['Default'].get('user', '')
    sample = parent.config['Default'].get('sample', '')

    if not is_valid_directory_path(parent.basepath):
        parent.basepath = getDefaultDataPath()

    if change:
        QtWidgets.QMessageBox.warning(
            parent,
            i18n.tr('Notice'),
            i18n.tr('Please select a base directory for saving files.'),
        )
        parent.basepath = QtWidgets.QFileDialog.getExistingDirectory(None,
                                                       i18n.tr('Select Base Directory'),
                                                       parent.basepath)
        if parent.basepath == '':
            parent.close()
            parent.app.quit()
            sys.exit()

    if not os.path.exists(parent.basepath):
        os.makedirs(parent.basepath, exist_ok=True)

    parent.config['Default']['path'] = parent.basepath
    writeConfig(parent.configfile, parent.config)
            
    # Set base path to config
    userpath = os.path.join(parent.basepath, user, '')
    samplepath = os.path.join(userpath, sample, '')
    if user == '' or not is_valid_path_component(user):
        setUser(parent, False)
        user = parent.config['Default'].get('user', '')
        userpath = os.path.join(parent.basepath, user, '')
        samplepath = os.path.join(userpath, sample, '')
    elif not os.path.exists(userpath):
        os.makedirs(userpath, exist_ok=True)

    if not os.path.exists(samplepath) or sample == '':
        setSample(parent)
    writeConfig(parent.configfile, parent.config)
    refreshPathState(parent)
    logger.success('Config file path locations updated.')
    return parent.basepath

def setUser(parent, changesample: bool = True):
    # Make sure the base path exists and set it if it doesn't
    if (
        not is_valid_directory_path(getattr(parent, 'basepath', ''))
        or not os.path.exists(parent.basepath)
    ):
        setBasepath(parent)

    initial_user = parent.config['Default'].get('user', '') or getDefaultUserName()
        
    entry, accepted = prompt_validated_text(
        parent,
        title='Change User',
        label='User name used for the data folder:',
        initial_text=initial_user,
        validator=lambda value: (
            is_valid_path_component(value)
            and is_valid_directory_path(os.path.join(parent.basepath, value, ''))
        ),
        invalid_message='Use a folder-safe user name without path separators.',
        accept_text='Use User',
    )
    
    # Make sure the chosen username is valid
    testpath = os.path.join(parent.basepath, entry, '')
    if accepted and is_valid_path_component(entry) and is_valid_directory_path(testpath):
        userpath = testpath
        parent.user = entry

    # If the username is invalid, retry creation
    elif accepted:
        QtWidgets.QMessageBox.warning(
              parent,
              i18n.tr('Alert'),
              i18n.tr('User name contains invalid characters for folder creation.'))
        setUser(parent, False)
        return
        
    # If no username is entered, exit
    elif is_valid_path_component(getattr(parent, 'user', '')):
        return
    else:
        setUser(parent, False)
        return
    
    userpath = os.path.join(parent.basepath, parent.user, '')
    if not os.path.exists(userpath):
        os.makedirs(userpath, exist_ok=True)
        
    # Update parent variables
    parent.user = entry
    
    # Update user label text
    parent.userLabel.setText(entry)
    
    # Update the config file
    parent.config['Default']['user'] = entry
    writeConfig(parent.configfile, parent.config)
        
    # Run the sample entry dialog if changing samples
    if changesample:
        setSample(parent)
    else:
        sample = parent.config['Default'].get('sample', '')
        if is_valid_path_component(sample):
            samplepath = os.path.join(parent.basepath, parent.user, sample, '')
            if not os.path.exists(samplepath) and is_valid_directory_path(samplepath):
                os.makedirs(samplepath, exist_ok=True)
        refreshPathState(parent)
            
def setSample(parent):
    # Make sure basepath is valid and exists
    if (
        not is_valid_directory_path(getattr(parent, 'basepath', ''))
        or not os.path.exists(parent.basepath)
    ):
        setBasepath(parent)
        
    # Make sure userpath is valid and exists
    userpath = os.path.join(parent.basepath, parent.user, '')
    if (
        not is_valid_path_component(getattr(parent, 'user', ''))
        or not is_valid_directory_path(userpath)
        or not os.path.exists(userpath)
    ):
        setUser(parent, False)
        userpath = os.path.join(parent.basepath, parent.user, '')
        
    initial_sample = parent.config['Default'].get('sample', '')
    entry, accepted = prompt_validated_text(
        parent,
        title='Change Sample',
        label='Sample name used for the data folder:',
        initial_text=initial_sample,
        validator=lambda value: (
            is_valid_path_component(value)
            and is_valid_directory_path(os.path.join(userpath, value, ''))
        ),
        invalid_message='Use a folder-safe sample name without path separators.',
        accept_text='Use Sample',
    )
    testpath = os.path.join(userpath, entry, '')
    if accepted and is_valid_path_component(entry) and is_valid_directory_path(testpath):
        samplepath = testpath
    elif accepted:
        QtWidgets.QMessageBox.warning(
            parent,
            i18n.tr('Alert'),
            i18n.tr('Sample name contains invalid characters for folder creation.'))
        setSample(parent)
        return
        
    elif not accepted and os.path.exists(os.path.join(userpath, 
                                                          parent.sample)):
        return
    elif not accepted:
        setSample(parent)
    else:
        return
            
    # Make the sample directory if it's valid and doesn't already exist
    if not os.path.exists(samplepath) and is_valid_directory_path(samplepath):
        os.makedirs(samplepath, exist_ok=True)
        
    # Update the parent variable
    parent.sample = entry
        
    # Update the sample label text
    parent.sampleLabel.setText(entry)
    
    # Update the config file
    parent.config['Default']['sample'] = parent.sample
    writeConfig(parent.configfile, parent.config)
    refreshPathState(parent)


def openPath(path):
    p = os.path.realpath(os.path.expanduser(path))
    if sys.platform.startswith('win'):
        os.startfile(p)
        return
    if sys.platform == 'darwin':
        subprocess.Popen(['open', p])
        return

    opener = shutil.which('xdg-open')
    if opener is None:
        raise RuntimeError('xdg-open is not available on this Linux system.')
    subprocess.Popen([opener, p])


def openBaseDirectory(parent=None):
    if parent is not None:
        path = getattr(parent, 'basepath', '')
        if not path and hasattr(parent, 'config'):
            path = parent.config['Default'].get('path', '')
    else:
        _configfile, config = getConfig()
        path = config['Default'].get('path', '')

    if not os.path.isdir(path):
        logger.warning("Base directory does not exist: {}", path)
        return
    try:
        openPath(path)
    except Exception as exc:
        logger.warning("Failed to open base directory {}: {}: {}", path, type(exc).__name__, exc)


def openOutputDirectory(parent=None):
    """Open the active sample directory used by screenshots and video files."""
    if parent is not None:
        path = getattr(parent, 'activepath', '')
        if not path and hasattr(parent, 'config'):
            default = parent.config['Default']
            path = os.path.join(
                default.get('path', ''),
                default.get('user', ''),
                default.get('sample', ''),
                '',
            )
    else:
        _configfile, config = getConfig()
        default = config['Default']
        path = os.path.join(
            default.get('path', ''),
            default.get('user', ''),
            default.get('sample', ''),
            '',
        )

    if not is_valid_directory_path(path):
        logger.warning("Output directory is invalid: {}", path)
        if parent is not None:
            QtWidgets.QMessageBox.warning(
                parent,
                i18n.tr('Unable to open directory'),
                i18n.tr('The active screenshot and recording directory is not available.'),
            )
        return False

    try:
        os.makedirs(path, exist_ok=True)
        openPath(path)
        return True
    except Exception as exc:
        logger.warning("Failed to open output directory {}: {}: {}", path, type(exc).__name__, exc)
        if parent is not None:
            QtWidgets.QMessageBox.warning(
                parent,
                i18n.tr('Unable to open directory'),
                i18n.tr('The active screenshot and recording directory is not available.'),
            )
        return False

# Open the current save directory
def openDirectory():
    return openOutputDirectory()

def pythagDist(pt1, pt2):
    [x1, y1], [x2, y2] = [pt1[0], pt1[1]], [pt2[0], pt2[1]]
    dist = math.sqrt((x2-x1)**2 + (y2-y1)**2)
    return dist

def distFromSegment(point: list, segment: list) -> float:
    '''
    This determines if a point is within a certain distance of a line segment.
    Works only for segments that are either vertical or horizontal.
    '''
    # Points which define the line segment
    p1, p2 = segment[0], segment[1]
    x1, y1, x2, y2 = p1[0], p1[1], p2[0], p2[1]
    
    # Compute min/max values
    xmin, xmax = sorted([x1, x2])
    ymin, ymax = sorted([y1, y2])
    
    # The point of interest
    x, y = point[0], point[1]
    
    # Convert points to arrays so we can use the numpy library
    P1, P2 = np.asarray(p1), np.asarray(p2)
    pt = np.asarray(point)
    
    # Calculate the distance from the point in question to each endpoint
    dist1 = math.sqrt((x-x1)**2 + (y-y1)**2)
    dist2 = math.sqrt((x-x2)**2 + (y-y2)**2)
    
    # Determine if the point in question is inside or outisde of the endpoints
    if x1 == x2:
        between = ymin < y < ymax
    elif y1 == y2:
        between = xmin < x < xmax
    
    # Calculate the point's perpendicular distance from the line projection
    # if the point is between the segment endpoints
    if between:
        perpdist = norm(np.cross(P2-P1, P1-pt))/norm(P2-P1)
    else:
        perpdist = min(dist1, dist2)
    
    # Determine which of the computed distances is closest to get the answer
    dist = min(dist1, dist2, perpdist)
    
    return dist
    
def addPlots(axes: object, *args, **kwargs) -> dict:
    plot_options = {
        'antialias': False,
        'skipFiniteCheck': True,
        'clipToView': True,
        'autoDownsample': True,
        'downsampleMethod': 'peak',
    }
    plots = {
        'red':      axes.plot(
                        pen = pg.mkPen((228, 88, 101), width=1), 
                        clear = True,
                        **plot_options),
        'green':    axes.plot(
                        pen = pg.mkPen((155, 229, 100), width=1), 
                        clear = False,
                        **plot_options),
        'blue':     axes.plot(
                        pen = pg.mkPen((0, 167, 209), width=1), 
                        clear = False,
                        **plot_options),
        'orange':   axes.plot(
                        pen = pg.mkPen((244, 187, 71), width=1), 
                        clear = False,
                        **plot_options),
        'purple':   axes.plot(
                        pen = pg.mkPen((125, 43, 155), width=1), 
                        clear = False,
                        **plot_options),
        }
    return plots

def formatPlots(plotwidget, style: str = 'area'):
    plotfont = QtGui.QFontDatabase.systemFont(
        QtGui.QFontDatabase.SystemFont.GeneralFont
    )
    fontstyle = {
        'color': TOKENS.text,
        'font-size': '11pt',
        'font-family': plotfont.family()}
    tickstyle = {'tickTextOffset': 10}
    plotfont.setPixelSize(12)
    plotwidget.setXRange(0, 1, padding=0)
    plotwidget.plotItem.showGrid(True, False, 0.05)
    plotwidget.plotItem.getAxis('bottom').tickFont = plotfont
    plotwidget.plotItem.getAxis('bottom').setStyle(**tickstyle)
    plotwidget.setContentsMargins(0, 4, 10, 0)
    for axis in ['right', 'top', 'left']:
        plotwidget.plotItem.getAxis(axis).show()
        if axis != 'top':
            plotwidget.plotItem.getAxis(axis).setWidth(6)
        else:
            plotwidget.plotItem.getAxis(axis).setHeight(6)
        plotwidget.plotItem.getAxis(axis).setStyle(tickTextOffset = 30)
    if style == 'area':
        plotwidget.setLimits(xMin=0)
        plotwidget.setLabel('bottom', 'Time (s)', **fontstyle)
        plotwidget.setLabel('left', 'Intensity (Counts/Pixel)', **fontstyle)
        plotwidget.plotItem.getAxis('bottom').setHeight(42)
        plotwidget.plotItem.getAxis('left').setWidth(24) # previously 48

def sendCursorPos(self, plot):
    if hasattr(plot, 'connectMouseMoved'):
        plot.connectMouseMoved(
            lambda event, p=plot: guifuncs.getCursorPos(self, event, p)
        )
    else:
        plot.scene().sigMouseMoved.connect(
            lambda event, p=plot: guifuncs.getCursorPos(self, event, p)
        )
    
def sendClickPos(self, plot):
    if hasattr(plot, 'connectMouseClicked'):
        plot.connectMouseClicked(
            lambda event, p=plot: guifuncs.addVerticalLine(self, event, p)
        )
    else:
        plot.scene().sigMouseClicked.connect(
            lambda event, p=plot: guifuncs.addVerticalLine(self, event, p)
        )


def beep(frequency=2500, duration=75):
    if winsound is not None:
        winsound.Beep(frequency, duration)
        return
    app = QtWidgets.QApplication.instance()
    if app is not None:
        app.beep()
    else:
        print('\a', end='', flush=True)
    time.sleep(duration / 1000.0)
    
def playAlarm(parent, **kwargs):
    # Each 'cycle' of the alarm will have 4 beeps (3 short, 1 longer) and will
    # take exactly 1 second to complete
    while parent.beeping:
        for i in range(3):
            beep(2500, 75) # frequency (Hz) and duration (ms)
            time.sleep(0.01)
        beep(2500, 175)
        time.sleep(0.57)
    
def equalizeDataLengths(first, second):
    min_length = min(len(first), len(second))
    first = first[:min_length]
    second = second[:min_length]
    return first, second
    
def getSeconds():
    return float(str(time.time()-int(time.time()))[1:])

def rateLimiter(frequency) -> bool:
    '''
    frequency : float
        Frequency in Hertz.
    '''
    frequency = max(abs(frequency), 1e-3)
    t = getSeconds()
    quotient, remainder = divmod(t, 1./frequency)
    return False if remainder > 0.01 else True


class FloatArrayBuffer:
    def __init__(self, capacity=1000):
        self.buffer = np.empty(capacity, dtype=np.float64)
        self._size = 0

    def append(self, val):
        if self._size >= self.buffer.size:
            new_buffer = np.empty(self.buffer.size * 2, dtype=np.float64)
            new_buffer[:self._size] = self.buffer
            self.buffer = new_buffer
        self.buffer[self._size] = val
        self._size += 1

    def clear(self):
        self._size = 0

    def __len__(self):
        return self._size

    def __getitem__(self, key):
        return self.buffer[:self._size][key]

    def __iter__(self):
        return iter(self.buffer[:self._size])

    def __array__(self, dtype=None):
        return self.buffer[:self._size]
