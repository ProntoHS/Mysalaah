"""Which Qt to use. Inside the app this is the app's own choice (salaah/qt.py); by itself, PyQt6.
Loading two of them into one program is not safe, so nothing else in this package imports Qt directly."""
import os
try: from ..qt import API, Qt, QtCore, QtGui, QtWidgets, Signal
except (ImportError, ValueError):
    from PyQt6 import QtCore, QtGui, QtWidgets
    API, Qt, Signal = 'PyQt6', QtCore.Qt, QtCore.pyqtSignal

HERE = os.path.dirname(os.path.abspath(__file__))
_APP = os.path.normpath(os.path.join(HERE, '..', '..', 'assets', 'walk-to-the-mosque'))
ASSETS = HERE if os.path.isdir(os.path.join(HERE, 'data')) else _APP        # the pictures, sounds and words: beside this file, or in the app's assets folder
