"""Create modern stored-data plot tabs."""

from . import guifuncs, i18n
from .fastplot_compat import PlotWidget
from .qt_compat import QtCore, QtWidgets
from .ui.components import SpinBox


def addPlotTab(self, tabwidget, *args, **kwargs):
    dataset_key = kwargs.pop("dataset_key", None)
    tabwidget.setTabsClosable(True)
    tabwidget.setMovable(True)

    tabnum = tabwidget.count() + 1
    tabname = f"StoredDataTab{tabnum}"
    newtab = QtWidgets.QWidget()
    newtab.setObjectName(tabname)
    layout = QtWidgets.QGridLayout(newtab)
    layout.setContentsMargins(6, 6, 6, 4)
    layout.setHorizontalSpacing(6)
    layout.setVerticalSpacing(4)

    freqlabel = QtWidgets.QLabel(newtab)
    freqlabel.setObjectName(f"{tabname}FreqLabel")
    freqlabel.setMinimumWidth(90)
    freqlabel.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(freqlabel, 0, 0)

    center = QtWidgets.QHBoxLayout()
    peaks_label = QtWidgets.QLabel(i18n.tr("Peaks:"), newtab)
    peaks_label.setProperty("uiRole", "muted")
    center.addWidget(peaks_label)
    numpeaks = SpinBox(newtab)
    numpeaks.setObjectName(f"{tabname}NumPeaks")
    numpeaks.setRange(1, 99)
    numpeaks.setValue(10)
    numpeaks.setKeyboardTracking(False)
    center.addWidget(numpeaks)
    layout.addLayout(center, 0, 1)

    cursor_row = QtWidgets.QHBoxLayout()
    tequals = QtWidgets.QLabel(newtab)
    tequals.setObjectName(f"{tabname}TEqualsLabel")
    tequals.setAlignment(
        QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
    )
    cursor_row.addWidget(tequals)
    tlabel = QtWidgets.QLabel(newtab)
    tlabel.setObjectName(f"{tabname}TLabel")
    cursor_row.addWidget(tlabel)
    layout.addLayout(cursor_row, 0, 2)

    axes = PlotWidget(newtab)
    axes.setObjectName(f"{tabname}Axes")
    axes.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
    axes.setMouseTracking(True)
    layout.addWidget(axes, 1, 0, 1, 3)
    layout.setRowStretch(1, 1)
    newtab.plotAxes = axes
    newtab.datasetKey = dataset_key

    numpeaks.valueChanged.connect(lambda: guifuncs.manualFreqCalc(self, axes))
    index = tabwidget.addTab(newtab, f"Data {tabnum:02d}")
    tabwidget.setCurrentIndex(index)
    return axes
