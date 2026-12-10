# -*- coding: utf-8 -*-
"""
Viewer.py
Viewer 3D basique Advance Design en PySide6 + VTK

"""

import os
import csv
import sys
import math
import random
import re
import time
import html
import hashlib
import socket
import urllib.parse
import traceback
import subprocess
import configparser
from functools import partial
try:
    from openpyxl import Workbook
except ImportError as e:
    raise RuntimeError("Le module 'openpyxl' est requis. Installez les dépendances de l'application avant l'exécution.")
import ctypes
from typing import Any, Optional, TypedDict

try:
    import requests
except ImportError as e:
    raise RuntimeError("Le module 'requests' est requis. Installez les dépendances de l'application avant l'exécution.") from e

try:
    from PySide6.QtCore import Qt, QThread, Signal, Slot, QTranslator, QLibraryInfo, QSize, QTimer, QPoint, QRectF, QEvent, QEventLoop, QByteArray, QBuffer, QIODevice
    from PySide6.QtGui import QAction, QActionGroup, QTextCursor, QColor, QIcon, QPixmap, QPainter, QPen, QKeySequence, QShortcut, QPainterPath, QBrush, QPolygonF, QCursor
    from PySide6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QFileDialog, QFrame, QLabel, QGraphicsOpacityEffect,
        QPushButton, QLineEdit, QTextEdit, QVBoxLayout, QHBoxLayout,
        QSplitter, QCheckBox, QComboBox, QMenu, QDialog, QFormLayout,
        QDialogButtonBox, QDoubleSpinBox, QSpinBox, QSlider, QColorDialog, QProgressBar, QMessageBox,
        QTabWidget, QTabBar, QStackedWidget, QTableWidget, QTableWidgetItem, QHeaderView, QSizePolicy, QGraphicsDropShadowEffect,
        QScrollArea, QToolButton, QGridLayout, QListView, QInputDialog,
        QRadioButton, QButtonGroup, QTreeWidget, QTreeWidgetItem, QTreeWidgetItemIterator
    )
except ImportError as e:
    raise RuntimeError("Le module 'PySide6' est requis. Installez les dépendances de l'application avant l'exécution.") from e

try:
    import vtk
    from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
    from vtkmodules.vtkRenderingCore import vtkBillboardTextActor3D
except ImportError as e:
    raise RuntimeError("Le module 'vtk' est requis. Installez les dépendances de l'application avant l'exécution.") from e

try:
    from qt_material import apply_stylesheet, list_themes
except ImportError as e:
    raise RuntimeError("Le module 'qt_material' est requis. Installez les dépendances de l'application avant l'exécution.") from e

try:
    import ad_ifc_exporter
except ImportError:
    ad_ifc_exporter = None


# ===== Imports depuis viewer_config (étape 1 de la modularisation) =====
from viewer_config import *
from viewer_config import _DARK_VTK_BG
import viewer_config
from popup_shadow import PopupShadowFilter
from ribbon import make_ribbon
from PySide6.QtSvg import QSvgRenderer

# --- Wrapper pour synchroniser les globales de couleur mutables ---
# _set_fallback_colors() utilise `global` pour réassigner BG, ACCENT, etc.
# dans l'espace de noms de viewer_config. Comme le monolithe a fait un
# `from viewer_config import *`, ses propres copies locales ne sont PAS
# mises à jour automatiquement. Ce wrapper re-synchronise après chaque
# changement de thème.
_COLOR_GLOBALS = (
    'BG', 'PANEL', 'BORDER', 'ACCENT', 'ACCENT2', 'WARN',
    'ERROR_COL', 'FG', 'FG_DIM', 'INPUT_BG', 'INPUT_FG',
    'BTN_BG', 'VTK_BG',
)

def set_active_theme(theme_name: str):
    result = viewer_config.set_active_theme(theme_name)
    _mod = sys.modules[__name__]
    for name in _COLOR_GLOBALS:
        setattr(_mod, name, getattr(viewer_config, name))
    return result


# ===== Imports depuis ad_api_client (étape 2 de la modularisation) =====
from ad_api_client import *


# ===== Imports depuis ad_model_data (étape 3 de la modularisation) =====
from ad_model_data import *
# Imports explicites des fonctions privées utilisées par le reste du monolithe
from ad_model_data import (
    __init__, _analysis_result_display_label, _build_ad_local_axes, _cross_vector3,
    _normalize_result_family_key, _normalize_vector3, _rotate_vector_around_axis,
)

# ===== Imports depuis viewer_widget (étape 4 de la modularisation) =====
from viewer_widget import *

import display_units
import element_properties
import html_export
import model_check as mc
from model_check_ui import ModelCheckController

def _fmt_hms(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


_load_value_text = element_properties.load_value_text


class SettingsDialog(QDialog):
    def __init__(
        self,
        linear_width: float,
        planar_width: float,
        opening_width: float,
        load_area_width: float,
        support_punctual_size: float,
        support_punctual_line_width: float,
        support_linear_line_width: float,
        support_planar_line_width: float,
        linear_color,
        planar_color,
        opening_color,
        load_area_color,
        support_punctual_color,
        support_linear_color,
        support_planar_color,
        selection_line_width: float,
        selection_color,
        mesh_width: float,
        mesh_color,
        punctual_load_line_width: float,
        punctual_load_color,
        linear_load_line_width: float,
        linear_load_color,
        planar_load_line_width: float,
        planar_load_color,
        clip_box_color,
        clip_edge_color,
        clip_edge_width: float,
        parent=None
    ):
        super().__init__(parent)
        self.setWindowTitle(tr_ui("settings_title"))
        self.setModal(True)
        self.resize(540, 460)

        self.linear_color = linear_color
        self.planar_color = planar_color
        self.opening_color = opening_color
        self.load_area_color = load_area_color
        self.support_punctual_color = support_punctual_color
        self.support_linear_color = support_linear_color
        self.support_planar_color = support_planar_color
        self.selection_color = selection_color
        self.mesh_color = mesh_color
        self.punctual_load_color = punctual_load_color
        self.linear_load_color = linear_load_color
        self.planar_load_color = planar_load_color
        self.clip_box_color = clip_box_color
        self.clip_edge_color = clip_edge_color

        layout = QVBoxLayout(self)
        grid = QGridLayout()
        grid.setVerticalSpacing(4)
        grid.setHorizontalSpacing(12)
        grid.setColumnMinimumWidth(0, 120)
        grid.setColumnMinimumWidth(1, 70)
        grid.setColumnMinimumWidth(2, 110)
        grid.setColumnStretch(3, 1)
        layout.addLayout(grid)

        self.spin_linear = self._make_width_spin(linear_width)
        self.spin_planar = self._make_width_spin(planar_width)
        self.spin_opening = self._make_width_spin(opening_width)
        self.spin_load_area = self._make_width_spin(load_area_width)

        self.spin_support_punctual_size = QDoubleSpinBox()
        self.spin_support_punctual_size.setRange(0.05, 20.0)
        self.spin_support_punctual_size.setDecimals(2)
        self.spin_support_punctual_size.setSingleStep(0.05)
        self.spin_support_punctual_size.setValue(support_punctual_size)
        self.spin_support_punctual_size.setFixedWidth(110)

        self.spin_support_punctual_width = self._make_width_spin(support_punctual_line_width)
        self.spin_support_linear = self._make_width_spin(support_linear_line_width)
        self.spin_support_planar = self._make_width_spin(support_planar_line_width)
        self.spin_selection = self._make_width_spin(selection_line_width)
        self.spin_mesh = self._make_width_spin(mesh_width)
        self.spin_clip_edge = self._make_width_spin(clip_edge_width)

        self.spin_punctual_load_line_width = self._make_width_spin(punctual_load_line_width)
        self.spin_linear_load_line_width = self._make_width_spin(linear_load_line_width)
        self.spin_planar_load_line_width = self._make_width_spin(planar_load_line_width)

        self._add_row(grid,  0, tr_ui("settings_label_linear"),                tr_ui("settings_label_thickness"), self.spin_linear,                      "linear_color",            self.linear_color)
        self._add_row(grid,  1, tr_ui("settings_label_planar"),                tr_ui("settings_label_thickness"), self.spin_planar,                      "planar_color",            self.planar_color)
        self._add_row(grid,  2, tr_ui("settings_label_opening"),               tr_ui("settings_label_thickness"), self.spin_opening,                     "opening_color",           self.opening_color)
        self._add_row(grid,  3, tr_ui("settings_label_load_area"),             tr_ui("settings_label_thickness"), self.spin_load_area,                   "load_area_color",         self.load_area_color)
        self._add_row(grid,  4, tr_ui("settings_label_support_punctual"),      tr_ui("settings_label_size"),      self.spin_support_punctual_size)
        self._add_row(grid,  5, tr_ui("settings_label_support_punctual"),      tr_ui("settings_label_thickness"), self.spin_support_punctual_width,      "support_punctual_color",  self.support_punctual_color)
        self._add_row(grid,  6, tr_ui("settings_label_support_linear"),        tr_ui("settings_label_thickness"), self.spin_support_linear,              "support_linear_color",    self.support_linear_color)
        self._add_row(grid,  7, tr_ui("settings_label_support_planar"),        tr_ui("settings_label_thickness"), self.spin_support_planar,              "support_planar_color",    self.support_planar_color)
        self._add_row(grid,  8, tr_ui("settings_selection"),                   tr_ui("settings_label_thickness"), self.spin_selection,                   "selection_color",         self.selection_color)
        self._add_row(grid,  9, tr_ui("settings_label_mesh"),                  tr_ui("settings_label_thickness"), self.spin_mesh,                        "mesh_color",              self.mesh_color)
        self._add_row(grid, 10, tr_ui("settings_label_punctual_load_arrows"),  tr_ui("settings_label_thickness"), self.spin_punctual_load_line_width,   "punctual_load_color",     self.punctual_load_color)
        self._add_row(grid, 11, tr_ui("settings_label_linear_load_arrows"),    tr_ui("settings_label_thickness"), self.spin_linear_load_line_width,     "linear_load_color",       self.linear_load_color)
        self._add_row(grid, 12, tr_ui("settings_label_planar_load_arrows"),    tr_ui("settings_label_thickness"), self.spin_planar_load_line_width,     "planar_load_color",       self.planar_load_color)

        self._add_row(grid, 13, tr_ui("settings_label_clip_box"),   "", None, "clip_box_color",  self.clip_box_color)
        self._add_row(grid, 14, tr_ui("settings_label_clip_edges"), tr_ui("settings_label_thickness"), self.spin_clip_edge, "clip_edge_color", self.clip_edge_color)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _make_width_spin(self, value: float):
        spin = QDoubleSpinBox()
        spin.setRange(0.1, 20.0)
        spin.setDecimals(1)
        spin.setSingleStep(0.1)
        spin.setValue(value)
        spin.setFixedWidth(110)
        return spin

    def _rgb_to_stylesheet(self, color_tuple):
        r = int(round(color_tuple[0] * 255))
        g = int(round(color_tuple[1] * 255))
        b = int(round(color_tuple[2] * 255))
        return (
            f"background-color: rgb({r}, {g}, {b}); "
            f"border: 1px solid {BORDER}; border-radius: 4px; min-height: 24px;"
        )

    def _pick_color(self, current_color):
        qcolor = QColor(
            int(round(current_color[0] * 255)),
            int(round(current_color[1] * 255)),
            int(round(current_color[2] * 255))
        )

        dlg = QColorDialog(qcolor, self)
        dlg.setWindowTitle(tr_ui("choose_color"))
        dlg.setOption(QColorDialog.DontUseNativeDialog, True)

        if dlg.exec() != QDialog.Accepted:
            return current_color

        chosen = dlg.currentColor()
        if not chosen.isValid():
            return current_color

        return (
            chosen.red() / 255.0,
            chosen.green() / 255.0,
            chosen.blue() / 255.0
        )

    def _make_color_controls(self, attr_name, initial_color):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        preview = QLabel()
        preview.setFixedWidth(50)
        preview.setStyleSheet(self._rgb_to_stylesheet(initial_color))

        button = QPushButton(tr_ui("choose_color"))

        def choose():
            color = self._pick_color(getattr(self, attr_name))
            setattr(self, attr_name, color)
            preview.setStyleSheet(self._rgb_to_stylesheet(color))

        button.clicked.connect(choose)

        layout.addWidget(preview)
        layout.addWidget(button)
        return row

    def _add_row(self, grid, row, name, sub_label, spinbox, attr_name=None, color=None):
        name_lbl = QLabel(name)
        sub_lbl = QLabel(sub_label)
        sub_lbl.setStyleSheet(f"color:{FG_DIM};")

        grid.addWidget(name_lbl, row, 0, Qt.AlignVCenter)
        grid.addWidget(sub_lbl,  row, 1, Qt.AlignVCenter)
        if spinbox is not None:
            grid.addWidget(spinbox,  row, 2, Qt.AlignVCenter)

        if attr_name is not None and color is not None:
            color_controls = self._make_color_controls(attr_name, color)
            grid.addWidget(color_controls, row, 3, Qt.AlignVCenter)

    def get_values(self):
        return {
            "linear_width": self.spin_linear.value(),
            "planar_width": self.spin_planar.value(),
            "opening_width": self.spin_opening.value(),
            "load_area_width": self.spin_load_area.value(),
            "support_punctual_size": self.spin_support_punctual_size.value(),
            "support_punctual_line_width": self.spin_support_punctual_width.value(),
            "support_linear_line_width": self.spin_support_linear.value(),
            "support_planar_line_width": self.spin_support_planar.value(),
            "selection_line_width": self.spin_selection.value(),
            "mesh_width": self.spin_mesh.value(),
            "punctual_load_line_width": self.spin_punctual_load_line_width.value(),
            "linear_load_line_width": self.spin_linear_load_line_width.value(),
            "planar_load_line_width": self.spin_planar_load_line_width.value(),
            "linear_color": self.linear_color,
            "planar_color": self.planar_color,
            "opening_color": self.opening_color,
            "load_area_color": self.load_area_color,
            "support_punctual_color": self.support_punctual_color,
            "support_linear_color": self.support_linear_color,
            "support_planar_color": self.support_planar_color,
            "selection_color": self.selection_color,
            "mesh_color": self.mesh_color,
            "punctual_load_color": self.punctual_load_color,
            "linear_load_color": self.linear_load_color,
            "planar_load_color": self.planar_load_color,
            "clip_edge_width": self.spin_clip_edge.value(),
            "clip_box_color": self.clip_box_color,
            "clip_edge_color": self.clip_edge_color,
        }


class UnitsDialog(QDialog):
    KINDS = [
        ("length", "units_label_length"),
        ("section_length", "units_label_section_length"),
        ("force", "units_label_force"),
        ("moment", "units_label_moment"),
        ("stress", "units_label_stress"),
        ("angle", "units_label_angle"),
        ("area", "units_label_area"),
        ("tolerance", "units_label_tolerance"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr_ui("units_dialog_title"))
        self.setModal(True)

        layout = QVBoxLayout(self)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        layout.addLayout(grid)

        self._rows = {}
        for row, (kind, label_key) in enumerate(self.KINDS):
            cur_unit, cur_dec = display_units.state_for(kind)
            combo = QComboBox()
            combo.setView(QListView())
            for u in display_units.units_for(kind):
                combo.addItem(display_units.label(u), u)
            idx = combo.findData(cur_unit)
            combo.setCurrentIndex(idx if idx >= 0 else 0)

            spin = QSpinBox()
            spin.setRange(0, 6)
            spin.setValue(int(cur_dec))

            grid.addWidget(QLabel(tr_ui(label_key)), row, 0, Qt.AlignVCenter)
            grid.addWidget(combo, row, 1)
            grid.addWidget(QLabel(tr_ui("units_label_decimals")), row, 2, Qt.AlignVCenter)
            grid.addWidget(spin, row, 3)
            self._rows[kind] = (combo, spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_values(self):
        out = {}
        for kind, (combo, spin) in self._rows.items():
            out[kind] = (combo.currentData(), int(spin.value()))
        return out


class ApiServerConfigDialog(QDialog):
    def __init__(self, api_server_exe: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr_ui("menu_configuration"))
        self.setModal(True)
        self.resize(640, 130)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(4)
        form.setHorizontalSpacing(12)
        layout.addLayout(form)

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(4)

        self.exe_edit = QLineEdit(api_server_exe)
        browse_btn = QPushButton(tr_ui("browse"))
        browse_btn.clicked.connect(self.browse_exe)

        row_layout.addWidget(self.exe_edit, 1)
        row_layout.addWidget(browse_btn)

        form.addRow(tr_ui("api_server_exe"), row)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def browse_exe(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            tr_ui("browse_exe_title"),
            self.exe_edit.text().strip() or "",
            tr_ui("browse_exe_filter")
        )
        if filename:
            self.exe_edit.setText(normalize_windows_path(filename))

    def get_value(self):
        return normalize_windows_path(self.exe_edit.text().strip())


class ApiUrlConfigDialog(QDialog):
    def __init__(self, current_url: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr_ui("api_url_dialog_title"))
        self.setModal(True)
        self.resize(480, 110)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(4)
        form.setHorizontalSpacing(12)
        layout.addLayout(form)

        self.url_edit = QLineEdit(current_url)
        self.url_edit.setPlaceholderText(tr_ui("api_url_dialog_placeholder"))
        form.addRow(tr_ui("api_url_dialog_label"), self.url_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_value(self) -> str:
        return self.url_edit.text().strip().rstrip("/")


class PngExportConfigDialog(QDialog):
    _RESOLUTION_MODES = ("hd", "fhd", "qhd", "4k")

    def __init__(self, current_mode: str, current_scale: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr_ui("png_export_dialog_title"))
        self.setModal(True)

        layout = QVBoxLayout(self)
        self._group = QButtonGroup(self)
        self._radios = {}

        row = QHBoxLayout()
        radio_multiplier = QRadioButton(tr_ui("png_export_mode_multiplier"))
        self._group.addButton(radio_multiplier)
        self._radios["multiplier"] = radio_multiplier
        row.addWidget(radio_multiplier)

        self._scale_spin = QSpinBox()
        self._scale_spin.setRange(PNG_EXPORT_SCALE_MIN, PNG_EXPORT_SCALE_MAX)
        self._scale_spin.setValue(max(PNG_EXPORT_SCALE_MIN, min(PNG_EXPORT_SCALE_MAX, int(current_scale))))
        row.addWidget(self._scale_spin)
        row.addStretch(1)
        layout.addLayout(row)

        radio_multiplier.toggled.connect(self._scale_spin.setEnabled)

        for mode in self._RESOLUTION_MODES:
            radio = QRadioButton(tr_ui(f"png_export_mode_{mode}"))
            self._group.addButton(radio)
            self._radios[mode] = radio
            layout.addWidget(radio)

        selected = current_mode if current_mode in self._radios else DEFAULT_PNG_EXPORT_MODE
        self._radios[selected].setChecked(True)
        self._scale_spin.setEnabled(selected == "multiplier")

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_mode(self) -> str:
        for mode, radio in self._radios.items():
            if radio.isChecked():
                return mode
        return DEFAULT_PNG_EXPORT_MODE

    def get_scale(self) -> int:
        return int(self._scale_spin.value())


class HtmlExportOptionsDialog(QDialog):
    def __init__(self, loads: bool, loads_hidden: bool, grid: bool, wire: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr_ui("html_export_dialog_title"))
        self.setModal(True)
        layout = QVBoxLayout(self)
        self._loads = QCheckBox(tr_ui("html_export_loads"))
        self._loads.setChecked(bool(loads))
        layout.addWidget(self._loads)
        self._loads_hidden = QCheckBox(tr_ui("html_export_loads_hidden"))
        self._loads_hidden.setChecked(bool(loads_hidden))
        self._loads_hidden.setEnabled(self._loads.isChecked())
        self._loads_hidden.setStyleSheet("margin-left: 20px;")
        self._loads.toggled.connect(self._loads_hidden.setEnabled)
        layout.addWidget(self._loads_hidden)
        self._grid = QCheckBox(tr_ui("html_export_grid"))
        self._grid.setChecked(bool(grid))
        layout.addWidget(self._grid)
        self._wire = QCheckBox(tr_ui("html_export_wire"))
        self._wire.setChecked(bool(wire))
        layout.addWidget(self._wire)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_loads(self) -> bool:
        return self._loads.isChecked()

    def get_loads_hidden(self) -> bool:
        return self._loads_hidden.isChecked()

    def get_grid(self) -> bool:
        return self._grid.isChecked()

    def get_wire(self) -> bool:
        return self._wire.isChecked()


class SceneLightDialog(QDialog):
    """Non modal : chaque changement de valeur applique la lumiere en direct."""

    _INTENSITY_STEPS = 100  # slider entier -> intensite = valeur/_INTENSITY_STEPS

    def __init__(self, viewer, parent=None):
        super().__init__(parent)
        self.viewer = viewer
        self.setWindowTitle(tr_ui("scene_light_dialog_title"))
        self.setModal(False)

        layout = QVBoxLayout(self)

        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        def row(label_key, spin_min, spin_max, spin_decimals, spin_suffix, slider_min, slider_max):
            r = grid.rowCount()
            slider = QSlider(Qt.Horizontal)
            slider.setRange(slider_min, slider_max)
            spin = QDoubleSpinBox()
            spin.setRange(spin_min, spin_max)
            spin.setDecimals(spin_decimals)
            spin.setSuffix(spin_suffix)
            spin.setFixedWidth(90)
            grid.addWidget(QLabel(tr_ui(label_key)), r, 0)
            grid.addWidget(slider, r, 1)
            grid.addWidget(spin, r, 2)
            return slider, spin

        self._intensity_slider, self._intensity_spin = row(
            "scene_light_intensity", 0.0, 2.0, 2, "", 0, 200)
        self._azimuth_slider, self._azimuth_spin = row(
            "scene_light_azimuth", -180.0, 180.0, 1, " °", -360, 360)
        self._elevation_slider, self._elevation_spin = row(
            "scene_light_elevation", -90.0, 90.0, 1, " °", -180, 180)
        self._azimuth_spin.setSingleStep(0.5)
        self._elevation_spin.setSingleStep(0.5)

        for slider, spin, scale in (
            (self._intensity_slider, self._intensity_spin, self._INTENSITY_STEPS),
            (self._azimuth_slider, self._azimuth_spin, 2),
            (self._elevation_slider, self._elevation_spin, 2),
        ):
            slider.valueChanged.connect(lambda v, s=spin, sc=scale: s.setValue(v / sc))
            spin.valueChanged.connect(lambda v, sl=slider, sc=scale: sl.setValue(round(v * sc)))
            spin.valueChanged.connect(self._apply)

        reset_btn = QPushButton(tr_ui("scene_light_reset"))
        reset_btn.clicked.connect(self._reset)
        layout.addWidget(reset_btn)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.close)
        buttons.button(QDialogButtonBox.Close).clicked.connect(self.close)
        layout.addWidget(buttons)

        self._load_current_values()

    def _load_current_values(self):
        light = self.viewer.scene_light if self.viewer is not None else None
        if light is not None:
            x, y, z = light.GetPosition()
            az, el = self.viewer._position_to_azimuth_elevation(x, y, z)
            intensity = light.GetIntensity()
        else:
            az, el = self.viewer.scene_light_default_azimuth_elevation()
            intensity = self.viewer.SCENE_LIGHT_DEFAULT_INTENSITY
        self._intensity_spin.setValue(intensity)
        self._azimuth_spin.setValue(az)
        self._elevation_spin.setValue(el)

    def _reset(self):
        az, el = self.viewer.scene_light_default_azimuth_elevation()
        self._intensity_spin.setValue(self.viewer.SCENE_LIGHT_DEFAULT_INTENSITY)
        self._azimuth_spin.setValue(az)
        self._elevation_spin.setValue(el)

    def _apply(self):
        if self.viewer is None:
            return
        self.viewer.set_scene_light(
            self._intensity_spin.value(), self._azimuth_spin.value(), self._elevation_spin.value()
        )
        self._update_gizmo()

    def _update_gizmo(self):
        position = self.viewer._azimuth_elevation_to_position(
            self._azimuth_spin.value(), self._elevation_spin.value()
        )
        self.viewer.show_scene_light_gizmo(position)

    def showEvent(self, event):
        super().showEvent(event)
        self._update_gizmo()

    def closeEvent(self, event):
        if self.viewer is not None:
            self.viewer.hide_scene_light_gizmo()
        super().closeEvent(event)


class ControlsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr_ui("controls_dialog_title"))
        self.setModal(True)
        self.resize(640, 680)

        general_keys = (
            "wheel", "left_drag", "left_click", "right_click", "context_menu", "middle_drag", "middle_double",
            "escape", "zoom_window", "window_select", "clip", "clip_handles", "view_front_back", "view_left_right",
            "view_top_bottom", "view_iso", "open", "quit", "help", "model_check",
        )
        kb = {action: key.upper() for action, key in get_flight_key_bindings().items()}
        nav_rows = [
            tr_ui("controls_nav_forward_back", forward=kb["forward"], backward=kb["backward"]),
            tr_ui("controls_nav_left_right", left=kb["left"], right=kb["right"]),
            tr_ui("controls_nav_up_down", up=kb["up"], down=kb["down"]),
            tr_ui("controls_nav_look"),
            tr_ui("controls_nav_fast"),
            tr_ui("controls_nav_slow"),
            tr_ui("controls_nav_home"),
            tr_ui("controls_nav_exit"),
        ]

        def section(title, rows, intro=""):
            items = "".join(f"<li>{row}</li>" for row in rows)
            intro_html = f"<p><i>{intro}</i></p>" if intro else ""
            return f"<h3 style='color:{ACCENT};'>{title}</h3>{intro_html}<ul>{items}</ul>"

        html = (
            section(tr_ui("controls_section_general"), [tr_ui(f"controls_general_{k}") for k in general_keys])
            + section(tr_ui("controls_section_navigation"), nav_rows, tr_ui("controls_nav_intro"))
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        content = QLabel(html)
        content.setTextFormat(Qt.RichText)
        content.setWordWrap(True)
        content.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        content.setStyleSheet(f"color:{FG};")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr_ui("menu_about"))
        self.setModal(True)
        self.resize(300, 230)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(5)
        layout.setAlignment(Qt.AlignCenter)

        title = QLabel(tr_ui("app_title"))
        title.setAlignment(Qt.AlignCenter)
        title.setWordWrap(False)
        title.setStyleSheet(f"color:{ACCENT}; font-size:16px; font-weight:bold;")
        layout.addWidget(title)

        version = QLabel(tr_ui("about_version", version=APP_VERSION))
        version.setAlignment(Qt.AlignCenter)
        version.setStyleSheet(f"color:{FG};")
        layout.addWidget(version)

        html = f"""<a href="https://github.com/mooondark/ADViewer">{tr_ui("about_link_viewer_repo")}</a><br>
<a href="https://github.com/Graitec-Group/advance-design-api">{tr_ui("about_link_api_repo")}</a><br>
<a href="https://www.graitec.com">{tr_ui("about_link_graitec")}</a>"""
        links = QLabel(html)
        links.setAlignment(Qt.AlignCenter)
        links.setWordWrap(True)
        links.setTextFormat(Qt.RichText)
        links.setTextInteractionFlags(Qt.TextBrowserInteraction)
        links.setOpenExternalLinks(True)
        links.setStyleSheet(f"color:{FG};")
        layout.addWidget(links)

        layout.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons, alignment=Qt.AlignHCenter)


class FilterDialog(QDialog):
    def __init__(self, sections, thicknesses, materials, selected_sections, selected_thicknesses, selected_materials, initial_tab=0, parent=None, *, section_counts=None, thickness_counts=None, material_counts=None):
        super().__init__(parent)
        self.setWindowTitle(tr_ui("tooltip_filter"))
        self.setModal(True)
        self.resize(640, 420)
        self._section_checkboxes = []
        self._thickness_checkboxes = []
        self._material_checkboxes = []

        section_counts   = section_counts   or {}
        thickness_counts = thickness_counts or {}
        material_counts  = material_counts  or {}

        def _label(name, counts):
            c = counts.get(str(name))
            return f"{name}  ({c})" if c is not None else str(name)

        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        self.tabs = tabs
        layout.addWidget(tabs)

        sections_tab = QWidget()
        sections_layout = QVBoxLayout(sections_tab)
        sections_buttons = QHBoxLayout()
        btn_sec_all = QPushButton(tr_ui("filter_select_all"))
        btn_sec_none = QPushButton(tr_ui("filter_select_none"))
        sections_buttons.addWidget(btn_sec_all)
        sections_buttons.addWidget(btn_sec_none)
        sections_buttons.addStretch(1)
        sections_layout.addLayout(sections_buttons)

        sections_scroll = QScrollArea()
        sections_scroll.setWidgetResizable(True)
        sections_container = QWidget()
        sections_grid = QGridLayout(sections_container)
        sections_grid.setContentsMargins(2, 2, 2, 2)
        sections_grid.setHorizontalSpacing(24)
        sections_grid.setVerticalSpacing(6)
        columns = 3
        rows = max(1, math.ceil(max(1, len(sections or [])) / columns))
        for idx, name in enumerate(sections or []):
            cb = QCheckBox(_label(name, section_counts))
            cb.setProperty("_filter_value", str(name))
            cb.setChecked(str(name) in selected_sections)
            self._section_checkboxes.append(cb)
            row = idx % rows
            col = idx // rows
            sections_grid.addWidget(cb, row, col)
        sections_scroll.setWidget(sections_container)
        sections_layout.addWidget(sections_scroll)
        tabs.addTab(sections_tab, tr_ui("filter_by_section"))

        thickness_tab = QWidget()
        thickness_layout = QVBoxLayout(thickness_tab)
        thickness_buttons = QHBoxLayout()
        btn_thk_all = QPushButton(tr_ui("filter_select_all"))
        btn_thk_none = QPushButton(tr_ui("filter_select_none"))
        thickness_buttons.addWidget(btn_thk_all)
        thickness_buttons.addWidget(btn_thk_none)
        thickness_buttons.addStretch(1)
        thickness_layout.addLayout(thickness_buttons)

        thickness_scroll = QScrollArea()
        thickness_scroll.setWidgetResizable(True)
        thickness_container = QWidget()
        thickness_box = QVBoxLayout(thickness_container)
        thickness_box.setContentsMargins(2, 2, 2, 2)
        thickness_box.setSpacing(3)
        for name in thicknesses or []:
            cb = QCheckBox(_label(name, thickness_counts))
            cb.setProperty("_filter_value", str(name))
            cb.setChecked(str(name) in selected_thicknesses)
            self._thickness_checkboxes.append(cb)
            thickness_box.addWidget(cb)
        thickness_box.addStretch(1)
        thickness_scroll.setWidget(thickness_container)
        thickness_layout.addWidget(thickness_scroll)
        tabs.addTab(thickness_tab, tr_ui("filter_by_thickness"))

        materials_tab = QWidget()
        materials_layout = QVBoxLayout(materials_tab)
        materials_buttons = QHBoxLayout()
        btn_mat_all = QPushButton(tr_ui("filter_select_all"))
        btn_mat_none = QPushButton(tr_ui("filter_select_none"))
        materials_buttons.addWidget(btn_mat_all)
        materials_buttons.addWidget(btn_mat_none)
        materials_buttons.addStretch(1)
        materials_layout.addLayout(materials_buttons)

        materials_scroll = QScrollArea()
        materials_scroll.setWidgetResizable(True)
        materials_container = QWidget()
        materials_box = QVBoxLayout(materials_container)
        materials_box.setContentsMargins(2, 2, 2, 2)
        materials_box.setSpacing(3)
        for name in materials or []:
            cb = QCheckBox(_label(name, material_counts))
            cb.setProperty("_filter_value", str(name))
            cb.setChecked(str(name) in selected_materials)
            self._material_checkboxes.append(cb)
            materials_box.addWidget(cb)
        materials_box.addStretch(1)
        materials_scroll.setWidget(materials_container)
        materials_layout.addWidget(materials_scroll)
        tabs.addTab(materials_tab, tr_ui("filter_by_materials"))
        self.tabs.setCurrentIndex(max(0, min(int(initial_tab), self.tabs.count() - 1)))

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        btn_sec_all.clicked.connect(lambda: self._set_checked(self._section_checkboxes, True))
        btn_sec_none.clicked.connect(lambda: self._set_checked(self._section_checkboxes, False))
        btn_thk_all.clicked.connect(lambda: self._set_checked(self._thickness_checkboxes, True))
        btn_thk_none.clicked.connect(lambda: self._set_checked(self._thickness_checkboxes, False))
        btn_mat_all.clicked.connect(lambda: self._set_checked(self._material_checkboxes, True))
        btn_mat_none.clicked.connect(lambda: self._set_checked(self._material_checkboxes, False))

    def _set_checked(self, checkboxes, value: bool):
        for cb in checkboxes:
            cb.setChecked(bool(value))

    def get_values(self):
        def _val(cb):
            v = cb.property("_filter_value")
            return v if v is not None else cb.text()
        return (
            [_val(cb) for cb in self._section_checkboxes if cb.isChecked()],
            [_val(cb) for cb in self._thickness_checkboxes if cb.isChecked()],
            [_val(cb) for cb in self._material_checkboxes if cb.isChecked()],
        )

    def get_active_tab_index(self):
        return self.tabs.currentIndex() if hasattr(self, "tabs") and self.tabs is not None else 0


class BoundedComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setView(QListView())

    def showPopup(self):
        view = self.view()

        screen = QApplication.screenAt(self.mapToGlobal(QPoint(0, self.height())))
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is None:
            super().showPopup()
            return
        bounds = screen.availableGeometry()

        margin = 8
        global_top = self.mapToGlobal(self.rect().topLeft())
        global_bottom = self.mapToGlobal(self.rect().bottomLeft())

        space_below = bounds.bottom() - global_bottom.y() - margin
        space_above = global_top.y() - bounds.top() - margin

        # Ouvre la liste du côté (haut ou bas) qui offre le plus d'espace,
        # sans jamais dépasser la hauteur réellement disponible à l'écran.
        open_below = space_below >= space_above
        available_height = max(min(space_below if open_below else space_above, bounds.height() - 2 * margin), 120)

        row_height = view.sizeHintForRow(0)
        if row_height <= 0:
            row_height = max(22, self.fontMetrics().height() + 8)
        frame_extra = 8
        max_items = max(1, min(self.count(), (available_height - frame_extra) // row_height)) if self.count() > 0 else 1
        self.setMaxVisibleItems(max_items)
        view.setVerticalScrollMode(QListView.ScrollPerPixel)

        # Largeur : s'adapte au contenu mais reste toujours à l'intérieur de
        # l'écran (jamais plus large que l'espace disponible autour du combo),
        # et bascule sur l'ellipsis + barre de défilement horizontale sinon.
        content_width = view.sizeHintForColumn(0) + 2 * view.frameWidth() + 24
        max_allowed_width = max(bounds.width() - 2 * margin, self.width())
        popup_width = max(self.width(), min(content_width, max_allowed_width))
        if content_width > popup_width:
            view.setTextElideMode(Qt.ElideRight)
            view.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        else:
            view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        # Hauteur réelle de la popup : items visibles + cadre du QListView.
        visible_rows = min(self.count(), max_items) if self.count() > 0 else 1
        popup_height = min(visible_rows * row_height + frame_extra, available_height)

        # Position finale, calculée nous-mêmes plutôt que laissée à Qt : ceci
        # évite les sauts en haut/à droite de l'écran observés avec des
        # contraintes de largeur/hauteur imposées à la vue interne.
        popup_x = global_top.x()
        if popup_x + popup_width > bounds.right() - margin:
            popup_x = bounds.right() - popup_width - margin
        if popup_x < bounds.left() + margin:
            popup_x = bounds.left() + margin

        if open_below:
            popup_y = global_bottom.y()
        else:
            popup_y = global_top.y() - popup_height

        super().showPopup()

        popup = view.window()
        if popup is not None:
            popup.setGeometry(popup_x, popup_y, popup_width, popup_height)


class Card(QFrame):
    def __init__(self, title: str | None = None, parent=None, use_shadow: bool = True):
        super().__init__(parent)
        self.use_shadow = bool(use_shadow)
        self.apply_theme()

        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(6, 6, 6, 6)
        self.layout.setSpacing(4)

        self.title_label = None
        if title:
            self.title_label = QLabel(title)
            self.title_label.setObjectName("cardTitle")
            self.layout.addWidget(self.title_label)

    def apply_theme(self):
        # qt-material handles most styling; we only add card-specific touches
        self.setStyleSheet(
            f"""
            QFrame {{
                border: 1px solid {BORDER};
                border-radius: 8px;
            }}
            QLabel#cardTitle {{
                color: {ACCENT};
                font-weight: bold;
                font-size: 12px;
                border: none;
                background: transparent;
            }}
            QLabel, QCheckBox {{
                border: none;
                background: transparent;
            }}
            QCheckBox::indicator {{
                width: 16px;
                height: 16px;
            }}
            """
        )
        if not self.use_shadow:
            self.setGraphicsEffect(None)
            return
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 55 if self.window() and getattr(self.window(), 'theme_name', DEFAULT_THEME) == 'light' else 80))
        self.setGraphicsEffect(shadow)


def _pump_ui_events():
    # la fenetre se redessine pendant l'attente ; clavier et souris sont ignores (pas de re-entrance)
    QApplication.processEvents(QEventLoop.ExcludeUserInputEvents, 50)
    QThread.msleep(20)


def _field_text(edit) -> str:
    return edit.text().strip() if edit is not None else ""


def _api_host(text: str) -> str:
    """Adresse d'API a utiliser : celle donnee sans "/" final, a defaut DEFAULT_HOST."""
    return (text.strip().rstrip("/") or DEFAULT_HOST).rstrip("/")


def _as_session(value):
    return value if isinstance(value, ProjectSessionManager) else None


def _session_file(session) -> str:
    return normalize_windows_path(getattr(session, "fto_path", "") or "")


def _session_holds_file(session, fto_path: str) -> bool:
    """Vrai si le projet ouvert par la session est le fichier demande (ou si aucun
    fichier n'est saisi) : il est alors reutilise sans etre rouvert."""
    if session is None or not session.is_open:
        return False
    session_fto = _session_file(session)
    return bool(session_fto) and (not fto_path or session_fto == fto_path)


def _ifc_scope_message(element_ids) -> str:
    if element_ids:
        return tr_ui("export_ifc_scope_selection", count=len(element_ids))
    return tr_ui("export_ifc_scope_full")


def _ifc_export_job(reuse: bool, session, fto_path: str, typed_host: str, out_path: str, element_ids):
    """(fonction d'export, arguments) : depuis le projet ouvert si reuse, sinon depuis le fichier."""
    common = dict(
        host=_api_host(getattr(session, "host", "") or typed_host),
        out_path=out_path,
        include_loads=False,
        check_api_first=True,
        element_ids=element_ids or None,
    )
    if reuse:
        project_name = os.path.basename(fto_path) or "ViewerProject"
        return ad_ifc_exporter.export_ifc_from_open_project, {**common, "project_name": project_name}
    return ad_ifc_exporter.export_ifc_from_fto, {**common, "fto_path": fto_path, "close_project_on_exit": True}


def _calculation_wanted(window) -> bool:
    """Aucun calcul en cours, modele pas a jour (ou Ctrl pour forcer), puis confirmation."""
    if window.calc_worker is not None and window.calc_worker.isRunning():
        return False
    if window._calc_done and not (QApplication.keyboardModifiers() & Qt.ControlModifier):
        return False
    answer = QMessageBox.question(
        window,
        tr_ui("calc_ef_confirm_title"),
        tr_ui("calc_ef_confirm_text"),
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )
    return answer == QMessageBox.Yes


def _calc_file_ready(window, fto_path: str) -> bool:
    """Controle le fichier a ouvrir pour le calcul et signale ce qui manque."""
    if not fto_path:
        msg = tr_ui("calc_ef_no_project")
        window.log(msg, "warn")
        QMessageBox.warning(window, tr_ui("calc_ef_dialog_title"), msg)
        return False
    if not os.path.isfile(fto_path):
        window.log(tr_err("file_not_found", path=fto_path), "error")
        return False
    return True


# Causes connues d'un echec de chargement : fragments (en minuscules) -> messages du journal
_LOAD_ERROR_CAUSES = (
    (("api non joignable", "impossible de contacter l'api", "api advance design ne répond pas"),
     ("api_no_response", "api_check_advice")),
    (("déjà ouvert", "deja ouvert", "verrouillé", "already open", "locked"), ("file_already_open_short",)),
)
_ENGINE_ERROR_FRAGMENTS = ("openproject échec api", "project_open_failed", "engine returned failure", "engine_error")


def _known_load_error(text: str) -> tuple:
    """Cles des messages qui expliquent l'echec d'un chargement, () si la cause est inconnue."""
    if text == tr_err("licence_open_failed"):
        return ("licence_open_failed",)
    low = text.lower()
    for fragments, keys in _LOAD_ERROR_CAUSES:
        if any(fragment in low for fragment in fragments):
            return keys
    if all(fragment in low for fragment in _ENGINE_ERROR_FRAGMENTS):
        return ("api_engine_not_initialized",)
    return ()


def wait_for_api(host, timeout=20.0, interval=0.5, check=check_port, pump=_pump_ui_events) -> bool:
    """Attend que l'API reponde : True des le premier succes, False apres `timeout` secondes."""
    deadline = time.time() + timeout
    next_check = 0.0
    while time.time() < deadline:
        if time.time() >= next_check:
            try:
                check(host)
                return True
            except Exception:
                next_check = time.time() + interval
        pump()
    return False


class UpdateCheckWorker(QThread):
    success = Signal(bool, str, str)
    error = Signal()

    def run(self):
        try:
            resp = requests.get(
                "https://api.github.com/repos/mooondark/ADViewer/tags",
                timeout=5,
            )
            resp.raise_for_status()
            tags = resp.json()
            if not tags:
                self.error.emit()
                return
            latest = tags[0]["name"].lstrip("v")
            latest_tuple = tuple(int(p) for p in re.findall(r"\d+", latest))
            current_tuple = tuple(int(p) for p in re.findall(r"\d+", APP_VERSION))
            is_newer = latest_tuple > current_tuple
            url = f"https://github.com/mooondark/ADViewer/releases/tag/{tags[0]['name']}"
            self.success.emit(is_newer, latest, url)
        except Exception:
            self.error.emit()


class LicenceCheckWorker(QThread):
    checked = Signal(bool, str)

    def __init__(self, host: str):
        super().__init__()
        self.host = host

    def run(self):
        status = get_status(self.host)
        if status is None:
            return
        if status.get("canRun") is False:
            self.checked.emit(False, status.get("message") or status.get("status") or "")
        elif status.get("canRun") is True:
            self.checked.emit(True, "")


class LoadAnalysisResultsWorker(QThread):
    success = Signal(object)
    error = Signal(str)

    def __init__(self, session_manager, support_eid: int, analysis_case_id: int, family_label: str, support_role: str, value_label: str = ""):
        super().__init__()
        self.session_manager = session_manager
        self.host = session_manager.host.rstrip("/") if isinstance(session_manager, ProjectSessionManager) else ""
        self.support_eid = int(support_eid)
        self.analysis_case_id = int(analysis_case_id)
        self.family_label = family_label
        self.support_role = str(support_role or "").strip()
        self.value_label = str(value_label or "").strip()

    def run(self):
        try:
            if not isinstance(self.session_manager, ProjectSessionManager) or not self.session_manager.can_read_results():
                raise RuntimeError(tr_err("error_session_invalid"))
            if self.support_role in ("lines", "line", "linear", "element_linear"):
                payload = read_linear_element_diagram_results(
                    self.host,
                    self.support_eid,
                    self.analysis_case_id,
                    self.family_label,
                    self.value_label,
                )
            elif self.support_role in ("planars", "planar", "element_planar"):
                payload = read_planar_element_results(
                    self.host,
                    self.support_eid,
                    self.analysis_case_id,
                    self.family_label,
                )
            elif self.support_role == "support_linear":
                payload = read_linear_support_results(
                    self.host,
                    self.support_eid,
                    self.analysis_case_id,
                    self.family_label,
                )
            elif self.support_role == "support_planar":
                payload = read_planar_support_results(
                    self.host,
                    self.support_eid,
                    self.analysis_case_id,
                    self.family_label,
                )
            else:
                payload = read_punctual_support_results(
                    self.host,
                    self.support_eid,
                    self.analysis_case_id,
                    self.family_label,
                )
            self.success.emit(payload)
        except Exception:
            self.error.emit(traceback.format_exc())


class LaunchAnalysisWorker(QThread):
    """Lance le calcul éléments finis via l'API (appel HTTP bloquant).

    L'API ne fournit aucune progression : la réponse n'arrive qu'à la fin du
    calcul. Le thread principal affiche un compteur de temps écoulé pendant
    l'attente.
    """
    log = Signal(str, str)
    success = Signal(bool, float)   # (flag data API, secondes écoulées)
    error = Signal(str)
    version_refused = Signal(str)

    def __init__(self, host: str, fto_path: str, timeout_s: int, reuse_open_project: bool):
        super().__init__()
        self.host = host.rstrip("/")
        self.fto_path = normalize_windows_path(fto_path) if fto_path else ""
        self.timeout_s = max(0, int(timeout_s))
        self.reuse_open_project = bool(reuse_open_project)

    def run(self):
        opened_here = False
        try:
            check_port(self.host)
            refusal = check_api_version(self.host, "api_version_refused_calc")
            if refusal:
                self.version_refused.emit(refusal)
                return
            if not self.reuse_open_project:
                self.log.emit(tr_log("opening_project_reading"), "info")
                open_project(self.host, self.fto_path)
                opened_here = True

            self.log.emit(tr_log("calc_ef_started"), "info")
            start = time.monotonic()
            data, diagnostics = self._launch(start)
            elapsed = time.monotonic() - start
            self._log_diagnostics(diagnostics)
            self.success.emit(self._is_calculated(data), elapsed)
        except Exception as e:
            self.error.emit(str(e))
        finally:
            if opened_here:
                self._close_quietly()

    def _launch(self, start: float):
        try:
            return launch_analysis(self.host, timeout=self.timeout_s or None)
        except requests.Timeout:
            elapsed = time.monotonic() - start
            raise RuntimeError(tr_log(
                "calc_ef_timeout_exceeded",
                elapsed=_fmt_hms(elapsed),
                timeout=self.timeout_s,
            ))
        except requests.ConnectionError as e:
            raise RuntimeError(tr_log("calc_ef_connection_lost", details=str(e)))

    def _log_diagnostics(self, diagnostics):
        for severity, message in diagnostics:
            if severity in ("error", "warning"):
                self.log.emit(message, "error" if severity == "error" else "warn")

    def _is_calculated(self, data) -> bool:
        # Le flag data est faux des qu'une erreur moteur, meme non bloquante, est signalee
        try:
            return bool(get_analysis_model_status(self.host).get("femIsCalculated"))
        except Exception:
            return bool(data)

    def _close_quietly(self):
        try:
            close_project(self.host)
        except Exception:
            pass


class IfcExportWorker(QThread):
    """Execute l'export IFC hors du thread de l'interface (appels HTTP bloquants)."""
    log = Signal(str, str)
    success = Signal()
    error = Signal(str)
    version_refused = Signal(str)

    def __init__(self, export_fn, kwargs):
        super().__init__()
        self.export_fn = export_fn
        self.kwargs = kwargs

    def run(self):
        try:
            check_port(self.kwargs["host"])  # API injoignable : erreur, pas un refus de version
            refusal = check_api_version(self.kwargs["host"], "api_version_refused_ifc")
            if refusal:
                self.version_refused.emit(refusal)
                return
            self.export_fn(logger=lambda message, level="info": self.log.emit(str(message), level), **self.kwargs)
            self.success.emit()
        except Exception as e:
            self.error.emit(str(e))


class BuildLoadsWorker(QThread):
    """Worker QThread pour la construction des polydata de charges (thread-safe VTK).

    Ne (re)construit que les types de charges marques 'build' (ceux dont la
    visibilite ou les donnees ont reellement change - cf. MainWindow._loads_dirty) ;
    'keep' et 'clear' ne declenchent aucun calcul de geometrie. Emet un signal
    avec les polydata prets ; le thread principal cree ensuite les acteurs et
    les ajoute au renderer (non thread-safe).
    """
    progress = Signal(int, str)
    finished_batch = Signal(dict)
    error = Signal(str)

    def __init__(self, viewer_widget, punctual_action: str, linear_action: str, planar_action: str):
        super().__init__()
        self._viewer = viewer_widget
        self._punctual_action = punctual_action
        self._linear_action   = linear_action
        self._planar_action   = planar_action
        self._cancelled       = False

    def cancel(self):
        """Demande l'annulation - le worker se terminera apres l'etape courante."""
        self._cancelled = True

    @staticmethod
    def _active_count(loads, build: bool, case_filter):
        if not build or not loads:
            return 0
        return len([ld for ld in loads if case_filter is None or ld.get("load_case_eid") in case_filter])

    def run(self):
        try:
            v = self._viewer
            batch = {
                "punctual_action": self._punctual_action,
                "linear_action":   self._linear_action,
                "planar_action":   self._planar_action,
            }

            total = (
                self._active_count(v._punctual_load_data, self._punctual_action == "build", v._punctual_load_case_filter)
                + self._active_count(v._linear_load_data, self._linear_action == "build", v._linear_load_case_filter)
                + self._active_count(v._planar_load_data, self._planar_action == "build", v._planar_load_case_filter)
            )
            done = 0
            last_pct = -1

            def _progress_cb():
                nonlocal done, last_pct
                done += 1
                if not total:
                    return
                pct = done * 100 // total
                if pct != last_pct:
                    last_pct = pct
                    self.progress.emit(pct, tr_ui("progress_build_loads", done=done, total=total))

            # --- Charges ponctuelles ---
            if self._punctual_action == "build" and v._punctual_load_data:
                batch["punctual"] = v._build_punctual_load_polydata_batch(
                    v._punctual_load_data,
                    v.effective_load_scale("punctual"),
                    case_filter=v._punctual_load_case_filter,
                    progress_cb=_progress_cb,
                )
                batch["punctual_color"] = v.punctual_load_color
            elif self._punctual_action == "build":
                batch["punctual"] = {"arrows": None}
                batch["punctual_color"] = v.punctual_load_color

            if self._cancelled:
                return

            # --- Charges linéaires ---
            if self._linear_action == "build" and v._linear_load_data:
                batch["linear"] = v._build_linear_load_polydata_batch(
                    v._linear_load_data,
                    v.effective_load_scale("linear"),
                    case_filter=v._linear_load_case_filter,
                    global_data=v._linear_load_data,
                    progress_cb=_progress_cb,
                )
                batch["linear_color"] = v.linear_load_color
            elif self._linear_action == "build":
                batch["linear"] = {"arrows": None, "tubes": None}
                batch["linear_color"] = v.linear_load_color

            if self._cancelled:
                return

            # --- Charges surfaciques ---
            if self._planar_action == "build" and v._planar_load_data:
                batch["planar"] = v._build_planar_load_polydata_batch(
                    v._planar_load_data,
                    v.effective_load_scale("planar"),
                    case_filter=v._planar_load_case_filter,
                    global_data=v._planar_load_data,
                    progress_cb=_progress_cb,
                )
                batch["planar_color"] = v.planar_load_color
            elif self._planar_action == "build":
                batch["planar"] = {"arrows": None, "tubes": None, "fill": None}
                batch["planar_color"] = v.planar_load_color

            if self._cancelled:
                return

            self.progress.emit(100, tr_ui("progress_apply_loads"))
            self.finished_batch.emit(batch)
        except Exception:
            import traceback
            self.error.emit(traceback.format_exc())


class BuildProfilesWorker(QThread):
    """Worker QThread pour la construction du solide des profils (switch vers
    un mode 'Profilés + ...'). Construit le polydata en arriere-plan
    (thread-safe VTK, pas de creation d'acteur) et emet une progression par
    element traite ; le thread principal cree ensuite l'acteur et l'ajoute au
    renderer (non thread-safe), comme pour BuildLoadsWorker.
    """
    progress = Signal(int, str)
    finished_ok = Signal(object)
    error = Signal(str)

    def __init__(self, viewer_widget, mode: str, line_indexes, filtered_lines, filtered_line_sections):
        super().__init__()
        self._viewer = viewer_widget
        self._mode = mode
        self._line_indexes = line_indexes
        self._filtered_lines = filtered_lines
        self._filtered_line_sections = filtered_line_sections

    def run(self):
        try:
            def _cb(done, total):
                pct = int(done * 100 / total) if total else 100
                self.progress.emit(pct, tr_ui("progress_build_profiles", done=done, total=total))

            base_pd = self._viewer._build_profiles_polydata(
                self._filtered_lines,
                self._filtered_line_sections,
                element_indexes=self._line_indexes,
                progress_cb=_cb,
            )
            self.finished_ok.emit(base_pd)
        except Exception:
            import traceback
            self.error.emit(traceback.format_exc())


_DISPLAY_MODE_LOG_MAP = {
    "wireframe": "mode_wireframe",
    "hidden_faces": "mode_hidden_faces",
    "wire_hidden": "mode_wire_hidden",
    "full": "mode_full",
    "profiles_hidden": "mode_profiles_hidden",
    "profiles_full": "mode_profiles_full",
    "profiles_wire": "mode_profiles_wire",
}

_PROFILE_MODES = ("profiles_hidden", "profiles_full", "profiles_wire")


_EXPORT_COMP_KIND = {
    "dx": "section_length", "dy": "section_length", "dz": "section_length", "d": "section_length",
    "fx": "force", "fy": "force", "fz": "force",
    "mx": "moment", "my": "moment", "mz": "moment",
    "sxxMin": "stress", "sxxMax": "stress", "sxyMin": "stress", "sxyMax": "stress",
    "sxzMin": "stress", "sxzMax": "stress", "sv": "stress",
}


class SystemsTree(QTreeWidget):
    """Arbre aux branches classiques (traits pointilles, boites +/-) : qt-material n'en dessine pas."""

    def drawBranches(self, painter, rect, index):
        indent = self.indentation()
        half = 4
        cy = rect.top() + rect.height() // 2
        x0 = rect.right() + 1 - indent
        cx = x0 + indent // 2
        model = index.model()
        has_children = model.hasChildren(index)

        def has_next(idx):
            return idx.row() < model.rowCount(idx.parent()) - 1

        color = QColor(viewer_config.FG_DIM)
        painter.save()
        painter.setPen(QPen(color, 1, Qt.DotLine))
        gap = half if has_children else 0
        if index.parent().isValid() or index.row() > 0:
            painter.drawLine(cx, rect.top(), cx, cy - gap)
        if has_next(index):
            painter.drawLine(cx, cy + gap, cx, rect.bottom())
        painter.drawLine(cx + gap, cy, x0 + indent - 2, cy)
        parent, px = index.parent(), cx - indent
        while parent.isValid():
            if has_next(parent):
                painter.drawLine(px, rect.top(), px, rect.bottom())
            parent, px = parent.parent(), px - indent
        if has_children:
            painter.setPen(QPen(color, 1))
            painter.drawRect(cx - half, cy - half, 2 * half, 2 * half)
            painter.drawLine(cx - 2, cy, cx + 2, cy)
            if not self.isExpanded(index):
                painter.drawLine(cx, cy - 2, cx, cy + 2)
        painter.restore()


def _set_checked_silently(btn, checked):
    """Coche le bouton sans emettre toggled : le viewer est deja dans cet etat."""
    if btn is not None and btn.isChecked() != bool(checked):
        btn.blockSignals(True)
        btn.setChecked(bool(checked))
        btn.blockSignals(False)


def _refresh_measure_units(viewer):
    """La cote affichee dans la scene suit les unites choisies."""
    if viewer is not None and viewer._measure.mode:
        viewer._measure.refresh()


class MainWindow(QMainWindow):
    def __init__(self, app=None):
        super().__init__()
        set_language(self._read_saved_language())
        self.app_ref = app
        self.app_icon = load_app_icon("cube.ico", "cube.png", "icon.ico", "icon.png")
        if not self.app_icon.isNull():
            self.setWindowIcon(self.app_icon)
        self.setWindowTitle(f"{tr_ui('app_title')} - v{APP_VERSION}")
        self.resize(1550, 1020)
        self.worker = None
        self.viewer = None
        self.view_front_btn = None
        self.view_left_btn = None
        self.view_top_btn = None
        self.view_iso_btn = None
        self.flight_btn = None
        self.filter_btn = None
        self.clear_filter_btn = None
        self.camera_btn = None
        self.invert_btn = None
        self.scene_light_btn = None
        self.window_select_btn = None
        self.minimap_btn = None
        self.clip_btn = None
        self.frame_btn = None
        self.measure_distance_btn = None
        self.measure_angle_btn = None
        self.shortcut_window_select = None
        self.zoom_window_btn = None
        self.shortcut_zoom_window = None
        self.shortcut_view_front_back = None
        self.shortcut_view_left_right = None
        self.shortcut_view_top_bottom = None
        self.shortcut_view_iso = None
        # True => le prochain clic affiche la vue "de depart" (face / gauche / dessus)
        self._front_is_back = True
        self._left_is_right = True
        self._top_is_bottom = True
        self.cmb_display_mode = None
        self.transparency_slider = None
        self.transparency_value_label = None
        self.profiles_transparency_slider = None
        self.profiles_transparency_value_label = None
        self.theme_name = DEFAULT_THEME
        self._scene_light_dialog = None
        set_active_theme(self.theme_name)
        self.api_server_exe = DEFAULT_API_SERVER_EXE
        self.api_host = DEFAULT_HOST
        self.api_on_btn = None
        self.api_off_btn = None
        self.api_restart_btn = None
        self.api_server_process = None
        self.act_theme_dark = None
        self.act_theme_light = None
        self._pending_language = None
        self.act_view_projection_perspective = None
        self.act_view_projection_orthogonal = None
        self.act_minimap_bottom_left = None
        self.act_minimap_bottom_right = None
        self.act_minimap_size_large = None
        self.act_minimap_size_small = None
        self.view_projection_mode = DEFAULT_VIEW_PROJECTION
        self.png_export_scale = DEFAULT_PNG_EXPORT_SCALE
        self.png_export_mode = DEFAULT_PNG_EXPORT_MODE
        self.html_export_loads = False
        self.html_export_loads_hidden = True
        self.html_export_grid = True
        self.html_export_wire = True
        self.calc_ef_timeout = DEFAULT_CALC_EF_TIMEOUT
        self.calc_btn = None
        self.calc_worker = None
        self._ifc_worker = None
        self._calc_elapsed_timer = None
        self._calc_start_ts = 0.0
        self._calc_launch_fto = ""
        self._calc_reload_fto = ""
        self._pending_expect_results = False
        self.api_server_started_by_viewer = False
        self.load_progress_container = None
        self.load_progress_label = None
        self.load_progress_bar = None
        self.side_tabs = None
        self.side_tabs_row2 = None
        self.side_content_stack = None

        self.title_bar = None
        self._suspend_config_save = False
        self.current_model_data: Optional[ModelDataDict] = None
        self.current_sections = []
        self.current_thicknesses = []
        self.current_materials = []
        self.current_section_counts: dict = {}
        self.current_thickness_counts: dict = {}
        self.current_material_counts: dict = {}
        self.selected_sections = set()
        self.selected_thicknesses = set()
        self.selected_materials = set()
        self.filter_dialog_tab_index = 0
        self.properties_container = None
        self.properties_layout = None
        self.systems_tree = None
        self.systems_empty_label = None
        self.status_content = None
        self.status_empty_label = None
        self.status_widgets = {}
        self.results_container = None
        self.results_layout = None
        self.results_scroll = None
        self.analysis_results_status_label = None
        self.analysis_results_combo = None
        self.analysis_results_value_combo = None
        self.analysis_results_component_combo = None
        self.analysis_results_apply_btn = None
        self.analysis_results_export_btn = None
        self.analysis_results_output_container = None
        self.current_linear_diagram_payload = None
        self.current_results_cases_combinations = []
        self.current_analysis_selection = {}
        self._current_multi_selection = []   # liste complète lors d'une sélection multiple
        self._multi_linear_pending = []      # file d'attente pour chargement multi-filaires
        self._multi_linear_params = {}       # paramètres partagés du chargement multi
        self.analysis_results_worker = None
        self.current_analysis_result_value_label = tr_ui("analysis_result_displacements")
        self.current_analysis_result_type_label = tr_ui("analysis_result_displacements")
        self.current_analysis_result_family_key = "deplacements"
        self.current_analysis_result_component_label = "d"
        self.current_model_has_analysis_results = False
        self.current_analysis_status = {}
        self.project_session = None
        self._fem_nodes: list = []
        self._fem_connectivity_by_eid: dict = {}
        # Charges ponctuelles
        self._punctual_load_cases: list = []   # [{eid, label}, ...]
        self.chk_punctual_loads = None
        self.spin_punctual_load_scale = None
        self.chk_load_auto_scale = None
        # Charges linéaires
        self._linear_load_cases: list = []
        self.chk_linear_loads = None
        self.cmb_linear_load_case = None
        self.spin_linear_load_scale = None

        self._planar_load_cases: list = []
        self.chk_planar_loads = None
        self.spin_planar_load_scale = None
        self._loads_worker = None   # BuildLoadsWorker en cours
        self._loads_dirty = {"punctual": True, "linear": True, "planar": True}   # types a (re)construire
        self._profiles_worker = None   # BuildProfilesWorker en cours
        self._profiles_pending_mode = None   # reconstruction demandee pendant un build
        self._loads_debounce_timer = None   # QTimer pour debounce des changements rapides
        self.results_sections_state = {
            "linear_section": True,
            "linear_material": True,
            "planar_thickness": True,
            "planar_material": True,
            "load_area": True,
        }

        self.model_check = ModelCheckController(self)
        self._build_ui()
        self._apply_style()
        self._build_menu()
        self._load_or_create_config()

    def _config_path(self):
        return os.path.join(get_app_dir(), CONFIG_FILE)

    def _read_saved_language(self):
        path = os.path.join(get_app_dir(), CONFIG_FILE)
        if not os.path.isfile(path):
            return DEFAULT_LANGUAGE
        cfg = configparser.ConfigParser()
        cfg.read(path, encoding="utf-8")
        code = cfg["general"].get("language", DEFAULT_LANGUAGE) if cfg.has_section("general") else DEFAULT_LANGUAGE
        return code if code in LANGUAGES else DEFAULT_LANGUAGE

    def _script_dir(self):
        return get_app_dir()

    def _resolve_initial_browse_dir(self):
        raw_path = ""
        if hasattr(self, "fto_edit") and self.fto_edit is not None:
            raw_path = self.fto_edit.text().strip()
        candidate = normalize_windows_path(raw_path) if raw_path else ""
        if candidate and os.path.isfile(candidate):
            return os.path.dirname(candidate)
        if candidate and os.path.isdir(candidate):
            return candidate
        return self._script_dir()

    def _format_color(self, color):
        return ",".join(f"{float(v):.6f}" for v in color)

    def _parse_color(self, value, fallback):
        try:
            parts = [float(part.strip()) for part in str(value).split(",")]
            if len(parts) != 3:
                return fallback
            return tuple(max(0.0, min(1.0, v)) for v in parts)
        except Exception:
            return fallback

    @staticmethod
    def _is_checked(widget, default=False):
        return default if widget is None else widget.isChecked()

    def _config_general(self):
        return {
            "theme": self.theme_name,
            "language": getattr(self, "_pending_language", None) or get_language(),
            "api_server_exe": self.api_server_exe,
            "api_url": self.api_host,
            "last_fto_path": normalize_windows_path(self.fto_edit.text().strip()) if getattr(self, "fto_edit", None) is not None else "",
            "view_projection": self.view_projection_mode,
            "png_export_scale": str(self.png_export_scale),
            "png_export_mode": self.png_export_mode,
            "html_export_loads": "1" if self.html_export_loads else "0",
            "html_export_loads_hidden": "1" if self.html_export_loads_hidden else "0",
            "html_export_grid": "1" if self.html_export_grid else "0",
            "html_export_wire": "1" if self.html_export_wire else "0",
            "calc_ef_timeout": str(self.calc_ef_timeout),
            "minimap_corner": "bottom_right" if self._is_checked(self.act_minimap_bottom_right) else "bottom_left",
            "minimap_size": "small" if self._is_checked(self.act_minimap_size_small) else "large",
            "minimap_visible": "true" if self._is_checked(self.minimap_btn) else "false",
            "clip_box_margin_pct": str(self.viewer.get_clip_box_margin()),
            "grid_visible": "true" if self._is_checked(getattr(self, "chk_grid", None), True) else "false",
            "grid_step_x": str(self.viewer.get_grid_step()[0]),
            "grid_step_y": str(self.viewer.get_grid_step()[1]),
        }


    def _config_styles(self):
        return {
            "linear_width": str(self.viewer.linear_line_width),
            "planar_width": str(self.viewer.planar_line_width),
            "opening_width": str(self.viewer.opening_line_width),
            "load_area_width": str(self.viewer.load_area_line_width),
            "support_punctual_size": str(self.viewer.support_punctual_size),
            "support_punctual_line_width": str(self.viewer.support_punctual_line_width),
            "support_linear_line_width": str(self.viewer.support_linear_line_width),
            "support_planar_line_width": str(self.viewer.support_planar_line_width),
            "selection_line_width": str(self.viewer.selection_line_width),
            "mesh_width": str(self.viewer.mesh_line_width),
            "punctual_load_line_width": str(self.viewer.punctual_load_line_width),
            "linear_load_line_width": str(self.viewer.linear_load_line_width),
            "planar_load_line_width": str(self.viewer.planar_load_line_width),
            "clip_edge_width": str(self.viewer.get_clip_box_edge_width()),
        }


    def _config_colors(self):
        return {
            "linear_color": self._format_color(self.viewer.linear_color),
            "planar_color": self._format_color(self.viewer.planar_color),
            "opening_color": self._format_color(self.viewer.opening_color),
            "load_area_color": self._format_color(self.viewer.load_area_color),
            "support_punctual_color": self._format_color(self.viewer.support_punctual_color),
            "support_linear_color": self._format_color(self.viewer.support_linear_color),
            "support_planar_color": self._format_color(self.viewer.support_planar_color),
            "selection_color": self._format_color(self.viewer.selection_color),
            "mesh_color": self._format_color(self.viewer.mesh_color),
            "punctual_load_color": self._format_color(self.viewer.punctual_load_color),
            "linear_load_color": self._format_color(self.viewer.linear_load_color),
            "planar_load_color": self._format_color(self.viewer.planar_load_color),
            "clip_box_color": self._format_color(self.viewer.get_clip_box_style()[0]),
            "clip_edge_color": self._format_color(self.viewer.get_clip_box_style()[1]),
        }

    def save_config(self):
        if self.viewer is None or self._suspend_config_save:
            return

        cfg = configparser.ConfigParser()
        cfg["general"] = self._config_general()
        cfg["styles"] = self._config_styles()
        cfg["colors"] = self._config_colors()
        cfg[mc.SECTION] = self.model_check.thresholds.to_section()
        cfg["units"] = display_units.get_state_ini()
        write_ini_atomic(cfg, self._config_path())

    def _load_or_create_config(self):
        path = self._config_path()
        if not os.path.isfile(path):
            self.apply_theme(self.theme_name)
            self.apply_view_projection(self.view_projection_mode, save=False)
            self.save_config()
            return

        cfg = configparser.ConfigParser()
        cfg.read(path, encoding="utf-8")
        self.model_check.thresholds = mc.Thresholds.from_section(cfg[mc.SECTION] if cfg.has_section(mc.SECTION) else None)
        config_updated = False

        self._suspend_config_save = True
        try:
            general = cfg["general"] if cfg.has_section("general") else {}
            styles = cfg["styles"] if cfg.has_section("styles") else {}
            colors = cfg["colors"] if cfg.has_section("colors") else {}

            self.api_server_exe = general.get("api_server_exe", DEFAULT_API_SERVER_EXE)
            loaded_url = general.get("api_url", DEFAULT_HOST).strip().rstrip("/") or DEFAULT_HOST
            self.api_host = loaded_url
            if getattr(self, "host_edit", None) is not None:
                self.host_edit.setText(self.api_host)
            loaded_theme = general.get("theme", self.theme_name)
            if loaded_theme not in QT_MATERIAL_THEMES:
                loaded_theme = DEFAULT_THEME

            loaded_projection = str(general.get("view_projection", DEFAULT_VIEW_PROJECTION) or DEFAULT_VIEW_PROJECTION).strip().lower()
            if loaded_projection not in ("perspective", "orthogonal"):
                loaded_projection = DEFAULT_VIEW_PROJECTION
            if not (cfg.has_section("general") and "view_projection" in cfg["general"]):
                config_updated = True
            self.view_projection_mode = loaded_projection

            try:
                loaded_png_scale = int(str(general.get("png_export_scale", DEFAULT_PNG_EXPORT_SCALE)).strip())
            except (TypeError, ValueError):
                loaded_png_scale = DEFAULT_PNG_EXPORT_SCALE
            self.png_export_scale = max(PNG_EXPORT_SCALE_MIN, min(PNG_EXPORT_SCALE_MAX, loaded_png_scale))

            loaded_png_mode = str(general.get("png_export_mode", DEFAULT_PNG_EXPORT_MODE) or DEFAULT_PNG_EXPORT_MODE).strip().lower()
            if loaded_png_mode not in ("multiplier",) + tuple(PNG_EXPORT_RESOLUTIONS.keys()):
                loaded_png_mode = DEFAULT_PNG_EXPORT_MODE
            self.png_export_mode = loaded_png_mode
            self.html_export_loads = str(general.get("html_export_loads", "0")).strip().lower() in ("1", "true")
            self.html_export_loads_hidden = str(general.get("html_export_loads_hidden", "1")).strip().lower() in ("1", "true")
            self.html_export_grid = str(general.get("html_export_grid", "1")).strip().lower() in ("1", "true")
            self.html_export_wire = str(general.get("html_export_wire", "1")).strip().lower() in ("1", "true")
            if not (cfg.has_section("general") and "png_export_mode" in cfg["general"]):
                config_updated = True

            try:
                loaded_calc_timeout = int(str(general.get("calc_ef_timeout", DEFAULT_CALC_EF_TIMEOUT)).strip())
            except (TypeError, ValueError):
                loaded_calc_timeout = DEFAULT_CALC_EF_TIMEOUT
            self.calc_ef_timeout = max(0, min(CALC_EF_TIMEOUT_MAX, loaded_calc_timeout))

            display_units.load_state_ini(
                dict(cfg["units"]) if cfg.has_section("units") else {}
            )
            if not cfg.has_section("units"):
                config_updated = True

            last_fto_path = normalize_windows_path(general.get("last_fto_path", "").strip())
            if last_fto_path and os.path.isfile(last_fto_path):
                self.fto_edit.setText(last_fto_path)
            else:
                self.fto_edit.setText("")

            self.viewer.set_line_widths(
                float(styles.get("linear_width", self.viewer.linear_line_width)),
                float(styles.get("planar_width", self.viewer.planar_line_width)),
                float(styles.get("opening_width", self.viewer.opening_line_width)),
                float(styles.get("load_area_width", self.viewer.load_area_line_width)),
            )
            self.viewer.set_support_styles(
                float(styles.get("support_punctual_size", self.viewer.support_punctual_size)),
                float(styles.get("support_punctual_line_width", self.viewer.support_punctual_line_width)),
                float(styles.get("support_linear_line_width", self.viewer.support_linear_line_width)),
                float(styles.get("support_planar_line_width", self.viewer.support_planar_line_width)),
            )
            self.viewer.set_colors(
                self._parse_color(colors.get("linear_color", self._format_color(self.viewer.linear_color)), self.viewer.linear_color),
                self._parse_color(colors.get("planar_color", self._format_color(self.viewer.planar_color)), self.viewer.planar_color),
                self._parse_color(colors.get("opening_color", self._format_color(self.viewer.opening_color)), self.viewer.opening_color),
                self._parse_color(colors.get("load_area_color", self._format_color(self.viewer.load_area_color)), self.viewer.load_area_color),
                self._parse_color(colors.get("support_punctual_color", self._format_color(self.viewer.support_punctual_color)), self.viewer.support_punctual_color),
                self._parse_color(colors.get("support_linear_color", self._format_color(self.viewer.support_linear_color)), self.viewer.support_linear_color),
                self._parse_color(colors.get("support_planar_color", self._format_color(self.viewer.support_planar_color)), self.viewer.support_planar_color),
            )
            self.viewer.set_selection_style(
                self._parse_color(colors.get("selection_color", self._format_color(self.viewer.selection_color)), self.viewer.selection_color),
                float(styles.get("selection_line_width", self.viewer.selection_line_width)),
            )
            self.viewer.set_mesh_style(
                self._parse_color(colors.get("mesh_color", self._format_color(self.viewer.mesh_color)), self.viewer.mesh_color),
                float(styles.get("mesh_width", self.viewer.mesh_line_width)),
            )
            self.viewer.set_punctual_load_style(
                self._parse_color(colors.get("punctual_load_color", self._format_color(self.viewer.punctual_load_color)), self.viewer.punctual_load_color),
                float(styles.get("punctual_load_line_width", self.viewer.punctual_load_line_width)),
            )
            self.viewer.set_linear_load_style(
                self._parse_color(colors.get("linear_load_color", self._format_color(self.viewer.linear_load_color)), self.viewer.linear_load_color),
                float(styles.get("linear_load_line_width", self.viewer.linear_load_line_width)),
            )
            self.viewer.set_planar_load_style(
                self._parse_color(colors.get("planar_load_color", self._format_color(self.viewer.planar_load_color)), self.viewer.planar_load_color),
                float(styles.get("planar_load_line_width", self.viewer.planar_load_line_width)),
            )
            self.apply_view_projection(self.view_projection_mode, save=False)
            self.apply_minimap_corner(general.get("minimap_corner", "bottom_left"), save=False)
            self.apply_minimap_size(general.get("minimap_size", "large"), save=False)
            if self.minimap_btn is not None:
                self.minimap_btn.setChecked(general.get("minimap_visible", "false").strip().lower() == "true")
            box_color, edge_color = self.viewer.get_clip_box_style()
            self.viewer.set_clip_box_style(
                self._parse_color(colors.get("clip_box_color", self._format_color(box_color)), box_color),
                self._parse_color(colors.get("clip_edge_color", self._format_color(edge_color)), edge_color),
                float(styles.get("clip_edge_width", self.viewer.get_clip_box_edge_width())),
            )
            try:
                self.viewer.set_clip_box_margin(float(general.get("clip_box_margin_pct", self.viewer.get_clip_box_margin())))
            except ValueError:
                pass
            self.chk_grid.setChecked(general.get("grid_visible", "true").strip().lower() == "true")
            try:
                self.viewer.set_grid_step(
                    float(general.get("grid_step_x", self.viewer.get_grid_step()[0])),
                    float(general.get("grid_step_y", self.viewer.get_grid_step()[1])),
                )
            except ValueError:
                pass
            self.apply_theme(loaded_theme)
        finally:
            self._suspend_config_save = False
        if config_updated:
            self.save_config()
    # Donnees PNG (56x56) generees depuis les SVG fournis par l'utilisateur.
    # Chaque entree est une chaine base64 representant l'image PNG.
    _SVG_ICON_DATA = {
        "front_back": (
            'iVBORw0KGgoAAAANSUhEUgAAADgAAAA4CAYAAACohjseAAAABmJLR0QA/wD/AP+gvaeTAAAFCUlE'
            'QVRoge3aSYxVRRQG4K+bRiTakCDazhMxjhgCoqKw0oUaMUajURNdqRslxsREjSYOcaFx4RCjYWOc'
            'E0ncCEIUFTQoIDjEkUbAAbAVmUERkG4Xda/cvsPr995973WH8CcVmvuqTp2/6tSpU6eK1mAcnsVG'
            'fIs7cXiL+m4qJuEV7EVfqmzDMzhp0LSrEx24HktlSXVja+rbXryJCwdD2VrQibvwsyyxRbgOwwTT'
            'vB0/5NRbjlswvLWqV8YxeBib9Vd2N2bh/IJ27bgUs2WJ/hbJHNM8tQfGRPnra6uwto6vQdYEzMSu'
            'lKwd0fczG6b1AGjHdMyXHfVVgokeVkJ+lzBzf6Zk74v6nI62EvILUWndJNdXozBCWIvf5PT3VaTL'
            'yEZ0dLQwoptkR3S21ni+qVFfvSkd/sDjOLYeoUVrIt67TiyrdR04Ler7r5RO/wi+YPxAAtpxFRbI'
            'msVqYX11NkHxWjEWDwieNqljL97FZXmN2vGxLLFPcK3Grq9G4RDcjM9l9X46XfnsVIXtuKJVmjYA'
            'j+i/RtekKxyKdfqT3InncXrL1KwN8Qx+KTuDT+Y1GCuMxIZU5X2YI0QdQwFjcB/Wy67BuarQM96D'
            'vpYdmW7B2TRkD6oRpwpedGdKp9iLnlOP0KlCPPlvSugGYQ86rqzWVSA+chXpMOA+OAUL8ZbgYvNC'
            'oTPwgvw96EWcW45DBh24Actkreg73Cr4jTQ6MUOwvp9wCXwha4YzMCpHwBG4X9b++/A+rhS2nHox'
            'Gvfglxz583G5/AkYh6eEQCTZZjH8niMs3ipmCltIGsOF+PPTnHb1BN0nC+a2JSUrPnJNLmhXtITi'
            'sgJ6Cn5Meqd5wr6YNzvTBPNOd7IZT+CECsSmFCi4EY8JsXAaI3Gb/EC8G3cIB+f4/wMSTM/OvfIP'
            'oqcIs5A++MaB+UVRvXqPXPHBOn2U6pM90cRRWTfZmK6ash3PCc4njVG4W4gm0u0WF3xfEJHOs5CL'
            'hZxN+mAdByJ5OnwU1VlZL8FKoxej0kz1YY9gnnlHrkMUr/H1Bk5nxAR/JN8j1lNWCTM3OqfDyXhd'
            'cBqbBFPOS2l04SH5y2YhrlFd4L8wSTAdg5YtOwTTycujjChQcCJeFvbVpKxdwj47oQpSSSywf9Ab'
            'TjDPfDtylKhkwj1KnNbTBNc2kWBcVug/o+OFQ3S63hLcqHxe9MNI3mr4tQUE+4Q1GGNW4vsevIEL'
            'SpJK4oNI9pqO6I9WIGluXdG/PThP8ORNQbsm5RmrxE5NJIe2dq2bwSTiPps1uP9zaiXBPDLNJthW'
            '5mhTK5JkWmY1B7qJtnQNDoYza6mJJnHQyZTEoJtoS53MYOCgk2lUnwf6DB50Mo1EkkxvE/vpFC6S'
            'iAhuaWJnA6GRMzhOuPhcZ//bnG1wk2wupBllSUKZedG3dSVJtQnXZW8L+ddkf5txdVyxS0joNjN9'
            '0UiCla74VqpwdRDnI4tymWXK0hyC62skVpTd7lXHQ6FJwuXL300gOLdGgvEd4Z6UzPip11nVksrD'
            'UYL5lk1OfZaQGROslK6olN1erfiOpG6UNd9lCVnvKCYY+4O8fG2lPGtDMVHt5pskOCf61lOFzPgO'
            'vtG3yFWhCw+q7n5jeaJd/EZ0g/A6eFFO/bXCbfJYQwDDVL5JKiJYVG/IvfpNYhJekg0e3kvUeTX1'
            '2268pviqekjiSOHR3ErhxcO0xG/j8b3w2OBRYX9rCv4D3RxQAguFHAIAAAAASUVORK5CYII='
        ),
        "left_right": (
            'iVBORw0KGgoAAAANSUhEUgAAADgAAAA4CAYAAACohjseAAAABmJLR0QA/wD/AP+gvaeTAAAFHElE'
            'QVRoge2aXYhVVRTHf3MnzT78KJ1S0CYyG40Q+7Dsi17uQ0UFFUkF9VS9VEQQVBT0QQ/1EKVE0UuU'
            'VFAQQWNK9DEGRk3OFGVWTjma4x011FJTJx3n9rDO7u679zrnfpxz9h2sPxzmzrl777X+d629115r'
            'bwiDk4H7gB+AXcByYG4g2bliFvAksBsoO89RoBsotkq5NFgCvAMcoZrUn8BGfLK9wFLguFYoWy8K'
            'wPXAx/gENgEPA9OANsRq3cCY024YsfgpYVVPxhTgAWALPrG1wC3EW2Yh8CpwyOm3D1gGdOaod02c'
            'BTwL/EG1cn8D7yJuWi9ORyy3C32eXpaV0vXgCoTAKP78WgbMTjH28cCdwI/43tAXfZfLPJ2IuNpX'
            'iuABxEVPzFBegco8deUNUpnPqdERDTakCFqLLCptWQhKwPnACuCwI38v4jFnNDPovKjzAWfQkUjY'
            'eWm1bgIz0WPqYRqY81cDH6Ev348BMzJWuhlMRqbEJnyv6gFuQFzcw3KlQz9wBzIHxxvagZuBL/D1'
            '/hyF5BarwRjwVCBFs8C1SOy0SS5wGz2P/0t8y/i1IEAX8DLwF9V6DyEhx0MRWIU/B0vAI8Cpuatc'
            'H4rASmQjYOv5O+J5NdeKuFX0ELKKeuYPgIlIoP8O39M20mQsNnGw5AwYMtU5LdJhm6PDGLKxrxmL'
            'i8gC8z1wP7IMu5gE3AVswP/11gG3kv0WaiHwGhJ7bXkHgFeA+UqfNiTUvYeEjCXgb7/2Ai+gZ9xt'
            'wDXoKdFvwEPA1BSkCsB1wCfK+CXgUWC60m8KYhw31+xHeWm7YZILmFTnoNNvf/T+nAaITULml+Yh'
            '3wD3RG1cnI1kNHtiOGy3CfYB98YQXg/cDZygCJkJPIOf6owiW6hLE4jNAZ5TFBxF3OxKpU8BiXur'
            '8Vd7leAAlegPyRm3SYk6FcEm1dGs4KY6F6BvoPch1u9Sxp+MWFIbP+4Z1gjamI8eSI8gNZfLlT6m'
            'dNGjCBwEvox5/yAylzQdXsLfqdRN8NfonzXK4AamLLFZGcTMEc19F6GXJOIsa/9IcV7UyFMC+KUO'
            'ggbtwE1RW83fn0DKDy5mI4vBbqSk8RawWGk3FbGk+dHTPiWswXrqIGhjERKnXOuMAG8g88xFO/oe'
            'cQEyFfZnRMw826CSV33WIEEDs9vZqggwLjhB6ZeVGyY9Q1kQNJgA3IZet9kMXGS1PRf4OSdSHsHB'
            '6J9PUxK0cQnwNtVh4APr+/cDkCsDW9XUPgP0ArcDZxIFW6q3cJlUxOpAuUAltS/nIGAY2Ry74+dd'
            'ifsXtgXzIAgVMnmNn4RyIYACmrVCWbCc1xxUhVmfg7poKAu23EVDoiUueixaMKiL1nqXB475RSZo'
            'mGi5i4bE/4tMVvhPLTId6FXt1EKcv0FRAHZGny9GUvwXyfYeWSvmuMFBgBvxC69HkQS1SHoFzaHJ'
            'auudlvVn/YwgOSlQKZ2vVxqao6mTmiRoTqZWWe96cyS2A6ngzYlTqNZFn84GCQ4rBL/OgVgf8fVZ'
            'FXPRr2o1ejZoCH6YA0FzbUyrsNcNcybwkyIgqaptsF0huC4lMeOGaa6NeUiqY+5MEGgIrrTe9TVJ'
            'zLihdpSWKbrQz/CNy9i3A3dE33Vb7xohqI0ZDDOQU9e4u2xLkZsPzRAsAY+jn3UER9JtX/PYhd/+'
            'hHZJ5f5xgcXAm4hr2YqvsNq4P8QI8DpwYUhF02IW8DRyOWED1TcUr0Judgwgl/w68lLiHxCEUquk'
            'YoyDAAAAAElFTkSuQmCC'
        ),
        "top_bottom": (
            'iVBORw0KGgoAAAANSUhEUgAAADgAAAA4CAYAAACohjseAAAG3ElEQVR4nO2beYjVVRTHP+/NuCRa'
            'aFhKtihpQWkrLWppkkv7TjVtFpihVFD5TxYtBBntC0RZVCOUEVRYWRlW0iJUkpSSM6Wpk4aVZqWo'
            'zbz3+uPcO7/zO7/7fjPv9XszQ3Tg8ua93/2dc7/3nuWec+9A9pQD6t2npzHAfGAHsB6YAwxWz+tc'
            '69HkgWmaCCwEdgIl01qAecAow6OO+OR0O+WJA+sLNACfEAfUqlqb+n038AowwfC1WtDlZNVqP+BW'
            '4DuiwReBv1UrIOD0b3oSlgGXI5Ok5eRriCNGIRU6HHgY2EI0UAuiSFJFCyl91iB2OkTJyVNDOw3Z'
            '1ynAy4iKaTX0A24lDCwEVL+n1fc34AlgtJGdmZ1a++oFXAJ8aAapV6KNjkGFWpHkBOmJex2YbMZX'
            'tZ1addgXuAlYZQZk7asaYKGWZqfLgWuB/mp8nbZT23Ek4so3lxHemjGwSux0HXAncJAab6ft9GSg'
            'kXj8qsa+smpWfbUZbAeeBY5T44+pbU59ng8sMcyzsK9aAW01z94BzlZ4cv6PfgFg5Wasp7Q0O32S'
            'KKQBMN492K1mZlcPBWabH2vBfbYCfwK9QYwyBzQBPwJ9kFCAQ19UIHsa+fhZQsJFHtkB1QPPu2d1'
            'ENngMOBeYAPR7FgvVkuPWY0NatUsAIuAaQ6PX7xEoBwEXA98aZh3p7NJcy7bgWeAY0lSe8gbiGy9'
            '9lEP6xGPtIj4ynVluEjToPXAXcTjoCZvagwDmt1L6xA1HWk6Hw88DWxTAmoZ8NM85ApgBrB3ANRg'
            'ZMf1NfA9EvZoUEw9kz+QQH+qYXAwMNe9rNUnCztNs68SsBjRqNCW7EjgEeI7rhLiOLmSKE/bGhD8'
            'EXAF8b3fAOAa4DPTtxo7TbOvvxCPeEIAVA6YimzCdxmeBdc2eoBe0AXAhUjiaQfShKzeIUbQZOA1'
            'YI/q2xk7TbOvFuA+YEQA2EDECX4R4LkSmIlsyGMr6DtMUYzGAy8h6qqZbEX2ficZwWOAR0lPfP3M'
            'llPDlcAsB8LSKOB+ZFWs1rwFnEOU2n2gAV6lOk9DgqPOAUcA9yAOyDqC95H8UJcYhgK3AatVX2un'
            'FtgSRHt6kaSJSGK9w7zzC/AUcIzq6/PXpa7PBoCr1UtTXcc6kjWXAUge9rkRVAK+daAOUP37ApeR'
            'TI5924k4srEBUN7GPw28t9rJGmqA6fF2CqCdFU2TgFdJlgO3IBtdG3QnAAsQdd+E5Jg2FAEMR2Lb'
            'WsO3gKzyxbg9phqn9qr+77IAp6gXLYUKTocBDyBOQQ9oD7JBONfwGkI4fo0FXkB2JZrPNuA54ETT'
            'v1ypwgP0NrgRYLpi6GseHWXFVn0HATcAX5FUqRXAjSQdx16ICi8l6WWbgTsIZ+tpNRgLsAXErioF'
            'qBlq9c0BZwBvEq+2eTvd3/Eeh5QG7WQsQ2JuP8Wzkrpo5gA1MGuno4HHgZ+JYuSZ7pm3EZ+7LUD2'
            'wpqqqZh5gD55b7GDKlbI0JMPGyCT41fsZkRtGw3vevf9J+B0xKmAAMoT5aHVUsnz84lillRwn72J'
            'gjpGTtF9/x0BV6feLZAd5ewKZklFZLBpaubtK0tQMeqyQw1HJfOZo3qzCJGfzHY5eeIznKUwT3oS'
            'S+ZZrY7HvJy8Bfifo65WUU92JWtGFmAtBIdMoF2FiFfWsyIvJ5cn3UayoO40gdz/NpgxeQ2phbcO'
            'yelyGwyFiVpoUHuctTZov2dBXW0CetJyeeKzuh1Rn1rfPKqFpvjUzWcp4HYyvYh27zOQIpOvgGV9'
            '8yi0Vfu35PezRSQtG4xUDoq4ncxaIvSzkNJdI5Kf+XpIiepvNHS0VauGp84/CwiY0cBjwDdIobjd'
            '3HLAbKLzCd0+pvoM2w9guuI3yf32nvu+hsgUOgO0XAXhDZIVhM1ISbSddJkvVCOZCxxohKWpbxrA'
            'dysEaH3CQKQGZI/4fA1oNlInijHQNBZ4kXCVaz7Js4KQ+oYATnS/LXbfm1Q/+365Kt48ylfxziJc'
            'RizLcDhwN8k6ZRtS97iI8nVKP/DrUgA2BwCWq8MuJFnd9nXYo0z/Dv2FvVDTn/KV5lXILUN7ca5P'
            'hQDrjcwByOrbEyxf77klILNijx+azdOQ+53lzgqONv1nBAC+TaSifUhqTdpZSJrWVE0h9e3otOc8'
            '1+9S9WyCAdis+I0j/TSrM3afCYU82kzCHm05UgQuuuZPjD3AH5Dju9ABTRNwO5V57kwpFJOmITFJ'
            'H4b6VdVhYjHRyW4o9jYgpX1PXXrr11LsypSjI4CHiLvzNsTNg5wIl4ji7Vbk8GWc4dPt97Ythe5x'
            'z0FWrMH9lkNOhzcBvwIPAoeqd0L/llA1/QMWZFxHB18wWgAAAABJRU5ErkJggg=='
        ),
        "iso": (
            'iVBORw0KGgoAAAANSUhEUgAAADgAAAA4CAYAAACohjseAAAABmJLR0QA/wD/AP+gvaeTAAADIUlE'
            'QVRoge3aPYgeRRzH8U9iXgRRSKF4hxpBJIXgRR80KrEwEN8IyYFaiAdGAgHLYKWIkNpOO7G2sUkK'
            'Kw2K2omgIGhpoVHxDXxDo6LFzJp1fZ673Z3/+DwH94Xjntnd++18b2b22Z1ZttjcbAvIWMZSQE4U'
            'f+JD/EW54ASvYxcuFGZFcDl2YL8kWcQE3+FLHC0NC+AYfpL+0ZPSsEbuKTHdvJRG7hi+Vih4C77B'
            '0+X1CuFB/IDVXC4SnCb3bN4+D7pyFAjOarm3sTYmsJBpcowUXK9bPoTrhgYWMkuOEYKLOOZ+NF2O'
            'gYJ95Pbi0r6BhWwkxwDBvi33Fh7tE1hIHzl6Cg7plmfzyWvSV44egpttzHVZV3Czy9ER3NHasYxz'
            'eduh/DNv7pS+Y8+MDWgLLuXyiYEZp/EG3hlbiRncjd0K5Pi3IPyGVwdm/IIP8HlJRaawW3rsKaIr'
            'OIbXAjKqsT0gYx8uC8ipQoTgS9Jz2EISIXge3wbkVCFiDP4ft2mjiWjBhSZC8HncEZBThQjBA7gh'
            'IKcKEWPwND4KyKlChOC5gIxqRHTRFVwRkFOFCMEXcCQgpwoRgp/iq4CcKkSMwccDMqqx9UXfgxdx'
            'MCCnClFX0b0BOVWIGIPP4JOAnCpECL4bkFGNiC56G/bkz1fiEdzV2n8ob2tuBpZy+UDrmMN42MWZ'
            'gWtwe+c8D+RjmmWC63NOe97miDSX8w+lgvfjTRdvtvfhpLTi1PBY3tasQN2Uy+1ZgON523Iur+Ce'
            'zrlO5GOuyuVbc/m+XL4EL+MP6SH8P0ykSdMhHMS9A/+mL2vS2mNfTuF7qUdNZYjgtQNOPJYhgjPl'
            'xnTRo/hYGieLwCk8J/Wk97o7xwjeKM3DfFZWrxDWlesyZgzWZKMuuuGYo38LrkpXpkV4J4YBLddX'
            '8Ak8Kb//NWcGdcs2m6GL9uqWbdZrwVW8Mrxe1Rjdcg3tFtwpTccPWVmNpt2Cg1uuYdbN9u+4Ov+e'
            'N8Ut1zDBr9L93SKwhp+ltxpHv1zXvuyvSCu1F3LwvGlesj2M98eGbOt8vlnMM2IU5/HFvCuxxTz5'
            'G9qimV6Q3VxVAAAAAElFTkSuQmCC'
        ),
        "filter": (
            'iVBORw0KGgoAAAANSUhEUgAAADgAAAA4CAYAAACohjseAAAABmJLR0QA/wD/AP+gvaeTAAAI5UlE'
            'QVRoge1aXXAT1xX+zt2VcQAH24Atfkoc8CDZsta2xE8ppDUtkARCnuAhA5M+pOlTH1Ie0rRpXzKd'
            'TqcZ2mn70k7TBzp5ycAwJZQ2E5LWbSelBCQb/Vi2Y1wT08i/JbbHP7J27+mDkbQSWlm2FxNm+J7u'
            'zznnnm/37tl7zi7wCA83aKEKtbW1K+6HI8Wip6cnsRD5ogjWNvi3qYLrCVTNzGJxrtkDIpIMHlQl'
            'dUQigZvzyheabGlpUQdGJr4O4hrbPLQRTPh0tYM+DAQCSSuZgndjcHSs5YtKDgCIsWUygf0FZawm'
            'ajVts8rq4VSfmQ1WRJcK/U7SUKSdjhYLh2IIHWoFGXI7EanpCUW+39ne3pdPR803CAAOWVLHNMeD'
            'iKQilUvRG9cGbPZ5UdA0rTsJx/OpeCANqgPQl0/WeosKY0O6zbIvGv1ikAOAUCg0xJJ6Un0BqraS'
            'tSJIzFSa6Yn/2eeePRAKxkzdElhwsSSY1SFim/yyDUR6jk/H88aTB/pOWw48Iviw46ElKKWS4/vZ'
            'vHHCiqBkZj3VYZYP9ICdDyzp8XSbMQUg7+HD8g6SQp+n2xJbbPVuyTiukMj4JAq8xqy3qMStdJNQ'
            '7vH4am3zb4lwe3vrmWX6PW2Ae61kLQkqMtHFzEbaiEJ7a5qayu1zc3HwePZUMnhHeoAo4ZAzlgQV'
            'q4nh4eHZtes3O4jYeXdIVZhq1lVs7Rsd7Z+1z+Xi4fHsdBqKfpjmTi53QddikRtxKx1LggAwOvxZ'
            'fK3TuZFAqwGAgBKhJp94YvOm3ng8bpmD3Q9s9+7cytAPEeBIjRHE7c5w4F+F9ObN6GtqWkpXlE0c'
            'JXBFaoxBdxITZRf7+lpnlub2vdjeuGeT0HUfCWOLZJSrTLcNlSeIyWmO7BI0JKfH/jJfCaOokoXf'
            '7185lZTPM2dCMxgjCif+FI1Gl7xdXXv3linjMz9gkkfBVIc8sYGBWSLugBT/ZuY/Otc//mFra6ue'
            'x1wWCm7RFOLxeHJt+bZbUPSt6f1PWClJbPDWu2/29fUtOgF2e/2vUUI/C/BBgKpgcdEJUABygrAD'
            'BO/UTCI8PBj/dD77RREEgNHR/tmyjdX9DomtIHLMLUqrJ6dmq/Z/bV9vR0fHgjIOTTu0qsJZfomY'
            'v03AY8XoMObYE+AE8OL6aqccGRr4ZyGdBZcN3e5da1FiPAfmzOlG4FbnjeBlWJwmcqFph1Ylefhj'
            'gOpzGIwz8IHCuChEsispxCigPMlMbkXSU0zyCIDSHHO/iIWDp6zWWjBBANimaVUqq0fMEU0Q3+wI'
            'tf0Vcxe6EMjl9V0WwDfSvIgMMP++VJHfa29v/9xKcXtj4yZFKj8FcDKHxauxUPDNvIsVQygfXM3N'
            'G5HEM1nFH3BXZ7jt7wX1GnyvC8KPTUOTzHixMxI8X+zabq/vZQJ+g0wwSkjGrq5IMJQrW/QzmIvR'
            'gYGJDVVfGmGBbUhfKFq3rnrj7MhQfCifjt/vX6NLvIPUM0ekM+PEQsgBwMhQPFhV5bwDomfvDqlC'
            'wD08GD+TK7ukdCkSudZvsMjalsxyp6Zpq/LJTyb4hwAqMiPydwsh5/F40ieYjkjbrwFcyqyL/R5P'
            '085cnSXng93ha71E4kqqT0TqrBSNeYWJjqYdAsYef6zktSKXEfVe/2kpVky5vb52t3vX2jkb9H2Y'
            'Lq4U4pv3KBa5QEHEQtcjTJxOWUiotbm23U1friHw9rQM472rV6+Oz2fb7/c76rz+txl8CoBCQKNw'
            '6McAoDMcCAO4YhI/kKtvW0YvJUVTbWZZ2tCwe332QsmdMAU1FnzBPF/fuKO5XvM9ZR7z+/0rp2b5'
            'AsAvmIYNEqIt1SHCZdOcy+XaW5a9rk3gVY7/mvu6MrMmS0CXWUmzItRYql3f4DvJUgaZ8Y86zf8W'
            'AOH1eiumk/J9AM+a1GbBOBG9cf3jzML4xGxXVaezisCWpfuFYo2uT0+a+mwoWS9kKbiSOPNW0qf1'
            'dKRlwtMZRX7J7fWV6oAXDM1kYlIQjkXDwfey7DLGyPSy04mzctZlKzoRU9bzpqqOzBZm8QcA6YMz'
            'ASeALHJ3GHwwGsomBwACyCJEihzPmV8eSFKyPlYaQt+dasci1y8L4hdgImnCgJC8vzPcdiXPHEDs'
            'MZstYc56VJaNIM9wK0whnRhHzfPRUNs5ME4im+RNA8reaLTthqVd0GFTNxYKhcxPyvIR7O4OjAAI'
            'px0jHKjVdm82y8QiwXcI8hiACIBLQir7usPXLOstnkb/PmRtZbqUK2NbkCkKJN8Gi58BAAGlqky+'
            'BeAZs0hHuP0CgAv51M1oaWlRB0fGTiMTYaTCbO9RbaEQRvKXYKQLRER42tXge30xtgZHx98E0S7T'
            '0LlIJBjLlVtWgtFodJaB77ApbyTCGy6v/0dFGzl+XKnz+n4O4BXT6Bh0fjWf+LJ/m+iMBM8z8KtU'
            'nwAhwG/UNTR/5NJ2uArpur3Ne+o6b34E4LumYUmgl2Oxtlv5dJb3GbyLrnDwVJ232QVQ5pRC9BXB'
            'Mlav+VqlpMsE7gTxBDFVMnEDQEcA+HJMMTG/0hEJnrVa64EQBMCxcNuROs33W5b8EhGldhIxYz8R'
            '3/01hDB3+Mmbl48T6FuFyAEP9vMZS0OcIRI/AbgbKLq8wCCch85aRzhQkBxg4x0sKyvjydHMKYmZ'
            'C/rr8XgqdTJcDOoH6LQEVyokasF8ELjnaxYD9AkTv0sQZ2Kh65Fi/bKNYGtrq+7W/IlUtU0IWH2o'
            'ofrGxnpdKrvItL5D0rloNNADAJqmVSWk6gSLMqFgLOHg/t5AYMzCXkEsuuiUD+4G33MgbATm/oxa'
            'IYyLoVAonTU0NTWVT0v6KjE5zXoEcTsWvv5nO31Jwd4go8oIDLERAIhISUI56vY29zDTHYKsTEja'
            'RkxZhS6CuC3k9Ae2+pFl32Z7dQ07DjDJJ+cTZGadGYHuaFsYRRaMFwO7oyhXr1v9N2L5n8JS+MxY'
            'VXKuey5LuK8/9tl9B9NwNzXVSIPqCOQkwMFAUjANwSEjsbb8p46HFn6/3zG/1CM8Qj78H4gKaKRh'
            'cRkPAAAAAElFTkSuQmCC'
        ),
        "filter_clear": (
            'iVBORw0KGgoAAAANSUhEUgAAADgAAAA4CAYAAACohjseAAAABmJLR0QA/wD/AP+gvaeTAAAJI0lE'
            'QVRoge1ZWWxU1xn+/nNnbIMxZvMKBce2PDOemWt7LuASV41JKUrZpD4gVWqVSs1DpaKq7UMV1Eh9'
            'itRURWqUh6qqhNRKbSMUmqpyNkEIblVSgRkvs3irMaYQbIwdYiMv47n3/H2wZ+bOeO4wtgcTJL6H'
            '0fzn/Nt37tkP8AxPN2ilBrW1tfmPI5FsMTQ0FFmJflYEaz1ajU1wPYHKmFmsLrXcgIgkg+/ZJPWG'
            'Qv4bj9TPVNna2mobm3j4IoircpZhDsGE/22y0yW/3x+10sn4Ne5NTrV+WckBADF2z0RwMKOOVUWt'
            'qu6yse1ITGZmgxUxYIP+IGooMpeJZgu7Yggdtq1kyDoissUrFHmhv7t7JJ2NLV0hANhlnotpkQcR'
            'SUUq74d7OsZynPOqoKrqYBT2E7H5QBrkAjCSTte6iwqjIv6f5Ug4/OUgBwCBQGCcJQ3FZAEqs9K1'
            'IkjMVJCQxOe5Sy83EAqmTGIeLLhYEkwSiDhHeeUMRHpKTifTzidPdE1bDzwj+LTjqSUopZKS+ztp'
            '5wkrgpKZ9ZjALJ/oBjsdWNLm+H/GLIC0mw/LL0gKfRH/L7E7p9mtGScVEomcRIZlzLqLStyK/yVs'
            'cbt9tTnLb41weofrmWV8nTbAw1a6lgQVGRlgZiPuRKGWqsbGLblLc3Vwuw9sY/DeeAFRxC7nLQkq'
            'VhX3799f2F6yy07E5UtFNoWpasfW6pHJydsLuUs5e7jd+8oNRT9CizuXJVBHX6hn1MrGkiAATN6/'
            'O7q9vLySQJsAgIA8YYvu2bNr5/Do6KjlGexxoM67r5qhHybAHisjiDv9Qf+nmeweeaKvqmotyC96'
            'eJzAW2NlDHoQeVjUNjLSPr+2tJejruHATqHrPhLGbgnaJljelaCIIBQzEG9UCRqXc1MfPuoKI6sr'
            'C03TNs5G5QnmxNQMxoTCkffC4fCau6ujpaVImZ7/BZM8DiYX0swNDCwQcS8zXYPEu+Ulmy+1t7fr'
            'adwlIWMXjWF0dDS6fUvNLSh6dbz/EzZKEhXeeueNkZGRVR+AnV7tNEX0dwD+JkClsGh0AhSAygnQ'
            'iOCamZvvnRgfu5VO14ysCALA5OTthaLKstt2iWoQ2ReD0qaZ2YXSgy98bbi3t3dFJw5N0zYWl1S0'
            'EfBDAjZkY8OIs68E6OWSsvLIxPjYlUw2K742dDr3b0eecQzMid2NwK3+ns6LsNhNpEJVDxdG+f41'
            'gOqTKhjTDHysMNqEiA5EhZhknXdBUTxCKi+A5LeQ0hhM/FZ/oOsnVrFWTBAAalS11Ma2o+YZTRDf'
            '6A10fYLFhs4Ecnh9FwXwjUSSZID5bIEiX+3u7v7CynDpnugNAr6b7JFO9QX8v0sbLCtGaeBoaqpE'
            'FC8lXf6AB/qDXf/MaOfxvSYIr5uKZpjxcn+o891sY7tU7UdgfguJIRZlkNYf9AdTdbMeg6mYHBt7'
            'WFH6lQkWqEG8oWjHjrLKhYnx0fF0No6WliJaMM7FxhwTGSzF9wbC/r+tJPbEvdGO0tLKWRAOx3gQ'
            'eM/E+NhfU3XXdFwKhTpuGyySuiWz3KeqamE6fZqa+yWBt8VlyD8MhK+fj8kOR0uRw60ddDhaisx2'
            'tbXNm13qXg9MPa435D/DwEcm70fqVa05Neaaz4ODwY5hIvGfeBgi24IUDWmViY7H/jIwtXlD3umY'
            'rKpqocib7xGCPxH5c8E6775qAHA37N1vL4jeAMugy6v9xeyOGa8iaczLk6khc3Lg7QtcDzFx/MhC'
            'wlab6tvZ+NUqAtfFdRgfXb16dTom67B7AH5uMXPsUWBcdjXs/7aU8gIIO5Yofae1tTU+5gdCnQEG'
            'rsdklnTisRAEACkpHA/EssDjaS5JDhTdB1MXY8H/MNcvzE51A+g1Fe2GoZ8HUBwrIMZ7qbsXQfgg'
            'LhBqq6paC5LqV8UmDbjQ/plZ1pX54iQFXSYdmhVh6zPLQ0NDETvpB4FEQ4FM+TH+bUQ3JC8PACTo'
            'pkmk/M2fV5jrc0awWNfnzDIbSlJLSpGYXABAn9OXzbSBQGAckD9lgmEuZ+aIAvupgYErD5cFljxp'
            'FoltSXHW7dKJmKbNss1mL0nVcamaD8A54uTli4jyDYq2OVT1uVQbASQdwkmR0yn16wNJStJjpSH0'
            'pCm9tqmpBMyXADItI5g1qewWbHsfKTkzoJrd2qW8a65fN4I8z+0wTenEOG6uzzOgIvlr/EuB4iWg'
            '31TmdDhaktdYwlGTFA4EAjPm6nUjODjonwAQislMOFTXcGBnTJ6dLr4C4OqSeMFO+pFgsGOYpHIQ'
            'zNcASDDOmMehW/W9CCCxYWe0pca1fB98LFDwZxj4NQAQUKAYkd8Di19y6XbgeY+nuSQUunovZrL0'
            'bNesaZrd/FStaZp9doHPmLwbsMk/pYZc15ttEY28CUbigohw1OXx/dykIs3kzEh9h59d4N8CaDIV'
            'vd3X3f3fZTHXlvLKsHi9ofwMibFILOhXDo/vtaydnDypuDy+NwGcMpU+MIRxOp36ur9N9IU6zjEQ'
            '70rErAjC605v02WPR6vJZOv0ND7v6hv6FATzAVeC8cpgT89n6WzWdwwuoT/Y+YN6b1M5g16KlRGo'
            '1SAecHl9lwFcJMgBBs2AaTuI3QAdQ3KXBAAJoh/3Bf1/t4r1RAgC4N5g1xGn13eWmL8PolhPUgAc'
            'AnCIY52L4j+pmBbEr4QDnefTVcbwJJ/PmKU4K0n8hsE3gayvFxiEd4UkbzjQlZEckMMvWFRUxDOT'
            'iV0SM2fM1+12b9PJcBBoGKA3AC4DqBrAYQCVKeoMYJAJbYKMP/b29ISXe0yPnBFsb2/XnaoWid22'
            'CQGrhxqqb2io16Wyn0zxhaS3w+HOIQDweJrLmCMVOmyFQsFUxM63h/3+KQt/GbHqS6d0cHp8x0CL'
            'rc/MRr4w2hZPCItobGzcMifp68RUbrYjiDt9wesfpPrLBXI7ydhkCIaoBAAiUqJQjju9TUPM9IAg'
            't0Uk1RBT8kkB4o6Qcx/nNI8k/zn25/LsPcQklx1rUsHMOjP8g+GuILK8MF4Ncj2LctmOTZeJ5c3M'
            'WrhrFOadHwx39eAxkgNy/wXjcDY2VkmDXLT4YGJnICqYxmGXob6urkc+mjxV0DTN/mitZ3iGdPg/'
            'ull2qbmKz2YAAAAASUVORK5CYII='
        ),
        "parcourir": (
            'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAABmJLR0QA/wD/AP+gvaeTAAAB/klE'
            'QVRoge3ZP2sUQRjH8c8l0WjegYhpxM5KCQjRTrGxMdFCJYW9ve2+B8E3oHYaEGyCghYqKmn804ha'
            'ib2VIKixmN3c3OX27nbvz15gvjDw7Ozss/ObeZ7bmTkSiUSiSVpd14u4iqMV/ezgPbbG0amcFm7k'
            '9oP8HX05hO28Yd3yEEtjErAR+d0oazQX2es4PeJL1/ECR0b0A8dL7A4WShq9wssKLzuG67m9gje4'
            'hI8VfNQiFhDPxjNkFX09x10cwDJe4xqeDPl8EfNF/q1G91ZxO7d/KMmJTDvmsio9j7iAn5GfP7g1'
            '5LNxzA8quzmxsMfNaDzFOWHUlzGPOziFz3mb0hGsw7gFEOL+DB4L+QA3u9q0cK+r7r4g6mR+fVY7'
            'jOKc/CQMwB4yo4dQzJLws9o3BPowVH8mMQMFv3AFF4UZOZzXl45gHSYpoGBLvS/0txK7g2kIqEuR'
            'E/SZsVkWsCOI6MvcoAazTtkMxF++WeI7HuF3r5ubRluJTqu8E5b92J8htIK14iIOoQ+4nNtVV6PT'
            'IP4ynygqy3Kgzmp00mTaAnYjZz+GUAdJQNMkAU2TBDRNEtA0SUDTJAFNE69G45OyWdyRxWel/woj'
            'FvA1ss/nZVb50qtyUdiuNb1lHFTe4mDR6V5/Ma0J55PzFUdl0vwVTvU2lWzqE4lEYvr8B/UkxBi0'
            'wdHsAAAAAElFTkSuQmCC'
        ),
        "effacer": (
            'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAABmJLR0QA/wD/AP+gvaeTAAAEEElE'
            'QVRoge3Zy6tXVRTA8Y/XHmbX1ErD7JaPiNLQrKBBbxo2yAYFDQoUekIQBFGDyGGDoP4Bo0FEk2oU'
            'FVGBFTWppFB7YNrDyJ/BtTSv1r3aYJ3T3ff3O4/f49z7m/iFA/v8fuustfbZa6+9zt6cZrjMa0DH'
            'eViJ5ViR3Z+J0Ta5o/gXf+E3HMKB7L5veu3AxbgFN2I91uGiQRzA79iNXfgUH4sONsYqPIedODVH'
            '1048i8vqnKsagcvxPO7GSIXccfyElnib4/gHf7fJnYuzcL4YteWZgwsqdE/hTTyDvRVyHTyOEzrf'
            'zDF8gG24E6tVd66OEazJdG3Dh5gosHs886krrhE9zx+ewju4R+fEnA1GcW9mM/VjEhu7UfBA8tBu'
            'bJoVN7vjWuxJ/Lm/XaBo+I8k7QtFuhsWf+CC5P5ImWDKRp3xtx23Y37DDhYxH3fgZZ3zcEO7cFEW'
            'WqR8cRkXefoTfC1C7JcBnJ2HMbGebMBNuBlLSuQXt/tWlkZbWNalEydEJw6IIZ7AYTFyxzKZhSJd'
            'Lsnao2L1HsPZXdpp6WHR/Nz0sD2ClzIn52oh+xkvZrbz3z4rcvSMkg7sxQ1Z+wSeyK4rxBBfL0qJ'
            'q8REH4RDItPswhfYgR+y/7Ymcj8WPVzWgVR4ddL+Pru2J78tFCvqCpyT3S9O2kQoTeBPsUJPiFV7'
            'f9YuI7VduBKXdWBf0l5bYSB3bk92Nc2apL2vSKCsDEhHYE2JzFyQvrzCECrjUtOT52CTHvVIK/Fj'
            'rJcHR0QazB9e1Lhr9Ywm9o8riZayEDopSuSc1SVys0kaPvuFTx1UlcLDngepzdL4r+pAmraG3YHS'
            'j5mqDqRpaxghlNosTKGUrwPMHLaqtWCeqNNXdOfX//yK18QkLaLvFJqTltXfVsht0X/Nc1+F3u8S'
            'uY4yOqfbObCqRrZpRszckegrhI6KQmuZKHlXKq79XxHfrut6dPIbvF7y3yWmy+yWLr/EikjL6lv7'
            'VdIHt6kpo3PqwmJYqbSrNYD6DpSV1bNNbRmdU9eBXsrqJqkto3N6GYG5DKGB14CcMdOTqTWIoh7p'
            'u4xuZ0TsMOTKaneLG2BVYu+wmiipC6GTYh8o565BPOuSzUl7h5IyuhceMv1GDogTmNlisTjcyO09'
            '2ITSs8QHRa70XdV7+v2yAO8ndvZlthths5lb3V/i6qaUZ7q+SvRPmYVwfdrMSnISr+q9BkpZn+mY'
            'bNP91ECeVrBVbEylxqbwER4VRVgdY3gseyYd1VOigNzSi0P9HLNeiRfEsVARLXFId1DsZsNSsTG7'
            'Sfmm8dt4UnwHzAnX4S2dw9/LNYk3xEnM0FgudpHfE2+8zulxkcke1v0WfilNnNS3s1bsWi/NLsLp'
            'cXEgMlBtc5rTNMx/Bndl+IuhIgsAAAAASUVORK5CYII='
        ),
    }

    # Donnees SVG vectorielles (base64 du fichier SVG) pour les icones de l'onglet Resultats.
    # Le rendu est effectue a la volee par QPixmap.loadFromData() avec adaptation de couleur
    # selon le theme actif (noir en theme clair, blanc en theme sombre).
    _SVG_VECTOR_DATA = {
        "inverse": (
            'PHN2ZyB3aWR0aD0iODAwIiBoZWlnaHQ9IjgwMCIgdmlld0JveD0iMCAwIDI0IDI0'
            'IiBmaWxsPSJub25lIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmci'
            'PgogIDxwYXRoIGQ9Ik03IDEwLjYyNWg3LjJxMCAwIDAgMHMyLjggMCAyLjggM0Mx'
            'NyAxNyAxNC4yIDE3IDE0LjIgMTdoLS44IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9r'
            'ZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5l'
            'am9pbj0icm91bmQiLz4KICA8cGF0aCBkPSJNMTAuNSAxNCA3IDEwLjYyNSAxMC41'
            'IDciIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1s'
            'aW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgogIDxwYXRo'
            'IGQ9Ik0xMiAyMmM1LjUyMyAwIDEwLTQuNDc3IDEwLTEwUzE3LjUyMyAyIDEyIDIg'
            'MiA2LjQ3NyAyIDEyczQuNDc3IDEwIDEwIDEwIiBzdHJva2U9IiMwMDAwMDAiIHN0'
            'cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1s'
            'aW5lam9pbj0icm91bmQiLz4KPC9zdmc+'
        ),
        "frame_tool": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMiA3SDNNMiAx'
            'N0gzTTIxIDdIMjJNMjEgMTdIMjJNMTcgM1YyTTcgM1YyTTE3IDIyVjIxTTcgMjJW'
            'MjFNMTggNi42VjE3LjRDMTggMTcuNzMxNCAxNy43MzE0IDE4IDE3LjQgMThINi42'
            'QzYuMjY4NjMgMTggNiAxNy43MzE0IDYgMTcuNFY2LjZDNiA2LjI2ODYzIDYuMjY4'
            'NjMgNiA2LjYgNkgxNy40QzE3LjczMTQgNiAxOCA2LjI2ODYzIDE4IDYuNloiIHN0'
            'cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2Fw'
            'PSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8L3N2Zz4='
        ),
        "coupe": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMjAgMjBINFYx'
            'NkgyMFYyMFoiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0'
            'cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8'
            'cGF0aCBkPSJNMiAxMkgyMiIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9'
            'IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJv'
            'dW5kIi8+CjxwYXRoIGQ9Ik03IDRINFY3IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9r'
            'ZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5l'
            'am9pbj0icm91bmQiLz4KPHBhdGggZD0iTTExIDRIMTMiIHN0cm9rZT0iIzAwMDAw'
            'MCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ry'
            'b2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8cGF0aCBkPSJNMTcgNEgyMFY3IiBzdHJv'
            'a2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0i'
            'cm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPC9zdmc+'
        ),
        "api_on": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMSAxNVY5QzEg'
            'NS42ODYyOSAzLjY4NjI5IDMgNyAzSDE3QzIwLjMxMzcgMyAyMyA1LjY4NjI5IDIz'
            'IDlWMTVDMjMgMTguMzEzNyAyMC4zMTM3IDIxIDE3IDIxSDdDMy42ODYyOSAyMSAx'
            'IDE4LjMxMzcgMSAxNVoiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIx'
            'LjUiLz4KPHBhdGggZD0iTTkgOUMxMC42NTY5IDkgMTIgMTAuMzQzMSAxMiAxMkMx'
            'MiAxMy42NTY5IDEwLjY1NjkgMTUgOSAxNUM3LjM0MzE1IDE1IDYgMTMuNjU2OSA2'
            'IDEyQzYgMTAuMzQzMSA3LjM0MzE1IDkgOSA5WiIgc3Ryb2tlPSIjMDAwMDAwIiBz'
            'dHJva2Utd2lkdGg9IjEuNSIvPgo8cGF0aCBkPSJNMTQgMTVWOUwxOCAxNVY5IiBz'
            'dHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNh'
            'cD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPC9zdmc+'
        ),
        "api_off": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMSAxNVY5QzEg'
            'NS42ODYyOSAzLjY4NjI5IDMgNyAzSDE3QzIwLjMxMzcgMyAyMyA1LjY4NjI5IDIz'
            'IDlWMTVDMjMgMTguMzEzNyAyMC4zMTM3IDIxIDE3IDIxSDdDMy42ODYyOSAyMSAx'
            'IDE4LjMxMzcgMSAxNVoiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIx'
            'LjUiLz4KPHBhdGggZD0iTTcgOUM4LjY1Njg1IDkgMTAgMTAuMzQzMSAxMCAxMkMx'
            'MCAxMy42NTY5IDguNjU2ODUgMTUgNyAxNUM1LjM0MzE1IDE1IDQgMTMuNjU2OSA0'
            'IDEyQzQgMTAuMzQzMSA1LjM0MzE1IDkgNyA5WiIgc3Ryb2tlPSIjMDAwMDAwIiBz'
            'dHJva2Utd2lkdGg9IjEuNSIvPgo8cGF0aCBkPSJNMTIgMTVWOUwxNSA5IiBzdHJv'
            'a2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0i'
            'cm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPHBhdGggZD0iTTE3IDE1'
            'VjlMMjAgOSIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ry'
            'b2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+Cjxw'
            'YXRoIGQ9Ik0xMi4wMDAxIDEySDE0LjU3MTUiIHN0cm9rZT0iIzAwMDAwMCIgc3Ry'
            'b2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxp'
            'bmVqb2luPSJyb3VuZCIvPgo8cGF0aCBkPSJNMTcuMDAwMSAxMkgxOS41NzE1IiBz'
            'dHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNh'
            'cD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPC9zdmc+'
        ),
        "api_restart": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMjEuMTY3OSA4'
            'QzE5LjYyNDcgNC40NjgxOSAxNi4xMDA2IDIgMTEuOTk5OSAyQzYuODE0NTkgMiAy'
            'LjU1MTA0IDUuOTQ2NjggMi4wNDkzMiAxMSIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJv'
            'a2Utd2lkdGg9IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGlu'
            'ZWpvaW49InJvdW5kIi8+CjxwYXRoIGQ9Ik0xNyA4SDIxLjRDMjEuNzMxNCA4IDIy'
            'IDcuNzMxMzcgMjIgNy40VjMiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRo'
            'PSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJy'
            'b3VuZCIvPgo8cGF0aCBkPSJNMi44ODE0NiAxNkM0LjQyNDU4IDE5LjUzMTggNy45'
            'NDg3NCAyMiAxMi4wNDk0IDIyQzE3LjIzNDcgMjIgMjEuNDk4MyAxOC4wNTMzIDIy'
            'IDEzIiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2Ut'
            'bGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPHBhdGgg'
            'ZD0iTTcuMDQ5MzIgMTZIMi42NDkzMkMyLjMxNzk1IDE2IDIuMDQ5MzIgMTYuMjY4'
            'NiAyLjA0OTMyIDE2LjZWMjEiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRo'
            'PSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJy'
            'b3VuZCIvPgo8L3N2Zz4='
        ),
        "charger_modele": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNOCAyMUgyMC40'
            'QzIwLjczMTQgMjEgMjEgMjAuNzMxNCAyMSAyMC40VjMuNkMyMSAzLjI2ODYzIDIw'
            'LjczMTQgMyAyMC40IDNIMy42QzMuMjY4NjMgMyAzIDMuMjY4NjMgMyAzLjZWMTYi'
            'IHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5l'
            'Y2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8cGF0aCBkPSJN'
            'MTAgNkwxOCA2IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBz'
            'dHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4K'
            'PHBhdGggZD0iTTYgNkg3IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0i'
            'MS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91'
            'bmQiLz4KPHBhdGggZD0iTTMuNSAyMC41TDEyIDEyTTEyIDEyVjE2TTEyIDEySDgi'
            'IHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5l'
            'Y2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8L3N2Zz4='
        ),
        "window_select": (
            'PHN2ZyB3aWR0aD0iODAwIiBoZWlnaHQ9IjgwMCIgdmlld0JveD0iMCAwIDI0IDI0IiBm'
            'aWxsPSJub25lIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgogIDxw'
            'YXRoIGQ9Ik00Ljk5OCAySDJ2Mi45OThoMi45OTh6IiBzdHJva2U9IiMwMDAwMDAiIHN0'
            'cm9rZS13aWR0aD0iMS40OTkiIHN0cm9rZS1taXRlcmxpbWl0PSIxLjUiIHN0cm9rZS1s'
            'aW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgogIDxwYXRoIGQ9'
            'Ik00Ljk5OSAzLjUwMWgxNCIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEu'
            'NTAzIiBzdHJva2UtbWl0ZXJsaW1pdD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQi'
            'IHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KICA8cGF0aCBkPSJNMy41IDQuOTk5VjE5'
            'TTIwLjQ5OCA1djE0LjAwMiIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEu'
            'MzU2IiBzdHJva2UtbWl0ZXJsaW1pdD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQi'
            'IHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KICA8cGF0aCBkPSJNNC45OTkgMjAuNTAx'
            'aDE0IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41MDMiIHN0cm9rZS1t'
            'aXRlcmxpbWl0PSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVq'
            'b2luPSJyb3VuZCIvPgogIDxwYXRoIGQ9Ik00Ljk5OCAxOUgydjIuOTk4aDIuOTk4ek0y'
            'MS45OTcgMi4wMDJIMTlWNWgyLjk5OHptMCAxN0gxOVYyMmgyLjk5OHoiIHN0cm9rZT0i'
            'IzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjQ5OSIgc3Ryb2tlLW1pdGVybGltaXQ9IjEu'
            'NSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+'
            'CiAgPHBhdGggY2xpcC1ydWxlPSJldmVub2RkIiBkPSJtMTAuOTk3IDE1LjAwMi0zLTcg'
            'NyAzLTIuOTk4Ljk5OXptMS4wMDItMyAyLjk5OCAzeiIgc3Ryb2tlPSIjMDAwMDAwIiBz'
            'dHJva2Utd2lkdGg9IjEuNSIgc3Ryb2tlLW1pdGVybGltaXQ9IjEuNSIgc3Ryb2tlLWxp'
            'bmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+Cjwvc3ZnPgo='
        ),
        "appliquer": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNNyAxMi41TDEw'
            'IDE1LjVMMTcgOC41IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41'
            'IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQi'
            'Lz4KPHBhdGggZD0iTTEyIDIyQzE3LjUyMjggMjIgMjIgMTcuNTIyOCAyMiAxMkMy'
            'MiA2LjQ3NzE1IDE3LjUyMjggMiAxMiAyQzYuNDc3MTUgMiAyIDYuNDc3MTUgMiAx'
            'MkMyIDE3LjUyMjggNi40NzcxNSAyMiAxMiAyMloiIHN0cm9rZT0iIzAwMDAwMCIg'
            'c3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tl'
            'LWxpbmVqb2luPSJyb3VuZCIvPgo8L3N2Zz4='
        ),
        "exporter": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNOSAxN0wxNSAx'
            'NyIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ryb2tlLWxp'
            'bmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+CjxwYXRoIGQ9'
            'Ik0xMiA2VjEzTTEyIDEzTDE1LjUgOS41TTEyIDEzTDguNSA5LjUiIHN0cm9rZT0i'
            'IzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3Vu'
            'ZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8cGF0aCBkPSJNMTIgMjJDMTcu'
            'NTIyOCAyMiAyMiAxNy41MjI4IDIyIDEyQzIyIDYuNDc3MTUgMTcuNTIyOCAyIDEy'
            'IDJDNi40NzcxNSAyIDIgNi40NzcxNSAyIDEyQzIgMTcuNTIyOCA2LjQ3NzE1IDIy'
            'IDEyIDIyWiIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ry'
            'b2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+Cjwv'
            'c3ZnPg=='
        ),
        "calculer": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMSAyMVYzQzEg'
            'MS44OTU0MyAxLjg5NTQzIDEgMyAxSDIxQzIyLjEwNDYgMSAyMyAxLjg5NTQzIDIz'
            'IDNWMjFDMjMgMjIuMTA0NiAyMi4xMDQ2IDIzIDIxIDIzSDNDMS44OTU0MyAyMyAx'
            'IDIyLjEwNDYgMSAyMVoiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIx'
            'LjUiLz4KPHBhdGggZD0iTTE1IDdMMTcgN0gxOSIgc3Ryb2tlPSIjMDAwMDAwIiBz'
            'dHJva2Utd2lkdGg9IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2Ut'
            'bGluZWpvaW49InJvdW5kIi8+CjxwYXRoIGQ9Ik0xNSAxNS41SDE3TDE5IDE1LjUi'
            'IHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5l'
            'Y2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8cGF0aCBkPSJN'
            'MTUgMTguNUgxN0gxOSIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEu'
            'NSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5k'
            'Ii8+CjxwYXRoIGQ9Ik01IDdIN005IDdIN003IDdWNU03IDdWOSIgc3Ryb2tlPSIj'
            'MDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5k'
            'IiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+CjxwYXRoIGQ9Ik01LjU4NjA5IDE4'
            'LjQxNDJMNy4wMDAzIDE3TTguNDE0NTIgMTUuNTg1OEw3LjAwMDMgMTdNNy4wMDAz'
            'IDE3TDUuNTg2MDkgMTUuNTg1OE03LjAwMDMgMTdMOC40MTQ1MiAxOC40MTQyIiBz'
            'dHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNh'
            'cD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPC9zdmc+'
        ),
        "camera": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48c3ZnIHdpZHRo'
            'PSI4MDBweCIgaGVpZ2h0PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxs'
            'PSJub25lIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPjxwYXRo'
            'IGQ9Ik0yIDE5VjlDMiA3Ljg5NTQzIDIuODk1NDMgNyA0IDdINC41QzUuMTI5NTEg'
            'NyA1LjcyMjI5IDYuNzAzNjEgNi4xIDYuMkw4LjMyIDMuMjRDOC40MzMzMSAzLjA4'
            'ODkyIDguNjExMTUgMyA4LjggM0gxNS4yQzE1LjM4ODkgMyAxNS41NjY3IDMuMDg4'
            'OTIgMTUuNjggMy4yNEwxNy45IDYuMkMxOC4yNzc3IDYuNzAzNjEgMTguODcwNSA3'
            'IDE5LjUgN0gyMEMyMS4xMDQ2IDcgMjIgNy44OTU0MyAyMiA5VjE5QzIyIDIwLjEw'
            'NDYgMjEuMTA0NiAyMSAyMCAyMUg0QzIuODk1NDMgMjEgMiAyMC4xMDQ2IDIgMTla'
            'IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGlu'
            'ZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz48cGF0aCBkPSJN'
            'MTIgMTdDMTQuMjA5MSAxNyAxNiAxNS4yMDkxIDE2IDEzQzE2IDEwLjc5MDkgMTQu'
            'MjA5MSA5IDEyIDlDOS43OTA4NiA5IDggMTAuNzkwOSA4IDEzQzggMTUuMjA5MSA5'
            'Ljc5MDg2IDE3IDEyIDE3WiIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9'
            'IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJv'
            'dW5kIi8+PC9zdmc+'
        ),
        "light_bulb": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRm',
            'LTgiPz48IS0tIFVwbG9hZGVkIHRvOiBTVkcgUmVwbywg',
            'd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNWRyBS',
            'ZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4',
            'MDBweCIgaGVpZ2h0PSI4MDBweCIgdmlld0JveD0iMCAw',
            'IDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0iaHR0cDov',
            'L3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJN',
            'OSAxOEgxNSIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Ut',
            'd2lkdGg9IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5k',
            'IiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+CjxwYXRo',
            'IGQ9Ik0xMCAyMUgxNCIgc3Ryb2tlPSIjMDAwMDAwIiBz',
            'dHJva2Utd2lkdGg9IjEuNSIgc3Ryb2tlLWxpbmVjYXA9',
            'InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+',
            'CjxwYXRoIGQ9Ik05LjAwMDgyIDE1QzkuMDAwOTggMTMg',
            'OC41MDA5OCAxMi41IDcuNTAwODIgMTEuNUM2LjUwMDY3',
            'IDEwLjUgNi4wMjQyMiA5LjQ4Njg5IDYuMDAwODIgOEM1',
            'Ljk1Mjg0IDQuOTUwMjkgOC4wMDA2NyAzIDEyLjAwMDgg',
            'M0MxNi4wMDEgMyAxOC4wNDg4IDQuOTUwMjkgMTguMDAw',
            'OCA4QzE3Ljk3NzQgOS40ODY4OSAxNy41MDA3IDEwLjUg',
            'MTYuNTAwOCAxMS41QzE1LjUwMSAxMi41IDE1LjAwMSAx',
            'MyAxNS4wMDA4IDE1IiBzdHJva2U9IiMwMDAwMDAiIHN0',
            'cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0i',
            'cm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4K',
            'PC9zdmc+'
        ),
        "flight_mode": (
            'PHN2ZyB3aWR0aD0iODAwIiBoZWlnaHQ9IjgwMCIgdmll',
            'd0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxu',
            'cz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPg0K',
            'ICA8cGF0aCBkPSJtMTIuNDQgOS4xMjctMS40MDggNS42',
            'MzUgNC45MyA2LjMzOW0tNS42MzQtMi44MTdMOC4yMTUg',
            'MjEuMSIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lk',
            'dGg9IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBz',
            'dHJva2UtbGluZWpvaW49InJvdW5kIi8+DQogIDxwYXRo',
            'IGQ9Ik04LjIxNSAxMy4zNTNjMC0zLjk0NCAyLjgxNy00',
            'LjIyNiA0LjIyNi00LjIyNmgxLjQwOGMuMjM1IDEuMTc0',
            'IDEuMjY4IDMuNjYzIDMuNTIyIDQuMjI2TTEzIDdhMiAy',
            'IDAgMSAwIDAtNCAyIDIgMCAwIDAgMCA0IiBzdHJva2U9',
            'IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJv',
            'a2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9p',
            'bj0icm91bmQiLz4NCjwvc3ZnPg=='
        ),
        "map": (
            'PHN2ZyB3aWR0aD0iODAwIiBoZWln',
            'aHQ9IjgwMCIgdmlld0JveD0iMCAw',
            'IDI0IDI0IiBmaWxsPSJub25lIiB4',
            'bWxucz0iaHR0cDovL3d3dy53My5v',
            'cmcvMjAwMC9zdmciPg0KICA8cGF0',
            'aCBkPSJtOSAxOS01LjIxIDEuNzM3',
            'YS42LjYgMCAwIDEtLjc5LS41N1Y1',
            'LjQzM2EuNi42IDAgMCAxIC40MS0u',
            'NTY5TDkgM20wIDE2IDYgMm0tNi0y',
            'VjNtNiAxOCA1LjU5LTEuODYzYS42',
            'LjYgMCAwIDAgLjQxLS41N1YzLjgz',
            'MmEuNi42IDAgMCAwLS43OS0uNTY5',
            'TDE1IDVtMCAxNlY1bTAgMEw5IDMi',
            'IHN0cm9rZT0iIzAwMDAwMCIgc3Ry',
            'b2tlLXdpZHRoPSIxLjUiIHN0cm9r',
            'ZS1saW5lY2FwPSJyb3VuZCIgc3Ry',
            'b2tlLWxpbmVqb2luPSJyb3VuZCIv',
            'Pg0KPC9zdmc+',
        ),
        "isoler": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48c3ZnIHdpZHRo'
            'PSI4MDBweCIgaGVpZ2h0PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxs'
            'PSJub25lIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPjxwYXRo'
            'IGQ9Ik02IDNIM1Y2IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41'
            'IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQi'
            'Lz48cGF0aCBkPSJNMTIgMTRDMTMuMTA0NiAxNCAxNCAxMy4xMDQ2IDE0IDEyQzE0'
            'IDEwLjg5NTQgMTMuMTA0NiAxMCAxMiAxMEMxMC44OTU0IDEwIDEwIDEwLjg5NTQg'
            'MTAgMTJDMTAgMTMuMTA0NiAxMC44OTU0IDE0IDEyIDE0WiIgc3Ryb2tlPSIjMDAw'
            'MDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBz'
            'dHJva2UtbGluZWpvaW49InJvdW5kIi8+PHBhdGggZD0iTTIxIDEyQzE5LjExMTQg'
            'MTQuOTkxIDE1LjcxODMgMTggMTIgMThDOC4yODE3IDE4IDQuODg4NTYgMTQuOTkx'
            'IDMgMTJDNS4yOTg1NSA5LjE1ODI1IDcuOTkxNjMgNiAxMiA2QzE2LjAwODQgNiAx'
            'OC43MDE1IDkuMTU4MiAyMSAxMloiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdp'
            'ZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2lu'
            'PSJyb3VuZCIvPjxwYXRoIGQ9Ik0xOCAzSDIxVjYiIHN0cm9rZT0iIzAwMDAwMCIg'
            'c3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tl'
            'LWxpbmVqb2luPSJyb3VuZCIvPjxwYXRoIGQ9Ik02IDIxSDNWMTgiIHN0cm9rZT0i'
            'IzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3Vu'
            'ZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPjxwYXRoIGQ9Ik0xOCAyMUgyMVYx'
            'OCIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ryb2tlLWxp'
            'bmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+PC9zdmc+'
        ),
        "zoom_etendu": (
            'PHN2ZyB3aWR0aD0iODAwIiBoZWlnaHQ9IjgwMCIgdmlld0JveD0iMCAwIDI0IDI0IiBm'
            'aWxsPSJub25lIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgogIDxw'
            'YXRoIGQ9Ik05IDkgNCA0bTAgMHY0bTAtNGg0bTcgNSA1LTVtMCAwdjRtMC00aC00TTkg'
            'MTVsLTUgNW0wIDB2LTRtMCA0aDRtNy01IDUgNW0wIDB2LTRtMCA0aC00IiBzdHJva2U9'
            'IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQi'
            'IHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPC9zdmc+'
        ),
        "zoom_fenetre": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9hZGVkIHRvOiBT'
            'VkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNWRyBSZXBvIE1peGVyIFRvb2xz'
            'IC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0'
            'IiBmaWxsPSJub25lIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBk'
            'PSJNMjAuMTI0MSAyMC4xMTg1QzIwLjY2NTQgMTkuNTc1OCAyMSAxOC44MjcgMjEgMThDMjEgMTYu'
            'MzQzMSAxOS42NTY5IDE1IDE4IDE1QzE2LjM0MzEgMTUgMTUgMTYuMzQzMSAxNSAxOEMxNSAxOS42'
            'NTY5IDE2LjM0MzEgMjEgMTggMjFDMTguODI5OSAyMSAxOS41ODEgMjAuNjYzIDIwLjEyNDEgMjAu'
            'MTE4NVpNMjAuMTI0MSAyMC4xMTg1TDIyIDIyIiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0'
            'aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4K'
            'PHBhdGggZD0iTTcgMkg0VjUiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0'
            'cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8cGF0aCBkPSJN'
            'NCAxMVYxMyIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ryb2tlLWxpbmVj'
            'YXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+CjxwYXRoIGQ9Ik0xMSAySDEzIiBz'
            'dHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQi'
            'IHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPHBhdGggZD0iTTExIDIySDEzIiBzdHJva2U9IiMw'
            'MDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1s'
            'aW5lam9pbj0icm91bmQiLz4KPHBhdGggZD0iTTIwIDExVjEzIiBzdHJva2U9IiMwMDAwMDAiIHN0'
            'cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0i'
            'cm91bmQiLz4KPHBhdGggZD0iTTE3IDJIMjBWNSIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lk'
            'dGg9IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+'
            'CjxwYXRoIGQ9Ik03IDIySDRWMTkiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUi'
            'IHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8L3N2Zz4='
        ),
        "model_check_run": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMS41IDEyLjVM'
            'NS41NzU3NCAxNi41NzU3QzUuODEwMDUgMTYuODEwMSA2LjE4OTk1IDE2LjgxMDEg'
            'Ni40MjQyNiAxNi41NzU3TDkgMTQiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdp'
            'ZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIvPgo8cGF0aCBkPSJNMTYg'
            'N0wxMiAxMSIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ry'
            'b2tlLWxpbmVjYXA9InJvdW5kIi8+CjxwYXRoIGQ9Ik03IDEyTDExLjU3NTcgMTYu'
            'NTc1N0MxMS44MTAxIDE2LjgxMDEgMTIuMTg5OSAxNi44MTAxIDEyLjQyNDMgMTYu'
            'NTc1N0wyMiA3IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBz'
            'dHJva2UtbGluZWNhcD0icm91bmQiLz4KPC9zdmc+'
        ),
        "model_check_report": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNNyAxOEgxMC41'
            'SDE0IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2Ut'
            'bGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPHBhdGgg'
            'ZD0iTTcgMTRINy41SDgiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIx'
            'LjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3Vu'
            'ZCIvPgo8cGF0aCBkPSJNNyAxMEg4LjVIMTAiIHN0cm9rZT0iIzAwMDAwMCIgc3Ry'
            'b2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxp'
            'bmVqb2luPSJyb3VuZCIvPgo8cGF0aCBkPSJNNyAyTDE2LjUgMkwyMSA2LjVWMTki'
            'IHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5l'
            'Y2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8cGF0aCBkPSJN'
            'MyAyMC41VjYuNUMzIDUuNjcxNTcgMy42NzE1NyA1IDQuNSA1SDE0LjI1MTVDMTQu'
            'NDEwNiA1IDE0LjU2MzIgNS4wNjMyMSAxNC42NzU3IDUuMTc1NzRMMTcuODI0MyA4'
            'LjMyNDI2QzE3LjkzNjggOC40MzY3OSAxOCA4LjU4OTQgMTggOC43NDg1M1YyMC41'
            'QzE4IDIxLjMyODQgMTcuMzI4NCAyMiAxNi41IDIySDQuNUMzLjY3MTU3IDIyIDMg'
            'MjEuMzI4NCAzIDIwLjVaIiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0i'
            'MS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91'
            'bmQiLz4KPHBhdGggZD0iTTE0IDguNFY1LjM1MzU1QzE0IDUuMTU4MjkgMTQuMTU4'
            'MyA1IDE0LjM1MzYgNUMxNC40NDczIDUgMTQuNTM3MiA1LjAzNzI1IDE0LjYwMzYg'
            'NS4xMDM1NUwxNy44OTY0IDguMzk2NDVDMTcuOTYyOCA4LjQ2Mjc1IDE4IDguNTUy'
            'NjggMTggOC42NDY0NUMxOCA4Ljg0MTcxIDE3Ljg0MTcgOSAxNy42NDY0IDlIMTQu'
            'NkMxNC4yNjg2IDkgMTQgOC43MzEzNyAxNCA4LjRaIiBmaWxsPSIjMDAwMDAwIiBz'
            'dHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNh'
            'cD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPC9zdmc+'
        ),
        "model_check_clear": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMi44NzEzMiAy'
            'MS4xMjEzTDQuOTkyNjQgMTlNNy4xMTM5NiAxNi44Nzg3TDQuOTkyNjQgMTlNNC45'
            'OTI2NCAxOUwyLjg3MTMyIDE2Ljg3ODdNNC45OTI2NCAxOUw3LjExMzk2IDIxLjEy'
            'MTMiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1s'
            'aW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8cGF0aCBk'
            'PSJNNyAyTDE2LjUgMkwyMSA2LjVWMTkiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tl'
            'LXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVq'
            'b2luPSJyb3VuZCIvPgo8cGF0aCBkPSJNMTEgMjJIMTYuNUMxNy4zMjg0IDIyIDE4'
            'IDIxLjMyODQgMTggMjAuNVY4Ljc0ODUzQzE4IDguNTg5NCAxNy45MzY4IDguNDM2'
            'NzkgMTcuODI0MyA4LjMyNDI2TDE0LjY3NTcgNS4xNzU3NEMxNC41NjMyIDUuMDYz'
            'MjEgMTQuNDEwNiA1IDE0LjI1MTUgNUg0LjVDMy42NzE1NyA1IDMgNS42NzE1NyAz'
            'IDYuNVYxMyIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ry'
            'b2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+Cjxw'
            'YXRoIGQ9Ik0xNCA4LjRWNS4zNTM1NUMxNCA1LjE1ODI5IDE0LjE1ODMgNSAxNC4z'
            'NTM2IDVDMTQuNDQ3MyA1IDE0LjUzNzIgNS4wMzcyNSAxNC42MDM2IDUuMTAzNTVM'
            'MTcuODk2NCA4LjM5NjQ1QzE3Ljk2MjggOC40NjI3NSAxOCA4LjU1MjY4IDE4IDgu'
            'NjQ2NDVDMTggOC44NDE3MSAxNy44NDE3IDkgMTcuNjQ2NCA5SDE0LjZDMTQuMjY4'
            'NiA5IDE0IDguNzMxMzcgMTQgOC40WiIgZmlsbD0iIzAwMDAwMCIgc3Ryb2tlPSIj'
            'MDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5k'
            'IiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+Cjwvc3ZnPg=='
        ),
        "model_check_settings": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMTIgMTVDMTMu'
            'NjU2OSAxNSAxNSAxMy42NTY5IDE1IDEyQzE1IDEwLjM0MzEgMTMuNjU2OSA5IDEy'
            'IDlDMTAuMzQzMSA5IDkgMTAuMzQzMSA5IDEyQzkgMTMuNjU2OSAxMC4zNDMxIDE1'
            'IDEyIDE1WiIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ry'
            'b2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+Cjxw'
            'YXRoIGQ9Ik0xOS42MjI0IDEwLjM5NTRMMTguNTI0NyA3Ljc0NDhMMjAgNkwxOCA0'
            'TDE2LjI2NDcgNS40ODI5NUwxMy41NTc4IDQuMzY5NzRMMTIuOTM1MyAySDEwLjk4'
            'MUwxMC4zNDkxIDQuNDAxMTNMNy43MDQ0MSA1LjUxNTk2TDYgNEw0IDZMNS40NTMz'
            'NyA3Ljc4ODg1TDQuMzcyNSAxMC40NDYzTDIgMTFWMTNMNC40MDExMSAxMy42NTU1'
            'TDUuNTE1NzUgMTYuMjk5N0w0IDE4TDYgMjBMNy43OTExNiAxOC41NDAzTDEwLjM5'
            'NyAxOS42MTIzTDExIDIySDEzTDEzLjYwNDUgMTkuNjEzMkwxNi4yNTUxIDE4LjUx'
            'NTVDMTYuNjk2OSAxOC44MzEzIDE4IDIwIDE4IDIwTDIwIDE4TDE4LjUxNTkgMTYu'
            'MjQ5NEwxOS42MTM5IDEzLjU5OEwyMS45OTk5IDEyLjk3NzJMMjIgMTFMMTkuNjIy'
            'NCAxMC4zOTU0WiIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIg'
            'c3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+'
            'Cjwvc3ZnPg=='
        ),
        "help_controls": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMjAgMTBWMTRD'
            'MjAgMTguNDE4MyAxNi40MTgzIDIyIDEyIDIyQzcuNTgxNzIgMjIgNCAxOC40MTgz'
            'IDQgMTRWOUM0IDUuMTM0MDEgNy4xMzQwMSAyIDExIDJIMTJDMTYuNDE4MyAyIDIw'
            'IDUuNTgxNzIgMjAgMTBaIiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0i'
            'MS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiLz4KPHBhdGggZD0iTTEyIDJWOC40'
            'QzEyIDguNzMxMzcgMTEuNzMxNCA5IDExLjQgOUg0IiBzdHJva2U9IiMwMDAwMDAi'
            'IHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiLz4KPC9z'
            'dmc+'
        ),
        "help_update": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNOCAxOEwxMSAy'
            'MUwxNiAxNiIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ry'
            'b2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+Cjxw'
            'YXRoIGQ9Ik0yMCAxNy42MDczQzIxLjQ5MzcgMTcuMDIyMSAyMyAxNS42ODg5IDIz'
            'IDEzQzIzIDkgMTkuNjY2NyA4IDE4IDhDMTggNiAxOCAyIDEyIDJDNiAyIDYgNiA2'
            'IDhDNC4zMzMzMyA4IDEgOSAxIDEzQzEgMTUuNjg4OSAyLjUwNjI4IDE3LjAyMjEg'
            'NCAxNy42MDczIiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBz'
            'dHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4K'
            'PC9zdmc+'
        ),
        "help_about": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMTIgMjJDMTcu'
            'NTIyOCAyMiAyMiAxNy41MjI4IDIyIDEyQzIyIDYuNDc3MTUgMTcuNTIyOCAyIDEy'
            'IDJDNi40NzcxNSAyIDIgNi40NzcxNSAyIDEyQzIgMTcuNTIyOCA2LjQ3NzE1IDIy'
            'IDEyIDIyWiIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ry'
            'b2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+Cjxw'
            'YXRoIGQ9Ik05IDlDOSA1LjQ5OTk3IDE0LjUgNS41IDE0LjUgOUMxNC41IDExLjUg'
            'MTIgMTAuOTk5OSAxMiAxMy45OTk5IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13'
            'aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9p'
            'bj0icm91bmQiLz4KPHBhdGggZD0iTTEyIDE4LjAxTDEyLjAxIDE3Ljk5ODkiIHN0'
            'cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2Fw'
            'PSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8L3N2Zz4='
        ),
        "file_open": (
            'PHN2ZyB3aWR0aD0iODAwIiBoZWlnaHQ9IjgwMCIgdmlld0JveD0iMCAwIDI0IDI0'
            'IiBmaWxsPSJub25lIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmci'
            'PgogIDxwYXRoIGQ9Ik0yMCAyMUgzYTEgMSAwIDAgMS0xLTFWNGExIDEgMCAwIDEg'
            'MS0xaDQuNzM0YTEgMSAwIDAgMSAuODU3LjQ4Nkw5LjgxIDUuNTE0YTEgMSAwIDAg'
            'MCAuODU3LjQ4NkgyMGExIDEgMCAwIDEgMSAxdjMiIHN0cm9rZT0iIzAwMDAwMCIg'
            'c3Ryb2tlLWxpbmVjYXA9InJvdW5kIi8+CiAgPHBhdGggZD0ibTQuNzk5IDEwLjcz'
            'Ny0yLjQ1NSA5QTEgMSAwIDAgMCAzLjMxIDIxaDE1LjkyN2ExIDEgMCAwIDAgLjk2'
            'NS0uNzM3bDIuNDU0LTlBMSAxIDAgMCAwIDIxLjY5MiAxMEg1Ljc2NGExIDEgMCAw'
            'IDAtLjk2NS43MzdaIiBzdHJva2U9IiMwMDAwMDAiLz4KPC9zdmc+'
        ),
        "file_close": (
            'PHN2ZyB3aWR0aD0iODAwIiBoZWlnaHQ9IjgwMCIgdmlld0JveD0iMCAwIDI0IDI0'
            'IiBmaWxsPSJub25lIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmci'
            'PgogIDxwYXRoIGQ9Ik0yIDIwVjRhMSAxIDAgMCAxIDEtMWg1LjQ0OGExIDEgMCAw'
            'IDEgLjg0Ni40NjdsMS4zIDIuMDY2YTEgMSAwIDAgMCAuODQ3LjQ2N0gyMWExIDEg'
            'MCAwIDEgMSAxdjEzYTEgMSAwIDAgMS0xIDFIM2ExIDEgMCAwIDEtMS0xWiIgc3Ry'
            'b2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEiLz4KICA8cGF0aCBkPSJtMTQu'
            'NSAxNi01LTVtMCA1IDUtNSIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9'
            'IjEiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIvPgo8L3N2Zz4='
        ),
        "export_ifc": (
            'PHN2ZyBmaWxsPSIjMDAwMDAwIiBoZWlnaHQ9IjgwMCIgd2lkdGg9IjgwMCIgeG1s'
            'bnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIiB2aWV3Qm94PSIwIDAgNDgy'
            'LjEzOSA0ODIuMTM5IiB4bWw6c3BhY2U9InByZXNlcnZlIj4KICA8cGF0aCBmaWxs'
            'LXJ1bGU9ImV2ZW5vZGQiIGQ9Ik0zMTUuNDU5IDBIMTIxLjgxMmMtMjguMjkgMC01'
            'MS4zMTUgMjMuMDQxLTUxLjMxNSA1MS4zMTR2MTg5Ljc1NWgtNS4wMTNjLTExLjQx'
            'OCAwLTIwLjY3NyA5LjI1MS0yMC42NzcgMjAuNjc5djEyNS40MDRjMCAxMS40MjYg'
            'OS4yNTkgMjAuNjc3IDIwLjY3NyAyMC42NzdoNS4wMTN2MjIuOTk0YzAgMjguMzA2'
            'IDIzLjAyNSA1MS4zMTUgNTEuMzE1IDUxLjMxNWgyNjQuMjIxYzI4LjI3NSAwIDUx'
            'LjMtMjMuMDEgNTEuMy01MS4zMTVWMTIxLjQ0OXptNzAuNTczIDQ1MC43MTNoLTI2'
            'NC4yMmMtMTAuOTU1IDAtMTkuODc0LTguOTItMTkuODc0LTE5Ljg5di0yMi45OTRI'
            'MzQ4LjI0YzExLjQxOCAwIDIwLjY3OS05LjI1MSAyMC42NzktMjAuNjc3VjI2MS43'
            'NDhjMC0xMS40MjgtOS4yNjEtMjAuNjc5LTIwLjY3OS0yMC42NzlIMTAxLjkzOFY1'
            'MS4zMTRjMC0xMC45MzcgOC45MTktMTkuODU3IDE5Ljg3NC0xOS44NTdsMTgxLjg5'
            'LS4xODl2NjcuMjMzYzAgMTkuNjM4IDE1LjkzNCAzNS41ODcgMzUuNTg1IDM1LjU4'
            'N2w2NS44NjMtLjE4OS43NCAyOTYuOTI0Yy4wMDEgMTAuOTctOC45MDQgMTkuODkt'
            'MTkuODU4IDE5Ljg5TTEzMi45NTEgMjg4LjU3MmgxNy4zdjc2LjE4NWgtMTcuM3pt'
            'MjguMyAwaDQ3djE0LjQ2NmgtMjkuN3YxOC4zaDMydjE0LjFoLTMydjI5LjMxOWgt'
            'MTcuM3ptMTE5LjUyNCAxMi42MDRhMzMgMzguMDkzIDAgMSAwIDAgNTAuOTc3bC0x'
            'Mi44NTctMTAuOTk3YTE1LjcgMjEuNjU4IDAgMSAxIDAtMjguOTgzeiIvPgo8L3N2'
            'Zz4='
        ),
        "export_html": (
            'PHN2ZyBmaWxsPSIjMDAwMDAwIiBoZWlnaHQ9IjgwMCIgd2lkdGg9IjgwMCIgeG1s'
            'bnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIiB2aWV3Qm94PSIwIDAgNDgy'
            'LjEzOSA0ODIuMTM5IiB4bWw6c3BhY2U9InByZXNlcnZlIj4NCiAgPHBhdGggZD0i'
            'TTMxNS40NTkgMEgxMjEuODEyYy0yOC4yOSAwLTUxLjMxNSAyMy4wNDEtNTEuMzE1'
            'IDUxLjMxNHYxODkuNzU1aC01LjAxM2MtMTEuNDE4IDAtMjAuNjc3IDkuMjUxLTIw'
            'LjY3NyAyMC42Nzl2MTI1LjQwNGMwIDExLjQyNiA5LjI1OSAyMC42NzcgMjAuNjc3'
            'IDIwLjY3N2g1LjAxM3YyMi45OTRjMCAyOC4zMDYgMjMuMDI1IDUxLjMxNSA1MS4z'
            'MTUgNTEuMzE1aDI2NC4yMjFjMjguMjc1IDAgNTEuMy0yMy4wMSA1MS4zLTUxLjMx'
            'NVYxMjEuNDQ5ek02Ny4xOTQgMzY0Ljc1N3YtNzYuMTg1aDE3LjMwNHYyOS4yODFo'
            'MjguMzd2LTI5LjI4MWgxNy4xNzh2NzYuMTg1aC0xNy4xNzhWMzMyLjg5aC0yOC4z'
            'N3YzMS44Njd6bTMxOC44MzggODUuOTU2aC0yNjQuMjJjLTEwLjk1NSAwLTE5Ljg3'
            'NC04LjkyLTE5Ljg3NC0xOS44OXYtMjIuOTk0SDM0OC4yNGMxMS40MTggMCAyMC42'
            'NzktOS4yNTEgMjAuNjc5LTIwLjY3N1YyNjEuNzQ4YzAtMTEuNDI4LTkuMjYxLTIw'
            'LjY3OS0yMC42NzktMjAuNjc5SDEwMS45MzhWNTEuMzE0YzAtMTAuOTM3IDguOTE5'
            'LTE5Ljg1NyAxOS44NzQtMTkuODU3bDE4MS44OS0uMTg5djY3LjIzM2MwIDE5LjYz'
            'OCAxNS45MzQgMzUuNTg3IDM1LjU4NSAzNS41ODdsNjUuODYzLS4xODkuNzQgMjk2'
            'LjkyNGMuMDAxIDEwLjk3LTguOTA0IDE5Ljg5LTE5Ljg1OCAxOS44OW0tMjQ2Ljc1'
            'LTE0Ny42NzV2LTE0LjQ2Nmg1OC41NDl2MTQuNDY2aC0yMC44MDR2NjEuNzE5aC0x'
            'Ny4yOXYtNjEuNzE5em02NS41MTQgNjEuNzE5IDQuODU1LTc2LjE4NWgyMi45NDhs'
            'Ny40NTQgMjUuNDM2YzIuMzggOC44MTEgNC43NTkgMTguMzE0IDYuNDQ2IDI3LjIz'
            'M2guMzQ3YzIuMTQzLTguODEgNC43NDQtMTguODY0IDcuMjM0LTI3LjM0M2w4LjEz'
            'My0yNS4zMjZoMjIuNDg5bDQuMTkzIDc2LjE4NWgtMTYuODQ5bC0xLjEzNS0yOS4x'
            'NTdjLS4zMy05LjE1Ny0uNjc4LTIwLjIzNi0uNjc4LTMxLjMxNWgtLjMzMWMtMi4z'
            'NzkgOS43MjQtNS41NDcgMjAuNTY3LTguNDc5IDI5LjUwM2wtOS4yNjcgMjkuNzI1'
            'aC0xMy40NTlsLTguMTMyLTI5LjUwNGMtMi40OTEtOC45Mi01LjA5LTE5Ljc3OS02'
            'LjkwMy0yOS43MjRoLS4yMjFjLS40NTcgMTAuMjkyLS43ODggMjIuMDQ4LTEuMzU1'
            'IDMxLjUzNmwtMS4zNTUgMjguOTM2em0xNDQuODUzLTE0LjQ2OHYxNC40NjhoLTQ3'
            'LjU5NnYtNzYuMTg1aDE3LjMwNnY2MS43MTd6Ii8+DQo8L3N2Zz4NCg=='
        ),
        "settings_styles": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMTMuMDIwNyA1'
            'LjgyODM5TDE1Ljg0OTEgMi45OTk5NkwyMC43OTg4IDcuOTQ5NzFMMTcuOTcwNCAx'
            'MC43NzgxTTEzLjAyMDcgNS44MjgzOUwzLjQxNDA1IDE1LjQzNUMzLjIyNjUyIDE1'
            'LjYyMjUgMy4xMjExNiAxNS44NzY5IDMuMTIxMTYgMTYuMTQyMVYyMC42Nzc2SDcu'
            'NjU2NjlDNy45MjE5MSAyMC42Nzc2IDguMTc2MjYgMjAuNTcyMyA4LjM2MzggMjAu'
            'Mzg0N0wxNy45NzA0IDEwLjc3ODFNMTMuMDIwNyA1LjgyODM5TDE3Ljk3MDQgMTAu'
            'Nzc4MSIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9IjEuNSIgc3Ryb2tl'
            'LWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+Cjwvc3Zn'
            'Pg=='
        ),
        "settings_units": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMTYgN1YyLjZD'
            'MTYgMi4yNjg2MyAxNS43MzE0IDIgMTUuNCAySDguNkM4LjI2ODYzIDIgOCAyLjI2'
            'ODYzIDggMi42VjIxLjRDOCAyMS43MzE0IDguMjY4NjMgMjIgOC42IDIySDE1LjRD'
            'MTUuNzMxNCAyMiAxNiAyMS43MzE0IDE2IDIxLjRWMTdNMTYgN0gxM00xNiA3VjEy'
            'TTE2IDEySDEzTTE2IDEyVjE3TTE2IDE3SDEzIiBzdHJva2U9IiMwMDAwMDAiIHN0'
            'cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1s'
            'aW5lam9pbj0icm91bmQiLz4KPC9zdmc+'
        ),
        "settings_png": (
            'PHN2ZyBmaWxsPSIjMDAwMDAwIiBoZWlnaHQ9IjgwMCIgd2lkdGg9IjgwMCIgeG1s'
            'bnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIiB2aWV3Qm94PSIwIDAgNDgy'
            'LjEzOSA0ODIuMTM5IiB4bWw6c3BhY2U9InByZXNlcnZlIj4KICA8cGF0aCBmaWxs'
            'LXJ1bGU9ImV2ZW5vZGQiIGQ9Ik0zMTUuNDU5IDBIMTIxLjgxMmMtMjguMjkgMC01'
            'MS4zMTUgMjMuMDQxLTUxLjMxNSA1MS4zMTR2MTg5Ljc1NWgtNS4wMTNjLTExLjQx'
            'OCAwLTIwLjY3NyA5LjI1MS0yMC42NzcgMjAuNjc5djEyNS40MDRjMCAxMS40MjYg'
            'OS4yNTkgMjAuNjc3IDIwLjY3NyAyMC42NzdoNS4wMTN2MjIuOTk0YzAgMjguMzA2'
            'IDIzLjAyNSA1MS4zMTUgNTEuMzE1IDUxLjMxNWgyNjQuMjIxYzI4LjI3NSAwIDUx'
            'LjMtMjMuMDEgNTEuMy01MS4zMTVWMTIxLjQ0OXptNzAuNTczIDQ1MC43MTNoLTI2'
            'NC4yMmMtMTAuOTU1IDAtMTkuODc0LTguOTItMTkuODc0LTE5Ljg5di0yMi45OTRI'
            'MzQ4LjI0YzExLjQxOCAwIDIwLjY3OS05LjI1MSAyMC42NzktMjAuNjc3VjI2MS43'
            'NDhjMC0xMS40MjgtOS4yNjEtMjAuNjc5LTIwLjY3OS0yMC42NzlIMTAxLjkzOFY1'
            'MS4zMTRjMC0xMC45MzcgOC45MTktMTkuODU3IDE5Ljg3NC0xOS44NTdsMTgxLjg5'
            'LS4xODl2NjcuMjMzYzAgMTkuNjM4IDE1LjkzNCAzNS41ODcgMzUuNTg1IDM1LjU4'
            'N2w2NS44NjMtLjE4OS43NCAyOTYuOTI0Yy4wMDEgMTAuOTctOC45MDQgMTkuODkt'
            'MTkuODU4IDE5Ljg5ek0xMTEuMzYzIDI4OC41NzJIMTM1LjM2M0EyMyAyMyAwIDAg'
            'MSAxMzUuMzYzIDMzNC41NzJIMTI4LjY2M1YzNjQuNzU3SDExMS4zNjN6TTEyOC42'
            'NjMgMzAyLjg3MkgxMzUuMzYzQTguNyA4LjcgMCAwIDEgMTM1LjM2MyAzMjAuMjcy'
            'SDEyOC42NjN6TTE3MC4zNjMgMzY0Ljc1N1YyODguNTcySDE4Ny44NjNMMjA3Ljg2'
            'MyAzMzQuNzU3VjI4OC41NzJIMjI0LjM2M1YzNjQuNzU3SDIwNi44NjNMMTg2Ljg2'
            'MyAzMTguNTcyVjM2NC43NTd6TTI5NC42NDIgMzAyLjE3OUEzMyAzOC4wOTMgMCAx'
            'IDAgMzAyLjM2MyAzMjYuNjY0VjMyMi42NjRIMjcwLjM2M1YzMzYuNjY0SDI4My4y'
            'ODlBMTUuNyAyMS42NTggMCAxIDEgMjgxLjM5IDMxMi43NDN6Ii8+Cjwvc3ZnPgo='
        ),
        "settings_calc_ef": (
            'PHN2ZyBmaWxsPSIjMDAwMDAwIiB3aWR0aD0iODAwIiBoZWlnaHQ9IjgwMCIgdmll'
            'd0JveD0iMCAwIDI0IDI0IiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9z'
            'dmciPgogIDxwYXRoIGQ9Ik0yMyA0YTEgMSAwIDAgMC0xLTFIMmExIDEgMCAwIDAt'
            'MSAxdjE2YTEgMSAwIDAgMCAxIDFoMjBhMSAxIDAgMCAwIDEtMVpNOC41MjEgMTlh'
            'MjQgMjQgMCAwIDAgLjk4Ni0zLjEzM2MxLjgyMS42MTIgMy41MDUgMS4yNzIgNS40'
            'IDEuNzI0QTIwIDIwIDAgMCAxIDE0LjM1NiAxOVpNMyA5LjUwOGE0LjU3IDQuNTcg'
            'MCAwIDEgNC40MjctMS40MzkgMTMuOCAxMy44IDAgMCAxIC41IDUuMjY2QTYuNTMg'
            'Ni41MyAwIDAgMCAzIDE0LjEyWk0xNC4zNTcgNWEyMi40IDIyLjQgMCAwIDEgMS4x'
            'NzYgMy40ODNjLTIuMjM4LS41MTItNC4wOTMtMS4zNDctNi41LTIuMDU4QTI5IDI5'
            'IDAgMCAwIDguNTIxIDVabS00LjQ4NiA4Ljg3OGExNC42IDE0LjYgMCAwIDAtLjIz'
            'Ny01LjE3MSA0NCA0NCAwIDAgMCA2LjI4NCAxLjg5MyAxMy41IDEzLjUgMCAwIDEt'
            'LjQyOCA1LjA3OGMtMS45MzEtLjQ0OC0zLjgzOC0xLjIxNS01LjYxOS0xLjhtOC4w'
            'NzQtMy4wNTRhMTAuMyAxMC4zIDAgMCAwIDMuMDU1LS4zdjUuMTM5YTkuMSA5LjEg'
            'MCAwIDEtMy41MjYuMzM3IDE1LjUgMTUuNSAwIDAgMCAuNDcxLTUuMTc2TTIxIDgu'
            'NDU4YTkgOSAwIDAgMS0zLjM0NC4zNTRBMjMuMyAyMy4zIDAgMCAwIDE2LjUyMSA1'
            'SDIxWk02LjM1NyA1Yy4xMS4yNTIuMjQ1LjU3OS4zOTMuOTcyQTYuMzcgNi4zNyAw'
            'IDAgMCAzIDYuOTE3VjVaTTMgMTYuNzExQTQuNTggNC41OCAwIDAgMSA3LjU4MyAx'
            'NS4zIDIyLjUgMjIuNSAwIDAgMSA2LjM1NyAxOUgzWk0xNi41MjEgMTlxLjE4NC0u'
            'NDY4LjM4NC0xLjA1MkExMC45IDEwLjkgMCAwIDAgMjEgMTcuNzI1VjE5WiIvPgo8'
            'L3N2Zz4='
        ),
        "settings_clip_margin": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMjAgMjBINFYx'
            'NkgyMFYyMFoiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0'
            'cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8'
            'cGF0aCBkPSJNMiAxMkgyMiIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9'
            'IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJv'
            'dW5kIi8+CjxwYXRoIGQ9Ik03IDRINFY3IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9r'
            'ZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5l'
            'am9pbj0icm91bmQiLz4KPHBhdGggZD0iTTExIDRIMTMiIHN0cm9rZT0iIzAwMDAw'
            'MCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ry'
            'b2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8cGF0aCBkPSJNMTcgNEgyMFY3IiBzdHJv'
            'a2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0i'
            'cm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPC9zdmc+'
        ),
        "settings_grid": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMjEgMy42VjEy'
            'SDEyVjNIMjAuNEMyMC43MzE0IDMgMjEgMy4yNjg2MyAyMSAzLjZaIiBzdHJva2U9'
            'IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41Ii8+CjxwYXRoIGQ9Ik0yMSAyMC40'
            'VjEySDEyVjIxSDIwLjRDMjAuNzMxNCAyMSAyMSAyMC43MzE0IDIxIDIwLjRaIiBz'
            'dHJva2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41Ii8+CjxwYXRoIGQ9Ik0z'
            'IDEyVjMuNkMzIDMuMjY4NjMgMy4yNjg2MyAzIDMuNiAzSDEyVjEySDNaIiBzdHJv'
            'a2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41Ii8+CjxwYXRoIGQ9Ik0zIDEy'
            'VjIwLjRDMyAyMC43MzE0IDMuMjY4NjMgMjEgMy42IDIxSDEyVjEySDNaIiBzdHJv'
            'a2U9IiMwMDAwMDAiIHN0cm9rZS13aWR0aD0iMS41Ii8+Cjwvc3ZnPg=='
        ),
        "settings_api_server": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0iaXNvLTg4NTktMSI/Pgo8IS0t'
            'IFVwbG9hZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0'
            'b3I6IFNWRyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8IURPQ1RZUEUgc3ZnIFBVQkxJ'
            'QyAiLS8vVzNDLy9EVEQgU1ZHIDEuMS8vRU4iICJodHRwOi8vd3d3LnczLm9yZy9H'
            'cmFwaGljcy9TVkcvMS4xL0RURC9zdmcxMS5kdGQiPgo8c3ZnIGZpbGw9IiMwMDAw'
            'MDAiIGhlaWdodD0iODAwcHgiIHdpZHRoPSI4MDBweCIgdmVyc2lvbj0iMS4xIiBp'
            'ZD0iQ2FwYV8xIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHht'
            'bG5zOnhsaW5rPSJodHRwOi8vd3d3LnczLm9yZy8xOTk5L3hsaW5rIiAKCSB2aWV3'
            'Qm94PSIwIDAgMzgwIDM4MCIgeG1sOnNwYWNlPSJwcmVzZXJ2ZSI+CjxnPgoJPHBh'
            'dGggZD0iTTkxLjQyNSwxNTcuNDM1Yy0xLjA2NS0yLjI5Ny0zLjM2Ni0zLjc2Ny01'
            'Ljg5Ny0zLjc2N2MtMC4wMDUsMC0wLjAxLDAtMC4wMTUsMGMtMi41MzcsMC4wMDYt'
            'NC44MzksMS40ODctNS44OTUsMy43OTQKCQlMNDcuNDAyLDIyNy44M2MtMS40OTQs'
            'My4yNjQtMC4wNiw3LjEyMiwzLjIwNCw4LjYxNmMwLjg3NywwLjQwMSwxLjc5Nyww'
            'LjU5MSwyLjcwMiwwLjU5MWMyLjQ2NCwwLDQuODIxLTEuNDA5LDUuOTE0LTMuNzk2'
            'CgkJbDguMDgtMTcuNjQ5aDM2Ljc1bDguMTkzLDE3LjY3N2MxLjUxLDMuMjU3LDUu'
            'MzczLDQuNjc0LDguNjMxLDMuMTY0YzMuMjU3LTEuNTEsNC42NzMtNS4zNzQsMy4x'
            'NjQtOC42MzFMOTEuNDI1LDE1Ny40MzV6CgkJIE03My4yNTQsMjAyLjU5MmwxMi4z'
            'MTEtMjYuODg4bDEyLjQ2MiwyNi44ODhINzMuMjU0eiIvPgoJPHBhdGggZD0iTTE2'
            'Ni40OTYsMTUyLjg2NUgxMzUuMDdjLTMuNTksMC02LjUsMi45MS02LjUsNi41djcx'
            'LjE3YzAsMy41OSwyLjkxLDYuNSw2LjUsNi41YzMuNTksMCw2LjUtMi45MSw2LjUt'
            'Ni41VjIwMy41aDI0LjkyNgoJCWMxMy45NiwwLDI1LjMxNi0xMS4zNTcsMjUuMzE2'
            'LTI1LjMxNkMxOTEuODEzLDE2NC4yMjMsMTgwLjQ1NiwxNTIuODY1LDE2Ni40OTYs'
            'MTUyLjg2NXogTTE2Ni40OTYsMTkwLjVIMTQxLjU3di0yNC42MzVoMjQuOTI2CgkJ'
            'YzYuNzkyLDAsMTIuMzE2LDUuNTI2LDEyLjMxNiwxMi4zMThDMTc4LjgxMywxODQu'
            'OTc1LDE3My4yODgsMTkwLjUsMTY2LjQ5NiwxOTAuNXoiLz4KCTxwYXRoIGQ9Ik0y'
            'MDMuMzEzLDE1Mi44NjVjLTMuNTksMC02LjUsMi45MS02LjUsNi41djcxLjE3YzAs'
            'My41OSwyLjkxLDYuNSw2LjUsNi41czYuNS0yLjkxLDYuNS02LjV2LTcxLjE3CgkJ'
            'QzIwOS44MTMsMTU1Ljc3NSwyMDYuOTAyLDE1Mi44NjUsMjAzLjMxMywxNTIuODY1'
            'eiIvPgoJPHBhdGggZD0iTTM2OC4zMTcsNDYuNDg3SDExLjY4NEM1LjI0MSw0Ni40'
            'ODcsMCw1MS43MywwLDU4LjE3M3YyNjMuNjU2YzAsNi40NDIsNS4yNDEsMTEuNjg0'
            'LDExLjY4NCwxMS42ODRoMzU2LjYzNAoJCWM2LjQ0MiwwLDExLjY4My01LjI0Miwx'
            'MS42ODMtMTEuNjg0VjU4LjE3M0MzODAsNTEuNzMsMzc0Ljc2LDQ2LjQ4NywzNjgu'
            'MzE3LDQ2LjQ4N3ogTTI4MC45NDksMjU5LjI2OAoJCWM1LjE2Mi0xMi4xOTIsMTcu'
            'MDUzLTIwLjA3LDMwLjI5NS0yMC4wN2M0LjQxMSwwLDguNzIxLDAuODc4LDEyLjgx'
            'MywyLjYxYzE2LjY5Niw3LjA3MiwyNC41MjksMjYuNDA4LDE3LjQ2MSw0My4xMDUK'
            'CQljLTUuMTY3LDEyLjE5MS0xNy4wNTgsMjAuMDY4LTMwLjI5NCwyMC4wNjhjMCww'
            'LDAsMC0wLjAwMSwwYy00LjQxMSwwLTguNzIxLTAuODc4LTEyLjgxLTIuNjExCgkJ'
            'Yy04LjA4OS0zLjQyNC0xNC4zNjEtOS43OTMtMTcuNjU5LTE3LjkzNUMyNzcuNDU1'
            'LDI3Ni4yOTQsMjc3LjUyNCwyNjcuMzU2LDI4MC45NDksMjU5LjI2OHogTTMyMC44'
            'NjgsNzkuNzcxCgkJYzYuODQ0LDAsMTIuMzg3LDUuNTQ3LDEyLjM4NywxMi4zODdj'
            'MCw2Ljg0Mi01LjU0MywxMi4zODctMTIuMzg3LDEyLjM4N2MtNi44MzksMC0xMi4z'
            'ODUtNS41NDUtMTIuMzg1LTEyLjM4NwoJCUMzMDguNDgzLDg1LjMxOCwzMTQuMDI5'
            'LDc5Ljc3MSwzMjAuODY4LDc5Ljc3MXogTTI4My43MTUsNzkuNzcxYzYuODM5LDAs'
            'MTIuMzg2LDUuNTQ3LDEyLjM4NiwxMi4zODcKCQljMCw2Ljg0Mi01LjU0NywxMi4z'
            'ODctMTIuMzg2LDEyLjM4N2MtNi44MzksMC0xMi4zODctNS41NDUtMTIuMzg3LTEy'
            'LjM4N0MyNzEuMzI4LDg1LjMxOCwyNzYuODc2LDc5Ljc3MSwyODMuNzE1LDc5Ljc3'
            'MXoKCQkgTTI0Ni41NjEsNzkuNzcxYzYuODM5LDAsMTIuMzgxLDUuNTQ3LDEyLjM4'
            'MSwxMi4zODdjMCw2Ljg0Mi01LjU0MiwxMi4zODctMTIuMzgxLDEyLjM4N2MtNi44'
            'NDQsMC0xMi4zODctNS41NDUtMTIuMzg3LTEyLjM4NwoJCUMyMzQuMTc1LDg1LjMx'
            'OCwyMzkuNzE4LDc5Ljc3MSwyNDYuNTYxLDc5Ljc3MXogTTIxLjI3LDMxNC4wMVYx'
            'NDEuNDI0SDM1OC43M3Y2Ny4yNzRjLTEuNTM3LTIuMjAyLTMuNjc3LTQuMDItNi4z'
            'MjctNS4xNDMKCQlsLTIwLjYxNC04LjcyNmMtMS44MzUtMC43NzgtMy43NzEtMS4x'
            'NzItNS43NTQtMS4xNzJjLTUuOTU2LDAtMTEuMzAzLDMuNTQtMTMuNjIzLDkuMDJs'
            'LTEuMjUzLDIuOTU5CgkJYy05LjIyNywwLjEyOS0xOC4zODEsMi4yNTUtMjYuNzI4'
            'LDYuMTkzbC0yLjQyNi0yLjEwN2MtMS4xNzQtMS4wMTgtMi40OTktMS44NDEtMy45'
            'MzItMi40NDdjLTEuODQxLTAuNzc5LTMuNzgyLTEuMTc0LTUuNzcxLTEuMTc0CgkJ'
            'Yy00LjI3NiwwLTguMzQxLDEuODU4LTExLjE1NCw1LjA5OWwtMTQuNjcxLDE2Ljkx'
            'NWMtMi41ODMsMi45ODYtMy44NTUsNi43OTQtMy41ODEsMTAuNzM1YzAuMjg1LDMu'
            'OTQxLDIuMDg0LDcuNTM1LDUuMDY0LDEwLjExNQoJCWwyLjQxNywyLjA5OGMtMi43'
            'NTUsOC44NDktMy41NjMsMTguMTc5LTIuMzY1LDI3LjM0NGwtMi43NDksMS42NTRj'
            'LTYuOTgxLDQuMi05LjI0MiwxMy4zMDItNS4wMzksMjAuMjkzTDI0OS4wNDQsMzE1'
            'SDIyLjI2CgkJQzIxLjcxNCwzMTUsMjEuMjcsMzE0LjU1NiwyMS4yNywzMTQuMDF6'
            'Ii8+CjwvZz4KPC9zdmc+'
        ),
        "measure_distance": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9hZGVk'
            'IHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNWRyBSZXBv'
            'IE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0PSI4MDBweCIg'
            'dmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0iaHR0cDovL3d3dy53'
            'My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMTUgNUgxOE0yMSA1SDE4TTE4IDVWMk0x'
            'OCA1VjgiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1s'
            'aW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8cGF0aCBkPSJN'
            'MTEgN1YyLjZDMTEgMi4yNjg2MyAxMC43MzE0IDIgMTAuNCAySDMuNkMzLjI2ODYzIDIg'
            'MyAyLjI2ODYzIDMgMi42VjIxLjRDMyAyMS43MzE0IDMuMjY4NjMgMjIgMy42IDIySDEw'
            'LjRDMTAuNzMxNCAyMiAxMSAyMS43MzE0IDExIDIxLjRWMTdNMTEgN0g4TTExIDdWMTJN'
            'MTEgMTJIOE0xMSAxMlYxN00xMSAxN0g4IiBzdHJva2U9IiMwMDAwMDAiIHN0cm9rZS13'
            'aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0i'
            'cm91bmQiLz4KPC9zdmc+'
        ),
        "view_profiles": (
            'PHN2ZyB3aWR0aD0iODAwIiBoZWlnaHQ9IjgwMCIgeG1sbnM9Imh0dHA6Ly93d3cudzMu'
            'b3JnLzIwMDAvc3ZnIiB2aWV3Qm94PSIwIDAgNDAgNDAiPgogIDxwYXRoIGZpbGw9Im5v'
            'bmUiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIyIiBzdHJva2UtbGluZWpv'
            'aW49InJvdW5kIiBzdHJva2UtbGluZWNhcD0icm91bmQiIGQ9Ik02LjUgMjQuNSAyNC41'
            'IDYuNWg5djlsLTE4IDE4aC05emg5djltMC05IDE4LTE4Ii8+Cjwvc3ZnPgo='
        ),
        "view_wire": (
            'PHN2ZyB3aWR0aD0iODAwcHgiIGhlaWdodD0iODAwcHgiIHZpZXdCb3g9IjAgMCAyNCAy'
            'NCIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4K'
            'PHBhdGggZD0iTTMgMjBMMjEgNCIgc3Ryb2tlPSIjMDAwMDAwIiBzdHJva2Utd2lkdGg9'
            'IjEuNSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5k'
            'Ii8+Cjwvc3ZnPg=='
        ),
        "measure_angle": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0iaXNvLTg4NTktMSI/Pg0KPCEtLSBV'
            'cGxvYWRlZCB0bzogU1ZHIFJlcG8sIHd3dy5zdmdyZXBvLmNvbSwgR2VuZXJhdG9yOiBT'
            'VkcgUmVwbyBNaXhlciBUb29scyAtLT4NCjxzdmcgZmlsbD0iIzAwMDAwMCIgaGVpZ2h0'
            'PSI4MDBweCIgd2lkdGg9IjgwMHB4IiB2ZXJzaW9uPSIxLjEiIGlkPSJMYXllcl8xIiB4'
            'bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHhtbG5zOnhsaW5rPSJodHRw'
            'Oi8vd3d3LnczLm9yZy8xOTk5L3hsaW5rIiANCgkgdmlld0JveD0iMCAwIDUxMiA1MTIi'
            'IHhtbDpzcGFjZT0icHJlc2VydmUiPg0KPGc+DQoJPGc+DQoJCTxwYXRoIGQ9Ik00OTUu'
            'MzA0LDQyNS43MzhIMjU1LjQxN2MtMy41NzYtNTIuMDMxLTIzLjgyOC0xMDAuODQyLTU4'
            'LjE4NS0xNDAuMjNMNDAxLjM3MSw4MS4zN2M2LjUyLTYuNTIsNi41Mi0xNy4wOTEsMC0y'
            'My42MTENCgkJCWMtNi41MTktNi41Mi0xNy4wOTEtNi41Mi0yMy42MTEsMEw0Ljg5LDQz'
            'MC42MjljLTMuMjgyLDMuMjgyLTQuOTg0LDcuNzAyLTQuODg2LDEyLjE3MmMwLjAxOCww'
            'LjgxMywwLjA5NSwxLjYyNywwLjIzMywyLjQzNg0KCQkJYzAuMjA3LDEuMjE0LDAuNTUs'
            'Mi40MTYsMS4wMzQsMy41ODZjMi41ODQsNi4yMzksOC42NzIsMTAuMzA3LDE1LjQyNSwx'
            'MC4zMDdoMjIyLjYwOWgyNTZjOS4yMiwwLDE2LjY5Ni03LjQ3NSwxNi42OTYtMTYuNjk2'
            'DQoJCQlTNTA0LjUyNSw0MjUuNzM4LDQ5NS4zMDQsNDI1LjczOHogTTU3LjAwMiw0MjUu'
            'NzM4bDExNi41NjItMTE2LjU2MWMyOC4xMzYsMzIuOTg4LDQ0LjkyNyw3My40NDYsNDgu'
            'MzgsMTE2LjU2MUg1Ny4wMDJ6Ii8+DQoJPC9nPg0KPC9nPg0KPC9zdmc+'
        ),
        "settings_api_url": (
            'PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0idXRmLTgiPz48IS0tIFVwbG9h'
            'ZGVkIHRvOiBTVkcgUmVwbywgd3d3LnN2Z3JlcG8uY29tLCBHZW5lcmF0b3I6IFNW'
            'RyBSZXBvIE1peGVyIFRvb2xzIC0tPgo8c3ZnIHdpZHRoPSI4MDBweCIgaGVpZ2h0'
            'PSI4MDBweCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiB4bWxucz0i'
            'aHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPgo8cGF0aCBkPSJNMTMgMTZIMTgi'
            'IHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5l'
            'Y2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8cGF0aCBkPSJN'
            'NiA4TDEwIDEyTDYgMTYiIHN0cm9rZT0iIzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIx'
            'LjUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3Vu'
            'ZCIvPgo8cGF0aCBkPSJNMiAxOFY2QzIgNC44OTU0MyAyLjg5NTQzIDQgNCA0SDIw'
            'QzIxLjEwNDYgNCAyMiA0Ljg5NTQzIDIyIDZWMThDMjIgMTkuMTA0NiAyMS4xMDQ2'
            'IDIwIDIwIDIwSDRDMi44OTU0MyAyMCAyIDE5LjEwNDYgMiAxOFoiIHN0cm9rZT0i'
            'IzAwMDAwMCIgc3Ryb2tlLXdpZHRoPSIxLjUiIHN0cm9rZS1saW5lY2FwPSJyb3Vu'
            'ZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8L3N2Zz4='
        ),
    }

    def _make_view_icon(self, kind: str) -> QIcon:
        """Cree une icone a partir des donnees PNG embarquees (converties depuis SVG)."""
        import base64
        # Correspondance kind -> cle dans _SVG_ICON_DATA
        key_map = {
            "front_back":   "front_back",
            "left_right":   "left_right",
            "top_bottom":   "top_bottom",
            "iso":          "iso",
            "isometric":    "iso",
            "filter":       "filter",
            "filter_clear": "filter_clear",
            "parcourir":    "parcourir",
            "effacer":      "effacer",
        }
        key = key_map.get(kind)
        if key and key in self._SVG_ICON_DATA:
            raw = base64.b64decode(''.join(self._SVG_ICON_DATA[key]))
            pm = QPixmap()
            pm.loadFromData(raw)
            # Adapter la couleur si theme sombre : inverser uniquement RGB, pas le canal alpha
            is_dark = getattr(self, 'theme_name', DEFAULT_THEME) == 'dark'
            if is_dark:
                from PySide6.QtGui import QImage
                img = pm.toImage().convertToFormat(QImage.Format_ARGB32)
                img.invertPixels(QImage.InvertRgb)
                pm = QPixmap.fromImage(img)
            return QIcon(pm)
        # Icones SVG vectorielles (onglet Resultats) : rendu direct via loadFromData
        if kind in self._SVG_VECTOR_DATA:
            raw_svg = base64.b64decode(''.join(self._SVG_VECTOR_DATA[kind]))
            is_dark = getattr(self, 'theme_name', DEFAULT_THEME) == 'dark'
            if is_dark:
                raw_svg = raw_svg.replace(b'stroke="#000000"', b'stroke="#ffffff"')
                raw_svg = raw_svg.replace(b'fill="#000000"', b'fill="#ffffff"')
            pm = QPixmap()
            pm.loadFromData(raw_svg)
            if pm.isNull():
                pm = QPixmap(32, 32)
                pm.fill(Qt.transparent)
            return QIcon(pm)
        # Fallback : icone vide
        pm = QPixmap(28, 28)
        pm.fill(Qt.transparent)
        return QIcon(pm)

    def _make_api_icon(self, kind: str, dim: bool = False) -> QIcon:
        icon = self._make_view_icon(kind)
        if not dim:
            return icon
        pm = icon.pixmap(48, 48)
        faded = QPixmap(pm.size())
        faded.fill(Qt.transparent)
        p = QPainter(faded)
        p.setOpacity(0.3)
        p.drawPixmap(0, 0, pm)
        p.end()
        return QIcon(faded)


    def _refresh_toolbar_icons(self):
        """Reapplique les icones de la toolbar apres un changement de theme."""
        btn_kinds = [
            (self.fit_btn,         "zoom_etendu"),
            (self.zoom_window_btn, "zoom_fenetre"),
            (self.view_front_btn,  "front_back"),
            (self.view_left_btn,   "left_right"),
            (self.view_top_btn,    "top_bottom"),
            (self.view_iso_btn,    "iso"),
            (self.flight_btn,      "flight_mode"),
            (self.filter_btn,      "filter"),
            (self.clear_filter_btn,"filter_clear"),
            (self.window_select_btn, "window_select"),
            (self.minimap_btn,     "map"),
            (self.clip_btn,        "coupe"),
            (self.measure_distance_btn, "measure_distance"),
            (self.measure_angle_btn, "measure_angle"),
            (self.frame_btn,       "frame_tool"),
            (self.camera_btn,      "camera"),
            (self.invert_btn,      "inverse"),
            (self.scene_light_btn, "light_bulb"),
            (self.clear_log_btn,   "effacer"),
            (self.load_btn,        "charger_modele"),
        ]
        for btn, kind in btn_kinds:
            if btn is not None:
                btn.setIcon(self._make_view_icon(kind))
        # Rafraichir aussi les icones SVG de l'onglet Resultats
        if self.analysis_results_apply_btn is not None:
            self.analysis_results_apply_btn.setIcon(self._make_view_icon("appliquer"))
        if self.analysis_results_export_btn is not None:
            self.analysis_results_export_btn.setIcon(self._make_view_icon("exporter"))
        if self.calc_btn is not None:
            self.calc_btn.setIcon(self._make_view_icon("calculer"))
        # Rafraichir aussi l'icone isoler
        if self.isolate_btn is not None:
            active = self.isolate_btn.isChecked()
            self._apply_isolate_button_icon(active)

    # Boutons de vue de la page exportee : (nom dans la page, icone du viewer)
    _HTML_VIEW_ICONS = (("fit", "zoom_etendu"), ("front", "front_back"), ("top", "top_bottom"),
                        ("right", "left_right"), ("iso", "iso"),
                        ("distance", "measure_distance"), ("angle", "measure_angle"),
                        ("mode_profiles", "view_profiles"), ("mode_wire", "view_wire"))

    def _html_view_icons(self) -> dict:
        """Icones des boutons de vue en data URL PNG, dans le theme courant."""
        urls = {}
        for name, kind in self._HTML_VIEW_ICONS:
            data = QByteArray()
            buffer = QBuffer(data)
            buffer.open(QIODevice.WriteOnly)
            self._make_view_icon(kind).pixmap(48, 48).save(buffer, "PNG")
            urls[name] = "data:image/png;base64," + bytes(data.toBase64()).decode("ascii")
        return urls

    def _setup_view_button(self, button, kind: str, tooltip: str):
        button.setText("")
        button.setToolTip(tooltip)
        button.setIcon(self._make_view_icon(kind))
        button.setIconSize(QSize(24, 24))
        button.setMinimumWidth(34)
        button.setMinimumHeight(30)
        button.setMaximumHeight(30)
        button.setObjectName("iconBtn")

    def _apply_style(self):
        # qt-material handles the global stylesheet; we only add app-specific tweaks
        app_bg = QT_MATERIAL_EXTRA_COLORS[self.theme_name]["secondaryDarkColor"]
        self.setStyleSheet(
            f"""
            QFrame#titleBar {{
                background: transparent;
                border: none;
            }}
            QPushButton#primary {{
                font-weight: bold;
            }}
            QPushButton#clearLogBtn {{
                padding: 4px 10px;
                min-height: 24px;
                max-height: 24px;
            }}
            QPushButton#apiStopBtn {{
                background: {ERROR_COL};
                color: white;
                border: 1px solid {ERROR_COL};
                font-weight: bold;
            }}
            QPushButton#apiStopBtn:hover {{
                background: #ff6b6b;
                border: 1px solid #ff6b6b;
            }}
            QTextEdit {{
                border-radius: 8px;
                padding: 4px;
                font-family: "Be Vietnam Pro";
                font-size: 11px;
            }}
            QSplitter::handle {{
                background: transparent;
            }}
            QProgressBar {{
                border-radius: 8px;
                text-align: center;
                min-height: 22px;
            }}
            QProgressBar::chunk {{
                border-radius: 7px;
            }}
            QTabWidget::pane, QStackedWidget#sideContent {{
                border: 1px solid {BORDER};
                top: -1px;
            }}
            QTabBar::tab {{
                border: 1px solid {BORDER};
                border-bottom: none;
                border-left: none;
                border-radius: 0px;
                border-top-right-radius: 4px;
                padding: 2px 10px;
                font-weight: bold;
                color: {FG};
            }}
            QTabBar::tab:first {{
                border-left: 1px solid {BORDER};
            }}
            QTabBar::tab:selected {{
                background: {PANEL};
                padding-top: 4px;
            }}
            QTabBar::tab:!selected {{
                margin-top: 2px;
                background: {app_bg};
            }}
            QTabBar::tab:!selected:hover {{
                background: {PANEL};
            }}
            /* Ligne d'onglets (Journal.../Systemes) marquee inactive via la
               propriete dynamique rowActive (cf _set_side_tab_row_active) :
               son onglet "current" doit paraitre comme les autres non-selectionnes. */
            QTabBar[rowActive="false"]::tab:selected {{
                margin-top: 2px;
                padding-top: 2px;
                background: {app_bg};
            }}
            /* qt-material ne style pas les cases des QTreeView (carre noir par defaut) */
            QTreeWidget#systemsTree::indicator {{
                width: 16px;
                height: 16px;
            }}
            QTreeWidget#systemsTree::indicator:checked {{
                image: url(icon:/primary/checkbox_checked.svg);
            }}
            QTreeWidget#systemsTree::indicator:unchecked {{
                image: url(icon:/primary/checkbox_unchecked.svg);
            }}
            QTreeWidget#systemsTree::indicator:indeterminate {{
                image: url(icon:/primary/checkbox_indeterminate.svg);
            }}
            /* Boutons d'icône (vues, filtres) - bordure uniforme */
            QPushButton[iconOnly="true"] {{
                border: 1px solid {BORDER};
                background: transparent;
            }}
            QPushButton[iconOnly="true"]:hover {{
                border: 1px solid {ACCENT};
                background: {ACCENT};
            }}
            QPushButton#iconBtn {{
                background: transparent;
                border: 1px solid {BORDER};
                color: {FG};
                padding: 2px;
                min-width: 32px;
                max-width: 32px;
                min-height: 26px;
                max-height: 26px;
            }}
            QPushButton#iconBtn:hover, QPushButton#iconBtn:checked, QPushButton#iconBtn[stateActive="true"] {{
                background: {ACCENT};
                border: 1px solid {ACCENT};
                color: white;
            }}
            QPushButton#iconBtn:checked:disabled {{
                background: transparent;
                border: 1px solid {BORDER};
            }}
            """
        )


    def _create_menu(self, title: str):
        return QMenu(title, self)

    def apply_view_projection(self, mode: str, save: bool = True):
        normalized = str(mode or DEFAULT_VIEW_PROJECTION).strip().lower()
        if normalized not in ("perspective", "orthogonal"):
            normalized = DEFAULT_VIEW_PROJECTION
        self.view_projection_mode = normalized
        if self.viewer is not None:
            self.viewer.set_projection_mode(normalized)
        if self.act_view_projection_perspective is not None:
            self.act_view_projection_perspective.setChecked(normalized == "perspective")
        if self.act_view_projection_orthogonal is not None:
            self.act_view_projection_orthogonal.setChecked(normalized == "orthogonal")
        if save and not self._suspend_config_save:
            self.save_config()

    def apply_minimap_corner(self, corner: str, save: bool = True):
        normalized = corner if corner in ("bottom_left", "bottom_right") else "bottom_left"
        if self.viewer is not None:
            self.viewer.set_minimap_corner(normalized)
        if self.act_minimap_bottom_left is not None:
            self.act_minimap_bottom_left.setChecked(normalized == "bottom_left")
        if self.act_minimap_bottom_right is not None:
            self.act_minimap_bottom_right.setChecked(normalized == "bottom_right")
        if save and not self._suspend_config_save:
            self.save_config()

    def apply_minimap_size(self, size: str, save: bool = True):
        normalized = size if size in ("large", "small") else "large"
        if self.viewer is not None:
            self.viewer.set_minimap_size(normalized)
        if self.act_minimap_size_large is not None:
            self.act_minimap_size_large.setChecked(normalized == "large")
        if self.act_minimap_size_small is not None:
            self.act_minimap_size_small.setChecked(normalized == "small")
        if save and not self._suspend_config_save:
            self.save_config()

    # (attribut, cle de langue, methode) des reglages qui ouvrent un dialogue
    _SETTINGS_DIALOG_ACTIONS = (
        ("act_line_widths", "menu_styles", "open_settings_dialog"),
        ("act_png_export", "menu_png_export", "open_png_export_dialog"),
        ("act_html_export", "menu_html_export", "open_html_export_dialog"),
        ("act_units", "menu_units", "open_units_dialog"),
        ("act_calc_ef", "menu_calc_ef", "open_calc_ef_dialog"),
        ("act_scene_light", "menu_scene_light", "open_scene_light_dialog"),
        ("act_clip_margin", "menu_clip_box", "open_clip_margin_dialog"),
        ("act_grid", "menu_grid", "open_grid_dialog"),
        ("act_api_server", "menu_api_server", "open_configuration_dialog"),
        ("act_api_url", "menu_api_url", "open_api_url_dialog"),
    )

    def _make_radios(self, items):
        """Groupe exclusif d'actions cochables ; `items` = (libelle, methode, valeur), appelee seulement quand l'action est cochee."""
        group = QActionGroup(self)
        group.setExclusive(True)
        actions = []
        for label, method, value in items:
            act = QAction(label, self, checkable=True)
            act.triggered.connect(lambda checked, m=method, v=value: checked and m(v))
            group.addAction(act)
            actions.append(act)
        return actions

    def _build_settings_actions(self):
        # Actions de l'ancien menu Parametres ; affichees dans le ruban (onglet Parametres)
        for attr, key, method in self._SETTINGS_DIALOG_ACTIONS:
            act = QAction(tr_ui(key), self)
            act.triggered.connect(getattr(self, method))
            setattr(self, attr, act)

        self.act_theme_dark, self.act_theme_light = self._make_radios([
            (tr_ui("theme_dark"), self.apply_theme, "dark"),
            (tr_ui("theme_light"), self.apply_theme, "light"),
        ])
        self.act_languages = self._make_radios([(label, self.apply_language, code) for code, (label, _m) in LANGUAGES.items()])
        for act, code in zip(self.act_languages, LANGUAGES):
            act.setChecked(code == get_language())
        self.act_view_projection_perspective, self.act_view_projection_orthogonal = self._make_radios([
            (tr_ui("view_projection_perspective"), self.apply_view_projection, "perspective"),
            (tr_ui("view_projection_orthogonal"), self.apply_view_projection, "orthogonal"),
        ])
        self.act_minimap_bottom_left, self.act_minimap_bottom_right = self._make_radios([
            (tr_ui("minimap_position_bottom_left"), self.apply_minimap_corner, "bottom_left"),
            (tr_ui("minimap_position_bottom_right"), self.apply_minimap_corner, "bottom_right"),
        ])
        self.act_minimap_bottom_left.setChecked(True)
        self.act_minimap_size_large, self.act_minimap_size_small = self._make_radios([
            (tr_ui("minimap_size_large"), self.apply_minimap_size, "large"),
            (tr_ui("minimap_size_small"), self.apply_minimap_size, "small"),
        ])
        self.act_minimap_size_large.setChecked(True)

    def _build_menu(self):
        self.menuBar().hide()  # plus de menu : tout est dans le ruban
        self.apply_view_projection(self.view_projection_mode, save=False)

    def _create_main_layout(self):
        central = QWidget()
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(8, 6, 8, 6)
        root.setSpacing(4)

        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.setHandleWidth(6)
        main_splitter.setChildrenCollapsible(False)
        root.addWidget(main_splitter, 1)
        self._root_layout = root
        return main_splitter

    def _build_project_card(self, left_layout):
        self.host_edit = QLineEdit(self.api_host)
        self.host_edit.setVisible(False)

        self.api_on_btn = QPushButton()
        self.api_on_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.api_on_btn, "api_on", tr_ui("start_api"))
        self.api_on_btn.clicked.connect(self.start_api_server)

        self.api_off_btn = QPushButton()
        self.api_off_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.api_off_btn, "api_off", tr_ui("stop_api"))
        self.api_off_btn.clicked.connect(lambda: self.stop_api_server())

        self.api_restart_btn = QPushButton()
        self.api_restart_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.api_restart_btn, "api_restart", tr_ui("restart_api"))
        self.api_restart_btn.clicked.connect(self._restart_api_server)

        # Chemin du fichier (champ cache, rempli par Parcourir) ; API, Parcourir et Charger sont dans le ruban
        self.fto_edit = QLineEdit()
        self.fto_edit.setPlaceholderText(tr_ui("project_file"))

        self.browse_fto_btn = QPushButton()
        self.browse_fto_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.browse_fto_btn, "parcourir", tr_ui("browse"))
        self.browse_fto_btn.clicked.connect(self.browse_fto)

        self.load_btn = QPushButton()
        self.load_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.load_btn, "charger_modele", tr_ui("load_model"))
        self.load_btn.clicked.connect(self.load_model)

        self.fto_edit.setParent(self)
        self.fto_edit.hide()
        self.fto_edit.textChanged.connect(self._update_load_btn_state)
        self._update_load_btn_state()

    def _update_window_title(self):
        title = f"{tr_ui('app_title')} - v{APP_VERSION}"
        name = os.path.basename(self.fto_edit.text().strip().replace("\\", "/"))
        if self.current_model_data is not None and name:
            title += f" ({name})"
        self.setWindowTitle(title)

    def _update_load_btn_state(self):
        if self.load_btn is not None and self.fto_edit is not None:
            api_running = bool(self.api_server_process and self.api_server_process.poll() is None)
            self.load_btn.setEnabled(api_running and bool(self.fto_edit.text().strip()))

    def _build_ribbon(self):
        # Les boutons existants restent la source de verite (caches) ; le ruban QML les pilote.
        r = lambda key: tr_ui(key)
        mc = self.model_check
        self.model_check.build_actions()
        self._build_settings_actions()
        self.act_close = QAction(tr_ui("menu_close"), self)
        self.act_close.triggered.connect(self.close_current_project)
        self.act_export_ifc = QAction(tr_ui("menu_export_ifc"), self)
        self.act_export_ifc.triggered.connect(self.export_ifc_from_viewer)
        self.act_export_html = QAction(tr_ui("menu_export_html"), self)
        self.act_export_html.triggered.connect(self.export_html_from_viewer)
        # raccourcis de l'ancien menu Fichier
        QShortcut(QKeySequence("Ctrl+O"), self, self.browse_fto)
        QShortcut(QKeySequence("Ctrl+Q"), self, self.close)
        self.act_help_controls = QAction(tr_ui("menu_controls"), self)
        self.act_help_controls.setShortcut("F1")
        self.act_help_controls.setToolTip(f'{tr_ui("menu_controls")} (F1)')
        self.act_help_controls.triggered.connect(self.open_controls_dialog)
        self.addAction(self.act_help_controls)  # garde le raccourci F1 actif sans menu
        self.act_help_update = QAction(tr_ui("menu_check_update"), self)
        self.act_help_update.triggered.connect(self.check_for_update_manual)
        self.act_help_about = QAction(tr_ui("menu_about"), self)
        self.act_help_about.triggered.connect(self.open_about_dialog)
        self._refresh_action_icons()
        spec = [
            (r("ribbon_tab_home"), [
                ("API", [
                    (r("ribbon_api_start"), self.api_on_btn),
                    (r("ribbon_api_stop"), self.api_off_btn),
                    (r("ribbon_api_restart"), self.api_restart_btn),
                ]),
                (r("menu_file"), [
                    (r("ribbon_browse"), self.browse_fto_btn),
                    (r("load_model"), self.load_btn),
                    (r("menu_close"), self.act_close),
                ]),
                (r("ribbon_group_export"), [
                    (r("ribbon_ifc"), self.act_export_ifc),
                    (r("ribbon_html"), self.act_export_html),
                ]),
            ]),
            (r("ribbon_tab_view"), [
                (r("ribbon_group_zoom"), [
                    (r("ribbon_fit"), self.fit_btn),
                    (r("ribbon_window"), self.zoom_window_btn),
                ]),
                (r("ribbon_group_views"), [
                    (r("ribbon_front"), self.view_front_btn),
                    (r("ribbon_left"), self.view_left_btn),
                    (r("ribbon_top"), self.view_top_btn),
                    (r("ribbon_iso"), self.view_iso_btn),
                    (r("ribbon_flight"), self.flight_btn),
                ]),
                (r("ribbon_group_transparency"), [
                    (r("transparency"), self.transparency_slider),
                    (r("transparency_profiles"), self.profiles_transparency_slider),
                ]),
            ]),
            (r("ribbon_tab_selection"), [
                (r("ribbon_group_filter"), [
                    (r("ribbon_filter"), self.filter_btn),
                    (r("ribbon_clear_filter"), self.clear_filter_btn),
                ]),
                (r("ribbon_group_select"), [
                    (r("ribbon_isolate"), self.isolate_btn),
                    (r("ribbon_invert"), self.invert_btn),
                    (r("ribbon_window"), self.window_select_btn),
                ]),
            ]),
            (r("ribbon_tab_tools"), [
                (r("ribbon_group_display"), [
                    (r("ribbon_clip"), self.clip_btn),
                    (r("ribbon_frame"), self.frame_btn),
                    (r("ribbon_minimap"), self.minimap_btn),
                    (r("ribbon_light"), self.scene_light_btn),
                    (r("ribbon_camera"), self.camera_btn),
                ]),
                (r("ribbon_group_cad"), [
                    (r("ribbon_distance"), self.measure_distance_btn),
                    (r("ribbon_angle"), self.measure_angle_btn),
                ]),
                (r("ribbon_group_calc"), [
                    (r("ribbon_calc"), self.calc_btn),
                ]),
            ]),
            (r("ribbon_tab_check"), [
                (r("ribbon_group_detection"), [
                    (r("mc_action_run"), mc.act_run),
                    (r("mc_ribbon_report"), mc.act_report),
                    (r("mc_ribbon_clear"), mc.act_clear),
                    (r("mc_ribbon_settings"), mc.act_settings),
                ]),
                (r("ribbon_group_display"), [
                    (r("mc_ribbon_toggle"), mc.act_toggle, "check"),
                ]),
            ]),
            (r("menu_settings"), [
                (r("ribbon_group_interface"), [
                    (r("menu_styles"), self.act_line_widths),
                    (r("menu_units"), self.act_units),
                    ("", [(r("theme_light"), self.act_theme_light), (r("theme_dark"), self.act_theme_dark)], "radios"),
                    ("", [(label, act) for act, (label, _m) in zip(self.act_languages, LANGUAGES.values())], "radios"),
                ]),
                (r("menu_view3d"), [
                    ("", [(r("view_projection_perspective"), self.act_view_projection_perspective),
                          (r("view_projection_orthogonal"), self.act_view_projection_orthogonal)], "radios"),
                    (r("ribbon_lighting"), self.act_scene_light),
                    (r("menu_clip_box"), self.act_clip_margin),
                    (r("menu_grid"), self.act_grid),
                ]),
                (r("menu_minimap"), [
                    ("", [(r("minimap_position_bottom_left"), self.act_minimap_bottom_left),
                          (r("minimap_position_bottom_right"), self.act_minimap_bottom_right)], "radios"),
                    ("", [(r("minimap_size_large"), self.act_minimap_size_large),
                          (r("minimap_size_small"), self.act_minimap_size_small)], "radios"),
                ]),
                (r("ribbon_group_export_calc"), [
                    (r("menu_png_export"), self.act_png_export),
                    (r("menu_html_export"), self.act_html_export),
                    (r("menu_calc_ef"), self.act_calc_ef),
                ]),
                (r("menu_configuration"), [
                    (r("ribbon_api_server"), self.act_api_server),
                    (r("ribbon_api_url"), self.act_api_url),
                ]),
            ]),
            (r("menu_help"), [
                (r("menu_help"), [
                    (r("menu_controls"), self.act_help_controls),
                    (r("menu_check_update"), self.act_help_update),
                    (r("menu_about"), self.act_help_about),
                ]),
            ]),
        ]
        for _t, groups in spec:
            for _g, items in groups:
                for item in items:
                    if isinstance(item[1], QWidget):
                        item[1].setParent(self)
                        item[1].hide()
        for lbl in (self.transparency_value_label, self.profiles_transparency_value_label):
            lbl.setParent(self)
            lbl.hide()
        self.ribbon = make_ribbon(spec, self._ribbon_colors(), self)
        self._root_layout.insertWidget(0, self.ribbon)
        self._refresh_ribbon_theme()

    def _file_svg_icon(self, name: str) -> QIcon:
        import base64
        data = base64.b64decode("".join(self._SVG_VECTOR_DATA[name]))
        if self.theme_name == "dark":
            data = data.replace(b"#000000", b"#ffffff")
        pm = QPixmap(64, 64)
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        QSvgRenderer(data).render(painter)
        painter.end()
        return QIcon(pm)

    def _refresh_action_icons(self):
        mc = self.model_check
        if getattr(self, "act_scene_light", None) is not None:
            self.act_scene_light.setIcon(self._make_view_icon("light_bulb"))
        for act, name in ((mc.act_run, "model_check_run"), (mc.act_report, "model_check_report"),
                          (mc.act_clear, "model_check_clear"), (mc.act_settings, "model_check_settings"),
                          (getattr(self, "browse_fto_btn", None), "file_open"),
                          (getattr(self, "act_close", None), "file_close"),
                          (getattr(self, "act_line_widths", None), "settings_styles"),
                          (getattr(self, "act_units", None), "settings_units"),
                          (getattr(self, "act_png_export", None), "settings_png"),
                          (getattr(self, "act_html_export", None), "export_html"),
                          (getattr(self, "act_calc_ef", None), "settings_calc_ef"),
                          (getattr(self, "act_clip_margin", None), "settings_clip_margin"),
                          (getattr(self, "act_grid", None), "settings_grid"),
                          (getattr(self, "act_api_server", None), "settings_api_server"),
                          (getattr(self, "act_api_url", None), "settings_api_url"),
                          (getattr(self, "act_export_ifc", None), "export_ifc"),
                          (getattr(self, "act_export_html", None), "export_html"),
                          (getattr(self, "act_help_controls", None), "help_controls"),
                          (getattr(self, "act_help_update", None), "help_update"),
                          (getattr(self, "act_help_about", None), "help_about")):
            if act is not None:
                act.setIcon(self._file_svg_icon(name))

    def _ribbon_colors(self):
        panel = "#dde4ee" if self.theme_name == "light" else PANEL
        return (panel, FG, FG_DIM, ACCENT, BORDER)

    def _refresh_ribbon_theme(self):
        ribbon = getattr(self, "ribbon", None)
        if ribbon is None:
            return
        ribbon.setClearColor(self.palette().window().color())
        ribbon.bridge.set_colors(*self._ribbon_colors())

    def _build_actions_card(self, left_layout):
        action_card = Card(tr_ui("actions"))

        self.fit_btn = QPushButton()
        self.fit_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.fit_btn, "zoom_etendu", tr_ui("tooltip_fit_view"))
        self.fit_btn.clicked.connect(self.viewer_fit_proxy)

        self.zoom_window_btn = QPushButton()
        self.zoom_window_btn.setCheckable(True)
        self.zoom_window_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.zoom_window_btn, "zoom_fenetre", tr_ui("tooltip_zoom_window"))
        self.zoom_window_btn.toggled.connect(self.on_zoom_window_toggled)

        sc_zoom_win = QShortcut(QKeySequence("Alt+W"), self)
        sc_zoom_win.setContext(Qt.ApplicationShortcut)
        sc_zoom_win.activated.connect(self.zoom_window_btn.toggle)
        self.shortcut_zoom_window = sc_zoom_win

        views_row = QHBoxLayout()
        views_row.setContentsMargins(0, 0, 0, 0)
        views_row.setSpacing(3)
        views_row.addStretch(1)

        self.view_front_btn = QPushButton()
        self.view_front_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.view_front_btn, "front_back", tr_ui("tooltip_view_front_back"))
        self.view_front_btn.clicked.connect(self.viewer_front_back_proxy)

        self.view_left_btn = QPushButton()
        self.view_left_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.view_left_btn, "left_right", tr_ui("tooltip_view_left_right"))
        self.view_left_btn.clicked.connect(self.viewer_left_right_proxy)

        self.view_top_btn = QPushButton()
        self.view_top_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.view_top_btn, "top_bottom", tr_ui("tooltip_view_top_bottom"))
        self.view_top_btn.clicked.connect(self.viewer_top_bottom_proxy)

        self.view_iso_btn = QPushButton()
        self.view_iso_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.view_iso_btn, "iso", tr_ui("tooltip_view_iso"))
        self.view_iso_btn.clicked.connect(self.viewer_iso_proxy)

        self.flight_btn = QPushButton()
        self.flight_btn.setCheckable(True)
        self.flight_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.flight_btn, "flight_mode", tr_ui("tooltip_flight_mode"))
        self.flight_btn.toggled.connect(self.on_flight_toggled)

        self._install_view_shortcuts()

        for btn in (self.view_front_btn, self.view_left_btn, self.view_top_btn, self.view_iso_btn, self.flight_btn):
            views_row.addWidget(btn)
        views_row.addStretch(1)

        self.filter_btn = QPushButton()
        self.filter_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.filter_btn, "filter", tr_ui("tooltip_filter"))
        self.filter_btn.clicked.connect(self.open_filter_dialog)

        self.clear_filter_btn = QPushButton()
        self.clear_filter_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.clear_filter_btn, "filter_clear", tr_ui("tooltip_clear_filter"))
        self.clear_filter_btn.clicked.connect(self.clear_structural_filters)

        self.isolate_btn = QPushButton()
        self.isolate_btn.setCheckable(True)
        self.isolate_btn.setProperty("iconOnly", True)
        self.isolate_btn.setText("")
        self.isolate_btn.setToolTip(tr_ui("tooltip_isolate"))
        self.isolate_btn.setMinimumWidth(36)
        self.isolate_btn.setMaximumWidth(36)
        self.isolate_btn.clicked.connect(self.toggle_isolation)
        self._apply_isolate_button_icon(False)

        self.camera_btn = QPushButton()
        self.camera_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.camera_btn, "camera", tr_ui("tooltip_screenshot"))
        self.camera_btn.clicked.connect(self.save_vtk_screenshot)

        self.invert_btn = QPushButton()
        self.invert_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.invert_btn, "inverse", tr_ui("tooltip_invert_selection"))
        self.invert_btn.clicked.connect(self.on_invert_selection)

        self.scene_light_btn = QPushButton()
        self.scene_light_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.scene_light_btn, "light_bulb", tr_ui("tooltip_scene_light"))
        self.scene_light_btn.clicked.connect(self.open_scene_light_dialog)

        filter_row = QHBoxLayout()
        filter_row.setContentsMargins(0, 0, 0, 0)
        filter_row.setSpacing(3)
        filter_row.addStretch(1)
        filter_row.addWidget(self.filter_btn)
        filter_row.addWidget(self.clear_filter_btn)
        filter_row.addWidget(self.isolate_btn)
        filter_row.addWidget(self.invert_btn)
        filter_row.addWidget(self.scene_light_btn)
        filter_row.addStretch(1)

        self.calc_btn = QPushButton()
        self.calc_btn.setProperty("iconOnly", True)
        self._calc_btn_opacity_effect = QGraphicsOpacityEffect(self.calc_btn)
        self._calc_btn_opacity_effect.setEnabled(False)
        self.calc_btn.setGraphicsEffect(self._calc_btn_opacity_effect)
        self._calc_done = False
        self._setup_view_button(self.calc_btn, "calculer", tr_ui("calc_ef_button"))
        self.calc_btn.clicked.connect(self.launch_analysis_from_viewer)

        self.window_select_btn = QPushButton()
        self.window_select_btn.setCheckable(True)
        self.window_select_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.window_select_btn, "window_select", tr_ui("tooltip_window_select"))
        self.window_select_btn.toggled.connect(self.on_window_select_toggled)

        sc_win = QShortcut(QKeySequence("Alt+S"), self)
        sc_win.setContext(Qt.ApplicationShortcut)
        sc_win.activated.connect(self.window_select_btn.toggle)
        self.shortcut_window_select = sc_win

        self.minimap_btn = QPushButton()
        self.minimap_btn.setCheckable(True)
        self.minimap_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.minimap_btn, "map", tr_ui("tooltip_minimap"))
        self.minimap_btn.toggled.connect(self.on_minimap_toggled)

        self.clip_btn = QPushButton()
        self.clip_btn.setCheckable(True)
        self.clip_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.clip_btn, "coupe", tr_ui("tooltip_clip_box"))
        self.clip_btn.toggled.connect(self.on_clip_toggled)

        self.frame_btn = QPushButton()
        self.frame_btn.setCheckable(True)
        self.frame_btn.setChecked(True)
        self.frame_btn.setEnabled(False)
        self.frame_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.frame_btn, "frame_tool", tr_ui("tooltip_clip_frame"))
        self.frame_btn.toggled.connect(self.on_clip_frame_toggled)

        self.measure_distance_btn = QPushButton()
        self.measure_distance_btn.setCheckable(True)
        self.measure_distance_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.measure_distance_btn, "measure_distance", tr_ui("tooltip_measure_distance"))
        self.measure_distance_btn.toggled.connect(lambda checked: self.on_measure_toggled("distance", checked))

        self.measure_angle_btn = QPushButton()
        self.measure_angle_btn.setCheckable(True)
        self.measure_angle_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.measure_angle_btn, "measure_angle", tr_ui("tooltip_measure_angle"))
        self.measure_angle_btn.toggled.connect(lambda checked: self.on_measure_toggled("angle", checked))

        sc_clip = QShortcut(QKeySequence("Alt+C"), self)
        sc_clip.setContext(Qt.ApplicationShortcut)
        sc_clip.activated.connect(self.clip_btn.toggle)
        self.shortcut_clip_box = sc_clip

        clip_row = QHBoxLayout()
        clip_row.setContentsMargins(0, 0, 0, 0)
        clip_row.setSpacing(3)
        clip_row.addStretch(1)
        clip_row.addWidget(self.clip_btn)
        clip_row.addWidget(self.frame_btn)
        clip_row.addWidget(self.camera_btn)
        clip_row.addStretch(1)

        fit_row = QHBoxLayout()
        fit_row.setContentsMargins(0, 0, 0, 0)
        fit_row.setSpacing(3)
        fit_row.addStretch(1)
        fit_row.addWidget(self.fit_btn)
        fit_row.addWidget(self.zoom_window_btn)
        fit_row.addWidget(self.window_select_btn)
        fit_row.addWidget(self.minimap_btn)
        fit_row.addWidget(self.calc_btn)
        fit_row.addStretch(1)

        transparency_row = QHBoxLayout()
        transparency_row.setContentsMargins(0, 0, 0, 0)
        transparency_row.setSpacing(4)

        self.transparency_slider = QSlider(Qt.Horizontal)
        self.transparency_slider.setRange(0, 100)
        self.transparency_slider.setValue(INITIAL_TRANSPARENCY_PERCENT)
        self.transparency_slider.setSingleStep(5)
        self.transparency_slider.setPageStep(10)
        self.transparency_slider.valueChanged.connect(self.on_transparency_changed)

        self.transparency_value_label = QLabel(
            tr_ui("transparency_value", value=INITIAL_TRANSPARENCY_PERCENT)
        )
        self.transparency_value_label.setStyleSheet(f"color:{FG_DIM}; min-width:48px;")

        transparency_row.addWidget(self.transparency_slider, 1)
        transparency_row.addWidget(self.transparency_value_label)

        profiles_transparency_row = QHBoxLayout()
        profiles_transparency_row.setContentsMargins(0, 0, 0, 0)
        profiles_transparency_row.setSpacing(4)

        self.profiles_transparency_slider = QSlider(Qt.Horizontal)
        self.profiles_transparency_slider.setRange(0, 100)
        self.profiles_transparency_slider.setValue(INITIAL_PROFILES_TRANSPARENCY_PERCENT)
        self.profiles_transparency_slider.setSingleStep(5)
        self.profiles_transparency_slider.setPageStep(10)
        self.profiles_transparency_slider.valueChanged.connect(self.on_profiles_transparency_changed)

        self.profiles_transparency_value_label = QLabel(
            tr_ui("transparency_value", value=INITIAL_PROFILES_TRANSPARENCY_PERCENT)
        )
        self.profiles_transparency_value_label.setStyleSheet(f"color:{FG_DIM}; min-width:48px;")

        profiles_transparency_row.addWidget(self.profiles_transparency_slider, 1)
        profiles_transparency_row.addWidget(self.profiles_transparency_value_label)

        self._build_ribbon()

        display_title = QLabel(tr_ui("display"))
        display_title.setStyleSheet(f"color:{FG_DIM}; font-weight:bold;")
        action_card.layout.addWidget(display_title)

        action_card.layout.addWidget(QLabel(tr_ui("display_mode")))
        self.cmb_display_mode = QComboBox()
        self.cmb_display_mode.setView(QListView())
        self.cmb_display_mode.addItem(tr_ui("display_wireframe"), "wireframe")
        self.cmb_display_mode.addItem(tr_ui("display_hidden_faces"), "hidden_faces")
        self.cmb_display_mode.addItem(tr_ui("display_wire_hidden"), "wire_hidden")
        self.cmb_display_mode.addItem(tr_ui("display_full"), "full")
        self.cmb_display_mode.addItem(tr_ui("display_profiles_hidden"), "profiles_hidden")
        self.cmb_display_mode.addItem(tr_ui("display_profiles_full"), "profiles_full")
        self.cmb_display_mode.addItem(tr_ui("display_profiles_wire"), "profiles_wire")
        self.cmb_display_mode.setCurrentIndex(self.cmb_display_mode.findData("profiles_hidden"))
        self.cmb_display_mode.currentIndexChanged.connect(self.on_display_mode_changed)
        action_card.layout.addWidget(self.cmb_display_mode)

        self.chk_lines = QCheckBox(tr_ui("show_lines"))
        self.chk_lines.setChecked(True)
        self.chk_lines.toggled.connect(self.on_toggle_lines)
        action_card.layout.addWidget(self.chk_lines)

        self.chk_planars = QCheckBox(tr_ui("show_planars"))
        self.chk_planars.setChecked(True)
        self.chk_planars.toggled.connect(self.on_toggle_planars)
        action_card.layout.addWidget(self.chk_planars)

        self.chk_load_areas = QCheckBox(tr_ui("show_load_areas"))
        self.chk_load_areas.setChecked(True)
        self.chk_load_areas.toggled.connect(self.on_toggle_load_areas)
        action_card.layout.addWidget(self.chk_load_areas)

        self.chk_support_punctual = QCheckBox(tr_ui("show_support_punctual"))
        self.chk_support_punctual.setChecked(True)
        self.chk_support_punctual.toggled.connect(self.on_toggle_support_punctual)
        action_card.layout.addWidget(self.chk_support_punctual)

        self.chk_support_linear = QCheckBox(tr_ui("show_support_linear"))
        self.chk_support_linear.setChecked(True)
        self.chk_support_linear.toggled.connect(self.on_toggle_support_linear)
        action_card.layout.addWidget(self.chk_support_linear)

        self.chk_support_planar = QCheckBox(tr_ui("show_support_planar"))
        self.chk_support_planar.setChecked(True)
        self.chk_support_planar.toggled.connect(self.on_toggle_support_planar)
        action_card.layout.addWidget(self.chk_support_planar)

        self.chk_marker = QCheckBox(tr_ui("show_marker"))
        self.chk_marker.setChecked(True)
        self.chk_marker.toggled.connect(self.on_toggle_marker)
        action_card.layout.addWidget(self.chk_marker)

        self.chk_grid = QCheckBox(tr_ui("show_grid"))
        self.chk_grid.setChecked(True)
        self.chk_grid.toggled.connect(self.on_toggle_grid)
        action_card.layout.addWidget(self.chk_grid)

        self.chk_mesh = QCheckBox(tr_ui("show_mesh"))
        self.chk_mesh.setChecked(False)
        self.chk_mesh.setEnabled(False)
        self.chk_mesh.toggled.connect(self.on_toggle_mesh)
        action_card.layout.addWidget(self.chk_mesh)

        self.chk_punctual_loads = QCheckBox(tr_ui("show_punctual_loads"))
        self.chk_punctual_loads.setChecked(False)
        self.chk_punctual_loads.setEnabled(False)
        self.chk_punctual_loads.toggled.connect(partial(self._toggle_loads, "punctual"))
        action_card.layout.addWidget(self.chk_punctual_loads)

        self.chk_linear_loads = QCheckBox(tr_ui("show_linear_loads"))
        self.chk_linear_loads.setChecked(False)
        self.chk_linear_loads.setEnabled(False)
        self.chk_linear_loads.toggled.connect(partial(self._toggle_loads, "linear"))
        action_card.layout.addWidget(self.chk_linear_loads)

        self.chk_planar_loads = QCheckBox(tr_ui("show_planar_loads"))
        self.chk_planar_loads.setChecked(False)
        self.chk_planar_loads.setEnabled(False)
        self.chk_planar_loads.toggled.connect(partial(self._toggle_loads, "planar"))
        action_card.layout.addWidget(self.chk_planar_loads)

        self.chk_color_by_section = QCheckBox(tr_ui("color_by_section"))
        self.chk_color_by_section.setChecked(True)
        self.chk_color_by_section.toggled.connect(self.on_toggle_color_by_section)
        action_card.layout.addWidget(self.chk_color_by_section)

        self.chk_planar_thickness = QCheckBox(tr_ui("planar_thickness"))
        self.chk_planar_thickness.setChecked(True)
        self.chk_planar_thickness.setEnabled(False)
        self.chk_planar_thickness.toggled.connect(self.on_toggle_planar_thickness)
        action_card.layout.addWidget(self.chk_planar_thickness)

        left_layout.addWidget(action_card)
        left_layout.addStretch(1)

    def _build_left_panel(self, main_splitter):
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(4)
        self._build_project_card(left_layout)
        self._build_actions_card(left_layout)
        main_splitter.addWidget(left)
        return left

    def _build_viewer_panel(self, right_splitter):
        viewer_card = Card(tr_ui("view3d"), use_shadow=False)
        self.viewer = VTKViewerWidget()
        self.viewer.selectionChanged.connect(self.on_viewer_selection_changed)
        self.viewer.windowSelectModeChanged.connect(self._sync_window_select_button)
        self.viewer.windowSelectionDone.connect(self._log_selection_summary)
        self.viewer.zoomWindowModeChanged.connect(self._sync_zoom_window_button)
        self.viewer.measureModeChanged.connect(self._sync_measure_buttons)
        self.viewer.flightModeChanged.connect(self._sync_flight_button)
        self.viewer.contextMenuRequested.connect(self.show_viewer_context_menu)
        self.viewer.flightModeChanged.connect(self._on_flight_mode_shortcut_guard)
        self.viewer.clipBoxChanged.connect(self._sync_clip_button)
        self._update_display_checkboxes()
        viewer_card.layout.addWidget(self.viewer, 1)
        right_splitter.addWidget(viewer_card)
        return viewer_card

    def _build_log_tab(self):
        log_tab = QWidget()
        log_tab_layout = QVBoxLayout(log_tab)
        log_tab_layout.setContentsMargins(6, 6, 6, 6)
        log_tab_layout.setSpacing(4)

        log_header = QHBoxLayout()
        log_header.setContentsMargins(0, 0, 0, 0)
        log_header.setSpacing(4)

        log_title = QLabel(tr_ui("journal"))
        log_title.setObjectName("cardTitle")

        self.clear_log_btn = QPushButton()
        self.clear_log_btn.setObjectName("clearLogBtn")
        self.clear_log_btn.setProperty("iconOnly", True)
        self._setup_view_button(self.clear_log_btn, "effacer", tr_ui("tooltip_clear_log"))
        self.clear_log_btn.clicked.connect(self.clear_log)

        log_header.addWidget(log_title)
        log_header.addStretch(1)
        log_header.addWidget(self.clear_log_btn)

        self.log_edit = QTextEdit()
        self.log_edit.setReadOnly(True)
        self.log_edit.setMinimumWidth(320)

        self.load_progress_container = QWidget()
        progress_layout = QVBoxLayout(self.load_progress_container)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        progress_layout.setSpacing(2)

        self.load_progress_label = QLabel(tr_ui("progress_loading_pending"))
        self.load_progress_label.setStyleSheet(f"color:{FG_DIM};")

        self.load_progress_bar = QProgressBar()
        self.load_progress_bar.setRange(0, 100)
        self.load_progress_bar.setValue(0)
        self.load_progress_bar.setFormat("0 %")
        self.load_progress_bar.setTextVisible(True)

        progress_layout.addWidget(self.load_progress_label)
        progress_layout.addWidget(self.load_progress_bar)
        self.load_progress_container.setVisible(False)

        log_tab_layout.addLayout(log_header)
        log_tab_layout.addWidget(self.log_edit, 1)
        return log_tab

    def _build_systems_tab(self):
        systems_tab = QWidget()
        systems_layout = QVBoxLayout(systems_tab)
        systems_layout.setContentsMargins(6, 6, 6, 6)
        systems_layout.setSpacing(4)

        self.systems_tree = SystemsTree()
        self.systems_tree.setObjectName("systemsTree")
        self.systems_tree.setHeaderHidden(True)
        self.systems_tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.systems_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.systems_tree.customContextMenuRequested.connect(self._on_systems_tree_context_menu)
        # Une case cochee propage l'etat a tous les descendants : on regroupe les itemChanged
        self._systems_visibility_timer = QTimer(self)
        self._systems_visibility_timer.setSingleShot(True)
        self._systems_visibility_timer.timeout.connect(self._apply_systems_visibility)
        self.systems_tree.itemChanged.connect(lambda _item, column: column == 0 and self._systems_visibility_timer.start())
        systems_layout.addWidget(self.systems_tree, 1)

        self.systems_empty_label = QLabel(tr_ui("systems_empty"))
        self.systems_empty_label.setWordWrap(True)
        self.systems_empty_label.setStyleSheet(f"color:{FG_DIM};")
        systems_layout.addWidget(self.systems_empty_label)

        return systems_tab

    @staticmethod
    def _read_only_checkbox(text: str = ""):
        box = QCheckBox(text)
        box.setAttribute(Qt.WA_TransparentForMouseEvents)
        box.setFocusPolicy(Qt.NoFocus)
        return box

    def _build_status_tab(self):
        status_tab = QWidget()
        outer = QVBoxLayout(status_tab)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(4)

        def section_title(key):
            title = QLabel(tr_ui(key))
            title.setStyleSheet("font-weight:bold;")
            return title

        w = self.status_widgets
        w["api_version"] = QLabel()
        w["overall"] = QLabel()
        w["overall"].setWordWrap(True)
        w["model"] = self._read_only_checkbox(tr_ui("status_analysis_model"))
        w["mesh"] = QLabel()
        w["fem"] = self._read_only_checkbox(tr_ui("status_fem_done"))
        w["fem_cases"] = QLabel()
        w["families"] = {
            family: self._read_only_checkbox(tr_ui(f"status_family_{family.lower()}"))
            for family in ("Concrete", "Steel", "Timber", "Composite")
        }
        w["stages"] = self._read_only_checkbox(tr_ui("status_stages_present"))
        w["stages_done"] = self._read_only_checkbox(tr_ui("status_stages_all_calculated"))

        self.status_content = QWidget()
        content = QVBoxLayout(self.status_content)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(4)
        content.addWidget(section_title("status_section_api_version"))
        content.addWidget(w["api_version"])
        content.addSpacing(8)
        content.addWidget(section_title("status_section_global"))
        content.addWidget(w["overall"])
        content.addSpacing(8)
        content.addWidget(w["model"])
        content.addWidget(w["mesh"])
        content.addSpacing(8)
        content.addWidget(section_title("status_section_fem"))
        content.addWidget(w["fem"])
        content.addWidget(w["fem_cases"])
        content.addSpacing(8)
        content.addWidget(section_title("status_section_expertise"))
        for box in w["families"].values():
            content.addWidget(box)
        content.addWidget(w["stages"])
        content.addWidget(w["stages_done"])
        content.addStretch(1)
        self.status_content.setVisible(False)
        outer.addWidget(self.status_content, 1)

        self.status_empty_label = QLabel(tr_ui("status_empty"))
        self.status_empty_label.setWordWrap(True)
        self.status_empty_label.setStyleSheet(f"color:{FG_DIM};")
        outer.addWidget(self.status_empty_label)
        outer.addStretch(1)
        return status_tab

    @staticmethod
    def _status_text(prefix: str, value: str) -> str:
        text = tr_ui(f"{prefix}_{value}")
        return value if text == f"{prefix}_{value}" else text

    def _populate_status_tab(self, model_data: dict = None):
        if self.status_content is None:
            return
        status = (model_data or {}).get("analysis_status") or {}
        self.status_content.setVisible(bool(status))
        self.status_empty_label.setVisible(not status)
        if not status:
            self.status_empty_label.setText(tr_ui("status_unavailable" if model_data else "status_empty"))
            return
        w = self.status_widgets
        w["api_version"].setText(str((model_data or {}).get("api_version") or "?"))
        w["overall"].setText(self._status_text("status_overall", str(status.get("overallState", "?"))))
        w["model"].setChecked(bool(status.get("hasAnalysisModel")))
        w["mesh"].setText(tr_ui("status_mesh", state=self._status_text("status_mesh", str(status.get("meshState", "?")))))
        fem_done = bool(status.get("femIsCalculated"))
        w["fem"].setChecked(fem_done)
        w["fem_cases"].setVisible(fem_done)
        w["fem_cases"].setText(tr_ui("status_fem_cases", count=int(status.get("femCalculatedCasesCount") or 0)))
        calculated = {e.get("family"): bool(e.get("isCalculated")) for e in status.get("design") or []}
        for family, box in w["families"].items():
            box.setChecked(calculated.get(family, False))
        has_stages = bool(status.get("hasConstructionStages"))
        w["stages"].setChecked(has_stages)
        w["stages_done"].setVisible(has_stages)
        w["stages_done"].setChecked(bool(status.get("allStagesCalculated")))

    @staticmethod
    def _system_tree_label(node: dict) -> str:
        name = str(node.get("user_name") or "")
        user_id = node.get("user_id")
        label = f"{user_id} - {name}" if user_id not in (None, "") else name
        if node.get("is_level"):
            height = float(node.get("level_top") or 0) - float(node.get("level_bottom") or 0)
            label += f"  (h = {height:.2f} m)"
        return label

    # Ordre demande pour le tooltip : filaire, surfacique, appuis, parois (load_areas).
    _SYSTEMS_TOOLTIP_ROLE_ORDER = (
        "lines", "planars", "support_punctual", "support_linear", "support_planar", "load_areas",
    )

    def _system_tree_tooltip(self, direct_items: dict, nodes: dict, eid) -> str:
        system_eids = collect_system_descendant_eids(nodes, [eid])
        items = resolve_system_selection_items(direct_items, system_eids)
        counts = {}
        for it in items:
            role = it.get("role")
            counts[role] = counts.get(role, 0) + 1
        lines = [
            tr_ui(self._ROLE_COUNT_KEYS[role], count=counts[role])
            for role in self._SYSTEMS_TOOLTIP_ROLE_ORDER
            if counts.get(role)
        ]
        return "\n".join(lines)

    # Type de noeud de la branche Chargement ("loads_root", "family", "case") ; None = systeme de structure
    _LOAD_NODE_ROLE = Qt.UserRole + 1
    _LOAD_TOOLTIP_ROLE_ORDER = ("punctual_load", "linear_load", "planar_load", "imposed_displacement")

    def _load_tree_tooltip(self, model_data: dict, case_eids) -> str:
        case_eids = set(case_eids)
        counts = {
            f"{kind}_load": sum(1 for ld in model_data.get(f"{kind}_loads") or [] if ld.get("load_case_eid") in case_eids)
            for kind in ("punctual", "linear", "planar")
        }
        displacements = model_data.get("imposed_displacement_counts") or {}
        counts["imposed_displacement"] = sum(displacements.get(eid, 0) for eid in case_eids)
        return "\n".join(
            tr_ui(self._ROLE_COUNT_KEYS[role], count=counts[role])
            for role in self._LOAD_TOOLTIP_ROLE_ORDER
            if counts[role]
        )

    def _load_selection_items(self, case_eids) -> list:
        """Items {role, index} des charges des cas donnes (indices = listes de charges du modele)."""
        model_data = self.current_model_data or {}
        return [
            {"role": f"{kind}_load", "index": index}
            for kind in ("punctual", "linear", "planar")
            for index, ld in enumerate(model_data.get(f"{kind}_loads") or [])
            if ld.get("load_case_eid") in case_eids
        ]

    def _tree_selection_items(self, tree_items) -> list:
        """Elements de structure des systemes et charges des cas/familles choisis dans l'arbre."""
        model_data = self.current_model_data or {}
        system_eids, case_eids = set(), set()
        stack = list(tree_items)
        while stack:
            item = stack.pop()
            # Systeme ou cas decoche : ses elements sont masques, donc ni selection ni isolation
            if item.checkState(0) == Qt.Unchecked:
                continue
            kind = item.data(0, self._LOAD_NODE_ROLE)
            if kind is None:
                system_eids.add(item.data(0, Qt.UserRole))
            elif kind == "case":
                case_eids.add(item.data(0, Qt.UserRole))
            stack.extend(item.child(i) for i in range(item.childCount()))
        return (resolve_system_selection_items(model_data.get("system_direct_items") or {}, system_eids)
                + self._load_selection_items(case_eids))

    def _populate_systems_tab(self, model_data: dict = None):
        if self.systems_tree is None:
            return
        self.systems_tree.clear()
        self._systems_hidden_keys = set()
        self._hidden_load_cases = set()
        model_data = model_data or {}
        systems_tree = model_data.get("systems_tree") or {}
        nodes = systems_tree.get("nodes") or {}
        roots = systems_tree.get("roots") or []
        direct_items = model_data.get("system_direct_items") or {}
        load_tree = model_data.get("load_tree") or []
        self.systems_empty_label.setVisible(not roots and not load_tree)
        self.systems_tree.setVisible(bool(roots or load_tree))

        def new_item(label, eid, tooltip, kind=None):
            item = QTreeWidgetItem([label])
            item.setData(0, Qt.UserRole, eid)
            item.setData(0, self._LOAD_NODE_ROLE, kind)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            item.setCheckState(0, Qt.Checked)
            if tooltip:
                item.setToolTip(0, tooltip)
            return item

        def add_node(parent_item, eid):
            node = nodes.get(eid)
            if node is None:
                return
            item = new_item(self._system_tree_label(node), eid, self._system_tree_tooltip(direct_items, nodes, eid))
            if parent_item is None:
                self.systems_tree.addTopLevelItem(item)
                item.setExpanded(True)  # racine (ex. "Structure") toujours developpee au demarrage
            else:
                parent_item.addChild(item)
            for child_eid in sorted(node.get("children") or []):
                add_node(item, child_eid)

        for root_eid in roots:
            add_node(None, root_eid)

        if load_tree:
            all_cases = [case["eid"] for family in load_tree for case in family["cases"]]
            loads_root = new_item(tr_ui("loads_tree_root"), None, self._load_tree_tooltip(model_data, all_cases), "loads_root")
            self.systems_tree.addTopLevelItem(loads_root)
            for family in load_tree:
                case_eids = [case["eid"] for case in family["cases"]]
                family_item = new_item(family["name"], family["eid"], self._load_tree_tooltip(model_data, case_eids), "family")
                loads_root.addChild(family_item)
                for case in family["cases"]:
                    label = f"{case['user_id']} - {case['name']}" if case["user_id"] not in (None, "") else case["name"]
                    family_item.addChild(new_item(label, case["eid"], self._load_tree_tooltip(model_data, [case["eid"]]), "case"))
            loads_root.setExpanded(True)  # familles visibles, cas replies

    def _unchecked_system_eids(self) -> set:
        """Systemes de structure decoches dans l'arbre (les charges a part)."""
        unchecked = set()
        it = QTreeWidgetItemIterator(self.systems_tree)
        while it.value():
            item = it.value()
            if item.data(0, self._LOAD_NODE_ROLE) is None and item.checkState(0) == Qt.Unchecked:
                unchecked.add(item.data(0, Qt.UserRole))
            it += 1
        return unchecked

    def _apply_systems_visibility(self):
        """Masque dans la vue 3D les elements des systemes decoches, sauf ceux
        qui appartiennent aussi a un systeme coche (ou partiellement coche)."""
        if self.viewer is None:
            return
        shown, unchecked, hidden_cases = set(), set(), set()
        it = QTreeWidgetItemIterator(self.systems_tree)
        while it.value():
            item = it.value()
            kind = item.data(0, self._LOAD_NODE_ROLE)
            is_unchecked = item.checkState(0) == Qt.Unchecked
            if kind is None:
                (unchecked if is_unchecked else shown).add(item.data(0, Qt.UserRole))
            elif kind == "case" and is_unchecked:
                hidden_cases.add(item.data(0, Qt.UserRole))
            it += 1
        model_data = self.current_model_data or {}
        direct_items = model_data.get("system_direct_items") or {}
        visible = {(i["role"], i["index"]) for i in resolve_system_selection_items(direct_items, shown)}
        hidden = [i for i in resolve_system_selection_items(direct_items, unchecked) if (i["role"], i["index"]) not in visible]
        # Chaque reconstruction est couteuse : on ne reconstruit que la partie (structure / charges) modifiee
        hidden_keys = {(i["role"], i["index"]) for i in hidden}
        if hidden_keys != self._systems_hidden_keys:
            self._systems_hidden_keys = hidden_keys
            self.viewer.set_hidden_items(hidden, rebuild_profiles=False)
            self._refresh_mesh_display()
            self._refresh_profiles_if_needed()
        if hidden_cases != self._hidden_load_cases:
            self._hidden_load_cases = hidden_cases
            all_cases = {
                ld.get("load_case_eid")
                for kind in ("punctual", "linear", "planar")
                for ld in model_data.get(f"{kind}_loads") or []
            }
            visible_cases = (all_cases - hidden_cases) if hidden_cases else None
            for kind in ("punctual", "linear", "planar"):
                setattr(self.viewer, f"_{kind}_load_case_filter", visible_cases)
            self._mark_loads_dirty("punctual", "linear", "planar")

    @staticmethod
    def _set_branch_expanded(item, expanded: bool):
        item.setExpanded(expanded)
        for i in range(item.childCount()):
            MainWindow._set_branch_expanded(item.child(i), expanded)

    def _on_systems_tree_context_menu(self, pos):
        items = self.systems_tree.selectedItems()
        if not items:
            return
        menu = QMenu(self)
        action_select = None
        action_isolate = None
        if self.viewer is not None:
            action_select = menu.addAction(tr_ui("systems_select"))
            action_isolate = menu.addAction(tr_ui("systems_isolate"))
            menu.addSeparator()
        action_expand_all = menu.addAction(tr_ui("systems_expand_all"))
        action_collapse_all = menu.addAction(tr_ui("systems_collapse_all"))
        chosen = menu.exec(self.systems_tree.viewport().mapToGlobal(pos))
        if chosen is None:
            return

        if chosen is action_expand_all:
            for it in items:
                self._set_branch_expanded(it, True)
            return
        if chosen is action_collapse_all:
            for it in items:
                self._set_branch_expanded(it, False)
            return
        if not items or self.viewer is None:
            return

        selection_items = self._tree_selection_items(items)

        if chosen is action_select:
            self.viewer.set_selected_items(selection_items)
            self._log_selection_summary(selection_items)
        elif chosen is action_isolate:
            self.viewer.set_isolated_selection(selection_items, rebuild_profiles=False)
            self._apply_isolate_button_icon(bool(selection_items))
            if not self._log_items_summary("isolation_summary_header", selection_items):
                self.log(tr_ui("isolation_summary_cleared"), "info")
            self._update_display_checkboxes()
            self._refresh_mesh_display()
            self._refresh_profiles_if_needed()

    def _build_properties_tab(self):
        properties_tab = QWidget()
        properties_layout = QVBoxLayout(properties_tab)
        properties_layout.setContentsMargins(6, 6, 6, 6)
        properties_layout.setSpacing(4)
        self.properties_layout = properties_layout
        self.properties_container = QWidget()
        self.properties_container.setStyleSheet("background: transparent;")
        properties_layout.addWidget(self.properties_container)
        properties_layout.addStretch(1)
        return properties_tab

    def _build_results_tab(self):
        results_tab = QWidget()
        results_layout = QVBoxLayout(results_tab)
        results_layout.setContentsMargins(6, 6, 6, 6)
        results_layout.setSpacing(4)
        self.results_layout = results_layout
        self.results_scroll = QScrollArea()
        self.results_scroll.setWidgetResizable(True)
        self.results_scroll.setFrameShape(QFrame.NoFrame)
        self.results_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results_scroll.setStyleSheet("background: transparent; border: none;")
        self.results_container = QWidget()
        self.results_container.setStyleSheet("background: transparent;")
        self.results_scroll.setWidget(self.results_container)
        results_layout.addWidget(self.results_scroll)
        return results_tab

    def _build_analysis_results_tab(self):
        analysis_results_tab = QWidget()
        analysis_results_layout = QVBoxLayout(analysis_results_tab)
        analysis_results_layout.setContentsMargins(6, 6, 6, 6)
        analysis_results_layout.setSpacing(4)
        self.analysis_results_layout = analysis_results_layout
        self.analysis_results_status_label = QLabel(tr_ui("analysis_results_status_unavailable"))
        self.analysis_results_status_label.setWordWrap(True)
        self.analysis_results_status_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.analysis_results_status_label.setStyleSheet(f"color:{FG_DIM};")
        analysis_results_layout.addWidget(self.analysis_results_status_label)
        self.analysis_results_combo = BoundedComboBox()
        self.analysis_results_combo.addItem(tr_ui("analysis_results_case_placeholder"))
        self.analysis_results_combo.setEnabled(False)
        self.analysis_results_combo.currentIndexChanged.connect(self.on_results_case_combination_changed)
        analysis_results_layout.addWidget(self.analysis_results_combo)
        self.analysis_results_value_combo = BoundedComboBox()
        self.analysis_results_value_combo.addItem(tr_ui("analysis_results_type_placeholder"))
        self.analysis_results_value_combo.setEnabled(False)
        self.analysis_results_value_combo.currentTextChanged.connect(self.on_analysis_result_value_changed)
        analysis_results_layout.addWidget(self.analysis_results_value_combo)
        self.analysis_results_component_combo = BoundedComboBox()
        self.analysis_results_component_combo.addItem(tr_ui("analysis_results_value_placeholder"))
        self.analysis_results_component_combo.setEnabled(False)
        self.analysis_results_component_combo.currentTextChanged.connect(self.on_analysis_result_component_changed)
        analysis_results_layout.addWidget(self.analysis_results_component_combo)
        scale_row = QHBoxLayout()
        scale_row.setContentsMargins(0, 0, 0, 0)
        scale_row.setSpacing(6)
        self.analysis_results_scale_label = QLabel(tr_ui("analysis_results_scale"))
        scale_row.addWidget(self.analysis_results_scale_label)
        self.analysis_results_scale_spin = QDoubleSpinBox()
        self.analysis_results_scale_spin.setRange(0.1, 10.0)
        self.analysis_results_scale_spin.setDecimals(1)
        self.analysis_results_scale_spin.setSingleStep(0.1)
        self.analysis_results_scale_spin.setValue(1.0)
        self.analysis_results_scale_spin.setEnabled(False)
        self.analysis_results_scale_spin.valueChanged.connect(self.on_analysis_scale_changed)
        scale_row.addWidget(self.analysis_results_scale_spin)
        scale_row.addStretch(1)
        analysis_results_layout.addLayout(scale_row)
        results_btn_row = QHBoxLayout()
        results_btn_row.setContentsMargins(0, 0, 0, 0)
        results_btn_row.setSpacing(6)
        self.analysis_results_apply_btn = QPushButton()
        self.analysis_results_apply_btn.setEnabled(False)
        self.analysis_results_apply_btn.setToolTip(tr_ui("analysis_results_apply_tooltip"))
        self.analysis_results_apply_btn.setIcon(self._make_view_icon("appliquer"))
        self.analysis_results_apply_btn.setIconSize(QSize(28, 28))
        self.analysis_results_apply_btn.setFixedSize(QSize(36, 36))
        self.analysis_results_apply_btn.setProperty("iconOnly", True)
        self.analysis_results_apply_btn.clicked.connect(self.apply_analysis_results)
        results_btn_row.addStretch(1)
        results_btn_row.addWidget(self.analysis_results_apply_btn)
        self.analysis_results_export_btn = QPushButton()
        self.analysis_results_export_btn.setEnabled(False)
        self.analysis_results_export_btn.setToolTip(tr_ui("analysis_results_export_tooltip"))
        self.analysis_results_export_btn.setIcon(self._make_view_icon("exporter"))
        self.analysis_results_export_btn.setIconSize(QSize(28, 28))
        self.analysis_results_export_btn.setFixedSize(QSize(36, 36))
        self.analysis_results_export_btn.setProperty("iconOnly", True)
        self.analysis_results_export_btn.clicked.connect(self.export_analysis_results_csv)
        results_btn_row.addWidget(self.analysis_results_export_btn)
        results_btn_row.addStretch(1)
        analysis_results_layout.addLayout(results_btn_row)
        self.analysis_results_scroll = QScrollArea()
        self.analysis_results_scroll.setWidgetResizable(True)
        self.analysis_results_scroll.setFrameShape(QFrame.NoFrame)
        self.analysis_results_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.analysis_results_scroll.setStyleSheet("background: transparent; border: none;")
        self.analysis_results_output_container = QWidget()
        self.analysis_results_output_container.setStyleSheet("background: transparent;")
        output_layout = QVBoxLayout(self.analysis_results_output_container)
        output_layout.setContentsMargins(0, 6, 0, 0)
        output_layout.setSpacing(4)
        self.analysis_results_scroll.setWidget(self.analysis_results_output_container)
        analysis_results_layout.addWidget(self.analysis_results_scroll)
        return analysis_results_tab

    def _build_loads_tab(self):
        """Onglet de visualisation des charges."""
        loads_tab = QWidget()
        layout = QVBoxLayout(loads_tab)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # --- Titre général ---
        title_general = QLabel(tr_ui("loads_general_title"))
        title_general.setObjectName("cardTitle")
        layout.addWidget(title_general)

        # --- Echelle automatique (commune aux trois types) ---
        self.chk_load_auto_scale = QCheckBox(tr_ui("loads_auto_scale"))
        self.chk_load_auto_scale.setChecked(True)
        self.chk_load_auto_scale.toggled.connect(self._on_load_auto_scale_toggled)
        layout.addWidget(self.chk_load_auto_scale)

        # --- Titre charges ponctuelles ---
        title_punctual = QLabel(tr_ui("loads_punctual_title"))
        title_punctual.setObjectName("cardTitle")
        layout.addWidget(title_punctual)

        # --- Echelle ponctuelles ---
        scale_row = QHBoxLayout()
        scale_row.setContentsMargins(0, 0, 0, 0)
        scale_row.setSpacing(6)
        scale_label = QLabel(tr_ui("loads_punctual_scale"))
        scale_row.addWidget(scale_label)
        self.spin_punctual_load_scale = QDoubleSpinBox()
        self.spin_punctual_load_scale.setRange(0.1, 100.0)
        self.spin_punctual_load_scale.setDecimals(2)
        self.spin_punctual_load_scale.setSingleStep(0.1)
        self.spin_punctual_load_scale.setValue(1.0)
        self.spin_punctual_load_scale.setEnabled(False)
        self.spin_punctual_load_scale.valueChanged.connect(partial(self._set_load_scale, "punctual"))
        scale_row.addWidget(self.spin_punctual_load_scale)
        scale_row.addStretch(1)
        layout.addLayout(scale_row)

        # --- Message d'état charges ponctuelles ---
        self._loads_punctual_status_label = QLabel(tr_ui("loads_punctual_empty"))
        self._loads_punctual_status_label.setWordWrap(True)
        self._loads_punctual_status_label.setStyleSheet(f"color:{FG_DIM};")
        layout.addWidget(self._loads_punctual_status_label)

        # --- Titre charges linéaires ---
        title_linear = QLabel(tr_ui("loads_linear_title"))
        title_linear.setObjectName("cardTitle")
        layout.addWidget(title_linear)

        # --- Echelle linéaires ---
        scale_row2 = QHBoxLayout()
        scale_row2.setContentsMargins(0, 0, 0, 0)
        scale_row2.setSpacing(6)
        scale_label2 = QLabel(tr_ui("loads_linear_scale"))
        scale_row2.addWidget(scale_label2)
        self.spin_linear_load_scale = QDoubleSpinBox()
        self.spin_linear_load_scale.setRange(0.1, 100.0)
        self.spin_linear_load_scale.setDecimals(2)
        self.spin_linear_load_scale.setSingleStep(0.1)
        self.spin_linear_load_scale.setValue(1.0)
        self.spin_linear_load_scale.setEnabled(False)
        self.spin_linear_load_scale.valueChanged.connect(partial(self._set_load_scale, "linear"))
        scale_row2.addWidget(self.spin_linear_load_scale)
        scale_row2.addStretch(1)
        layout.addLayout(scale_row2)

        # --- Message d'état charges linéaires ---
        self._loads_linear_status_label = QLabel(tr_ui("loads_linear_empty"))
        self._loads_linear_status_label.setWordWrap(True)
        self._loads_linear_status_label.setStyleSheet(f"color:{FG_DIM};")
        layout.addWidget(self._loads_linear_status_label)

        # --- Titre charges surfaciques ---
        title_planar = QLabel(tr_ui("loads_planar_title"))
        title_planar.setObjectName("cardTitle")
        layout.addWidget(title_planar)

        # --- Echelle surfaciques ---
        scale_row3 = QHBoxLayout()
        scale_row3.setContentsMargins(0, 0, 0, 0)
        scale_row3.setSpacing(6)
        scale_label3 = QLabel(tr_ui("loads_planar_scale"))
        scale_row3.addWidget(scale_label3)
        self.spin_planar_load_scale = QDoubleSpinBox()
        self.spin_planar_load_scale.setRange(0.1, 100.0)
        self.spin_planar_load_scale.setDecimals(2)
        self.spin_planar_load_scale.setSingleStep(0.1)
        self.spin_planar_load_scale.setValue(1.0)
        self.spin_planar_load_scale.setEnabled(False)
        self.spin_planar_load_scale.valueChanged.connect(partial(self._set_load_scale, "planar"))
        scale_row3.addWidget(self.spin_planar_load_scale)
        scale_row3.addStretch(1)
        layout.addLayout(scale_row3)

        # --- Message d'état charges surfaciques ---
        self._loads_planar_status_label = QLabel(tr_ui("loads_planar_empty"))
        self._loads_planar_status_label.setWordWrap(True)
        self._loads_planar_status_label.setStyleSheet(f"color:{FG_DIM};")
        layout.addWidget(self._loads_planar_status_label)

        layout.addStretch(1)
        return loads_tab

    def _build_side_tabs(self, right_splitter):
        # Deux lignes d'onglets (STATUT/SYSTÈMES sous JOURNAL) : un QTabWidget ne
        # gère qu'une seule ligne, on assemble donc 2 QTabBar autonomes
        # partageant un même QStackedWidget de contenu.
        row1 = QTabBar()
        row1.setExpanding(False)
        row1.setUsesScrollButtons(False)
        row1.setElideMode(Qt.ElideNone)

        row2 = QTabBar()
        row2.setExpanding(False)
        row2.setUsesScrollButtons(False)
        row2.setElideMode(Qt.ElideNone)

        log_tab = self._build_log_tab()
        properties_tab = self._build_properties_tab()
        results_tab = self._build_results_tab()
        analysis_results_tab = self._build_analysis_results_tab()
        loads_tab = self._build_loads_tab()
        systems_tab = self._build_systems_tab()
        status_tab = self._build_status_tab()

        row1.addTab(tr_ui("journal"))
        row1.addTab(tr_ui("properties"))
        row1.addTab(tr_ui("results"))
        row1.addTab(tr_ui("loads_panel_title"))
        row1.addTab(tr_ui("takeoff"))
        row2.addTab(tr_ui("status"))
        row2.addTab(tr_ui("systems"))

        content_stack = QStackedWidget()
        content_stack.setObjectName("sideContent")
        for tab_widget in (log_tab, properties_tab, analysis_results_tab, loads_tab, results_tab, status_tab, systems_tab):
            content_stack.addWidget(tab_widget)
        row2_first_index = content_stack.count() - 2  # index du contenu Statut (Systèmes = +1)

        self.side_tabs = row1
        self.side_tabs_row2 = row2
        self.side_content_stack = content_stack
        self._side_row2_first_index = row2_first_index

        row1.tabBarClicked.connect(self._activate_side_tab)
        row2.tabBarClicked.connect(self._activate_side_row2_tab)
        self._activate_side_tab(0)  # etat initial : Journal actif, Statut/Systemes inactifs

        row1_line = QHBoxLayout()
        row1_line.setContentsMargins(0, 0, 0, 0)
        row1_line.setSpacing(0)
        row1_line.addWidget(row1)
        row1_line.addStretch(1)

        row2_line = QHBoxLayout()
        row2_line.setContentsMargins(0, 0, 0, 0)
        row2_line.setSpacing(0)
        row2_line.addWidget(row2)
        row2_line.addStretch(1)

        # Wrapper : 2 lignes d'onglets + contenu + barre de progression commune en bas
        side_panel = QWidget()
        side_panel.setMinimumWidth(390)
        side_panel_layout = QVBoxLayout(side_panel)
        side_panel_layout.setContentsMargins(0, 0, 0, 0)
        side_panel_layout.setSpacing(0)
        side_panel_layout.addLayout(row1_line)
        side_panel_layout.addLayout(row2_line)
        side_panel_layout.addWidget(content_stack, 1)
        side_panel_layout.addWidget(self.load_progress_container)
        right_splitter.addWidget(side_panel)
        return row1

    def _set_side_tab_row_active(self, bar, active: bool):
        """Force visuellement l'onglet courant d'une ligne a paraitre (in)actif.

        QTabBar impose toujours un onglet "current" des qu'il contient des
        tabs (setCurrentIndex(-1) est ignore) : avec 2 lignes independantes,
        on marque donc la ligne inactive via une propriete dynamique
        (rowActive) lue par le QSS global de _apply_style() - un setStyleSheet()
        local sur la QTabBar ecraserait les regles globales (dont le contour
        :!selected) au lieu de les completer.
        """
        bar.setProperty("rowActive", bool(active))
        bar.style().unpolish(bar)
        bar.style().polish(bar)
        bar.update()

    def _activate_side_tab(self, index: int):
        """Active un onglet de la ligne 1 (Journal/Propriétés/.../Charges)."""
        if self.side_tabs is None or self.side_content_stack is None:
            return
        self.side_tabs.setCurrentIndex(index)
        self.side_content_stack.setCurrentIndex(index)
        self._set_side_tab_row_active(self.side_tabs, True)
        if self.side_tabs_row2 is not None:
            self._set_side_tab_row_active(self.side_tabs_row2, False)

    def _activate_side_row2_tab(self, index: int):
        """Active un onglet de la ligne 2 (Systèmes/Statut)."""
        if self.side_tabs_row2 is None or self.side_content_stack is None:
            return
        self.side_tabs_row2.setCurrentIndex(index)
        self.side_content_stack.setCurrentIndex(self._side_row2_first_index + index)
        self._set_side_tab_row_active(self.side_tabs_row2, True)
        if self.side_tabs is not None:
            self._set_side_tab_row_active(self.side_tabs, False)

    def _finalize_ui_state(self, main_splitter, right_splitter):
        main_splitter.setStretchFactor(0, 0)
        main_splitter.setStretchFactor(1, 1)
        main_splitter.setSizes([LEFT_PANEL_INITIAL_WIDTH, 1120])

        right_splitter.setStretchFactor(0, 1)
        right_splitter.setStretchFactor(1, 0)
        right_splitter.setSizes([810, 390])

        self.viewer.set_faces_transparency(INITIAL_TRANSPARENCY_PERCENT)
        self.viewer.set_profiles_transparency(INITIAL_PROFILES_TRANSPARENCY_PERCENT)
        self.viewer.set_display_mode(self.cmb_display_mode.currentData())
        self._update_transparency_controls_state()
        self._update_api_button_state()
        self._set_properties_message(tr_ui("select_element"))
        self._set_results_message(tr_ui("takeoff_empty"))
        self._set_analysis_results_output_message(tr_ui("analysis_results_empty"))
        self._update_analysis_scale_controls(None)
        self.log(tr_log("ready"), "info")
        self._start_update_check()

    def _start_update_check(self, manual: bool = False):
        self._update_check_worker = UpdateCheckWorker()
        self._update_check_worker.success.connect(
            lambda is_newer, version, url: self._on_update_check_success(is_newer, version, url, manual)
        )
        self._update_check_worker.error.connect(lambda: self._on_update_check_failed(manual))
        self._update_check_worker.start()

    def check_for_update_manual(self):
        self._start_update_check(manual=True)

    def _on_update_check_success(self, is_newer: bool, latest_version: str, release_url: str, manual: bool):
        if is_newer:
            self.log(tr_log("update_available", version=latest_version), "warn")
            title = tr_ui("update_check_title") if manual else tr_ui("update_available_title")
            safe_url = html.escape(release_url)
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Information)
            box.setWindowTitle(title)
            box.setTextFormat(Qt.RichText)
            box.setTextInteractionFlags(Qt.TextBrowserInteraction)
            box.setText(tr_ui("update_available_body", version=latest_version, url=f'<a href="{safe_url}">{safe_url}</a>'))
            box.exec()
        else:
            self.log(tr_log("update_up_to_date"), "info")
            if manual:
                QMessageBox.information(self, tr_ui("update_check_title"), tr_ui("update_up_to_date"))

    def _on_update_check_failed(self, manual: bool):
        self.log(tr_log("update_check_failed"), "info")
        if manual:
            QMessageBox.warning(self, tr_ui("update_check_title"), tr_ui("update_check_failed_body"))

    def _build_ui(self):
        main_splitter = self._create_main_layout()
        self._build_left_panel(main_splitter)

        right_splitter = QSplitter(Qt.Horizontal)
        right_splitter.setHandleWidth(6)
        right_splitter.setChildrenCollapsible(False)

        self._build_viewer_panel(right_splitter)
        self._build_side_tabs(right_splitter)
        main_splitter.addWidget(right_splitter)

        self._finalize_ui_state(main_splitter, right_splitter)
    def _clear_layout_widgets(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            child_layout = item.layout()
            if widget is not None:
                widget.deleteLater()
            elif child_layout is not None:
                self._clear_layout_widgets(child_layout)

    def _set_properties_message(self, text: str):
        if self.properties_container is None:
            return
        layout = self.properties_container.layout()
        if layout is None:
            layout = QVBoxLayout(self.properties_container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
        self._clear_layout_widgets(layout)
        label = QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet(f"color:{FG_DIM};")
        layout.addWidget(label)
        layout.addStretch(1)

    def _add_properties_section_title(self, layout, title: str):
        lbl = QLabel(title)
        lbl.setStyleSheet(f"color:{ACCENT}; font-weight:bold; font-size:12px;")
        layout.addWidget(lbl)

    def _create_results_section(self, title: str, state_key: str):
        header = QToolButton()
        header.setText(title)
        header.setCheckable(True)
        header.setChecked(bool(self.results_sections_state.get(state_key, True)))
        header.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        header.setArrowType(Qt.DownArrow if header.isChecked() else Qt.RightArrow)
        header.setStyleSheet(
            f"QToolButton {{ color:{ACCENT}; font-weight:bold; font-size:12px; border:none; padding:2px 0; text-align:left; }}"
        )

        content = QWidget()
        content.setVisible(header.isChecked())
        content.setStyleSheet("background: transparent;")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(6, 0, 0, 0)
        content_layout.setSpacing(3)

        def _toggle(checked):
            self.results_sections_state[state_key] = bool(checked)
            header.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)
            content.setVisible(bool(checked))
            QTimer.singleShot(0, self._align_results_tables)

        header.toggled.connect(_toggle)
        return header, content, content_layout

    def _add_properties_type_label(self, layout, text: str):
        lbl = QLabel(text)
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet(f"color:{FG}; font-weight:bold;")
        layout.addWidget(lbl)

    def _add_properties_spacer(self, layout, height: int = 8):
        spacer = QWidget()
        spacer.setFixedHeight(height)
        spacer.setStyleSheet("background: transparent;")
        layout.addWidget(spacer)

    def _create_properties_table(self, row_count: int):
        table = QTableWidget(row_count, 3)
        table.setHorizontalHeaderLabels(["", "", ""])
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        table.setShowGrid(False)
        table.setAlternatingRowColors(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionMode(QTableWidget.NoSelection)
        table.setFocusPolicy(Qt.NoFocus)
        table.setWordWrap(False)
        table.setCornerButtonEnabled(False)
        table.setFrameShape(QFrame.NoFrame)
        table.setLineWidth(0)
        table.setMidLineWidth(0)
        table.setColumnWidth(0, 110)
        table.setColumnWidth(1, 1)
        table.setColumnWidth(2, 110)
        table.setStyleSheet(
            f"""
            QTableWidget {{
                background: transparent;
                color: {FG};
                border: none;
            }}
            QTableWidget::item {{
                padding: 0px 6px;
                border: none;
            }}
            QHeaderView::section {{
                background: transparent;
                border: none;
            }}
            """
        )
        return table

    def _set_table_name_item(self, table, row: int, name: str):
        item = QTableWidgetItem(name)
        item.setFlags(Qt.ItemIsEnabled)
        item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        item.setData(Qt.ForegroundRole, QColor(FG))
        item.setData(Qt.UserRole, "name")
        table.setItem(row, 0, item)
        sep = QTableWidgetItem("")
        sep.setFlags(Qt.ItemIsEnabled)
        sep.setBackground(QColor(BORDER))
        table.setItem(row, 1, sep)
        if row == 0:
            table.setStyleSheet(
                f"""
                QTableWidget {{
                    background: transparent;
                    color: {FG};
                    border: none;
                }}
                QTableWidget::item {{
                    padding: 0px 6px;
                    border: none;
                }}
                QHeaderView::section {{
                    background: transparent;
                    border: none;
                }}
                """
            )

    def _set_table_value_item(self, table, row: int, value_text: str):
        item = QTableWidgetItem(value_text)
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        table.setItem(row, 2, item)

    def _set_table_checkbox(self, table, row: int, checked: bool):
        box = self._read_only_checkbox()
        box.setChecked(bool(checked))
        cell = QWidget()
        cell.setStyleSheet("background: transparent;")
        cell_layout = QHBoxLayout(cell)
        cell_layout.setContentsMargins(6, 0, 0, 0)
        cell_layout.addWidget(box)
        table.setCellWidget(row, 2, cell)

    def _finalize_properties_table(self, table):
        table.resizeRowsToContents()
        table.verticalHeader().setDefaultSectionSize(14)

        if table.columnCount() >= 3:
            left_width = 110
            value_width = 110
            for row in range(table.rowCount()):
                left_item = table.item(row, 0)
                value_item = table.item(row, 2)
                if left_item is not None:
                    left_width = max(left_width, table.fontMetrics().horizontalAdvance(left_item.text()) + 18)
                if value_item is not None:
                    value_width = max(value_width, table.fontMetrics().horizontalAdvance(value_item.text()) + 18)
            table.setColumnWidth(0, left_width)
            table.setColumnWidth(1, 1)
            table.setColumnWidth(2, value_width)

        frame = table.frameWidth() * 2
        header_h = table.horizontalHeader().height() if table.horizontalHeader().isVisible() else 0
        row_h = sum(table.rowHeight(i) for i in range(table.rowCount()))
        extra = 2
        total_h = frame + header_h + row_h + extra
        total_w = frame + sum(table.columnWidth(i) for i in range(table.columnCount()))
        table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        table.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        table.setMinimumHeight(total_h)
        table.setMaximumHeight(total_h)
        table.setFixedHeight(total_h)
        table.setMinimumWidth(total_w)
        table.setMaximumWidth(total_w)
        table.setFixedWidth(total_w)
        return table

    def _render_sheet_table(self, rows: list):
        """Table d'une section de element_properties.property_sheet (texte et cases)."""
        table = self._create_properties_table(len(rows))
        for row, (name, kind, value) in enumerate(rows):
            self._set_table_name_item(table, row, name)
            if kind == "bool":
                self._set_table_checkbox(table, row, value)
            else:
                self._set_table_value_item(table, row, value)
        return self._finalize_properties_table(table)

    def _render_linear_element_properties(self, data: dict):
        if self.properties_container is None:
            return
        layout = self.properties_container.layout()
        if layout is None:
            layout = QVBoxLayout(self.properties_container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(4)
        else:
            layout.setSpacing(4)
        self._clear_layout_widgets(layout)

        sheet = element_properties.property_sheet("lines", data)
        self._add_properties_type_label(layout, sheet["title"])
        self._add_properties_spacer(layout, 2)

        title_gap = 2
        for section in sheet["sections"]:
            if section["title"]:
                self._add_properties_spacer(layout, title_gap)
                self._add_properties_section_title(layout, section["title"])
                title_gap = 4
            layout.addWidget(self._render_sheet_table(section["rows"]))
        layout.addStretch(1)

    def _set_results_message(self, text: str):
        if self.results_container is None:
            return
        layout = self.results_container.layout()
        if layout is None:
            layout = QVBoxLayout(self.results_container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
        self._clear_layout_widgets(layout)
        label = QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet(f"color:{FG_DIM};")
        layout.addWidget(label)
        layout.addStretch(1)


    def _set_analysis_results_status(self, has_results):
        if self.analysis_results_status_label is None:
            return
        if has_results is True:
            text = tr_ui("analysis_results_status_available")
        else:
            text = tr_ui("analysis_results_status_unavailable")
        self.analysis_results_status_label.setText(text)

    def _set_analysis_results_output_message(self, text: str):
        if self.analysis_results_output_container is None:
            return
        layout = self.analysis_results_output_container.layout()
        if layout is None:
            layout = QVBoxLayout(self.analysis_results_output_container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
        self._clear_layout_widgets(layout)
        label = QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet(f"color:{FG_DIM};")
        layout.addWidget(label)
        layout.addStretch(1)

    def _render_analysis_results_rows(self, title: str, rows: list):
        if self.analysis_results_output_container is None:
            return
        layout = self.analysis_results_output_container.layout()
        if layout is None:
            layout = QVBoxLayout(self.analysis_results_output_container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
        self._clear_layout_widgets(layout)
        if title:
            self._add_properties_section_title(layout, title)
        if not rows:
            self._set_analysis_results_output_message(tr_ui("analysis_results_none_for_selection"))
            return

        sections = []
        current_rows = []
        for item in rows:
            item = item or {}
            if item.get("kind") == "section_title":
                if current_rows:
                    sections.append((None, current_rows))
                    current_rows = []
                sections.append((str(item.get("name", "")).strip(), None))
            else:
                current_rows.append(item)
        if current_rows:
            sections.append((None, current_rows))

        if not sections:
            self._set_analysis_results_output_message(tr_ui("analysis_results_none_for_selection"))
            return

        first_block = True
        for section_title, section_rows in sections:
            if section_title:
                if not first_block:
                    self._add_properties_spacer(layout, 2)
                self._add_properties_section_title(layout, section_title)
                first_block = False
                continue
            if section_rows:
                table = self._create_properties_table(len(section_rows))
                for row, item in enumerate(section_rows):
                    self._set_table_name_item(table, row, str((item or {}).get("name", "N/A")))
                    self._set_table_value_item(table, row, str((item or {}).get("value", "N/A")))
                self._finalize_properties_table(table)
                layout.addWidget(table)
                first_block = False
        layout.addStretch(1)

    def _get_current_selected_support_info(self):
        selection = dict(self.current_analysis_selection or {})
        role = selection.get("role")
        if role in ("lines", "line", "linear", "element_linear"):
            eids = list((self.current_model_data or {}).get("line_eids", []) or [])
            if not eids:
                for props in list((self.current_model_data or {}).get("line_properties", []) or []):
                    eid = None
                    if isinstance(props, dict):
                        for key in ("eid", "id", "element_id"):
                            if props.get(key) is not None:
                                try:
                                    eid = int(props.get(key))
                                except Exception:
                                    eid = None
                                if eid is not None:
                                    break
                        if eid is None:
                            rows = list(props.get("rows", []) or [])
                            for i in range(0, max(0, len(rows) - 1), 2):
                                label = str(rows[i] or "").strip().lower()
                                if label in ("eid", "id", "element id"):
                                    try:
                                        eid = int(str(rows[i + 1]).strip())
                                    except Exception:
                                        eid = None
                                    break
                    eids.append(eid)
        elif role == "support_punctual":
            eids = list((self.current_model_data or {}).get("punctual_support_eids", []) or [])
        elif role == "support_linear":
            eids = list((self.current_model_data or {}).get("linear_support_eids", []) or [])
        elif role == "support_planar":
            eids = list((self.current_model_data or {}).get("planar_support_eids", []) or [])
        elif role in ("planars", "planar", "element_planar"):
            eids = list((self.current_model_data or {}).get("planar_eids", []) or [])
        else:
            return None
        index = int(selection.get("index", -1))
        if index < 0 or index >= len(eids):
            return None
        eid = eids[index]
        return {"index": index, "eid": eid, "role": role} if eid is not None else None
    def _get_selected_analysis_case_entry(self):
        if self.analysis_results_combo is None:
            return None
        data = self.analysis_results_combo.currentData()
        return data if isinstance(data, dict) else None

    def _update_analysis_results_apply_button(self):
        if self.analysis_results_apply_btn is None:
            return
        if (self.analysis_results_value_combo is None or self.analysis_results_component_combo is None
                or not self.current_model_has_analysis_results):
            self.analysis_results_apply_btn.setEnabled(False)
            if self.analysis_results_export_btn is not None:
                self.analysis_results_export_btn.setEnabled(False)
            return
        selected_info = self._get_current_selected_support_info()
        case_entry = self._get_selected_analysis_case_entry()
        family_key = self._get_selected_analysis_result_family_key()
        value_key = self._get_selected_analysis_result_component_key()
        role = str((selected_info or {}).get("role") or "").strip()
        export_enabled = bool(selected_info and case_entry and role in ("lines", "line", "linear", "element_linear"))
        if self.analysis_results_export_btn is not None:
            self.analysis_results_export_btn.setEnabled(export_enabled)
        if not selected_info or not case_entry:
            self.analysis_results_apply_btn.setEnabled(False)
            return
        if not family_key:
            self.analysis_results_apply_btn.setEnabled(False)
            return
        if role in ("lines", "line", "linear", "element_linear") and not value_key:
            self.analysis_results_apply_btn.setEnabled(False)
            return
        self.analysis_results_apply_btn.setEnabled(True)

    def on_analysis_result_value_changed(self, text: str):
        value = str(text or "").strip()
        family_key = self._get_selected_analysis_result_family_key()
        if value and family_key:
            self.current_analysis_result_family_key = family_key
            self.current_analysis_result_value_label = value
            self.current_analysis_result_type_label = value
        self._populate_analysis_result_component_combo()
        self._update_analysis_results_apply_button()

    def on_analysis_result_component_changed(self, text: str):
        value = self._get_selected_analysis_result_component_key() or str(text or "").strip()
        if value:
            self.current_analysis_result_component_label = value
        self._update_analysis_results_apply_button()

    def _get_selected_analysis_result_family_key(self) -> str:
        if self.analysis_results_value_combo is None:
            return ""
        value = self.analysis_results_value_combo.currentData()
        if value in (None, ""):
            value = _normalize_result_family_key(self.analysis_results_value_combo.currentText().strip())
        return str(value or "").strip()

    def _get_selected_analysis_result_component_key(self) -> str:
        if self.analysis_results_component_combo is None:
            return ""
        value = self.analysis_results_component_combo.currentData()
        if value in (None, ""):
            value = self.analysis_results_component_combo.currentText().strip()
        return str(value or "").strip()

    def _analysis_result_component_options(self, role: str, family_key: str):
        family_key = _normalize_result_family_key(family_key)
        if role in ("lines", "line", "linear", "element_linear"):
            if family_key == "deplacements":
                return ["dx", "dy", "dz", "d"], "d"
            if family_key == "efforts":
                return ["fx", "fy", "fz", "mx", "my", "mz"], "fx"
            if family_key == "contraintes":
                return ["sxxMin", "sxxMax", "sxyMin", "sxyMax", "sxzMin", "sxzMax", "sv"], "sv"
        return [], ""

    def _populate_analysis_result_component_combo(self):
        if self.analysis_results_component_combo is None:
            return
        role = str((self.current_analysis_selection or {}).get("role") or "").strip()
        family_key = self._get_selected_analysis_result_family_key()
        options, default_value = self._analysis_result_component_options(role, family_key)
        self.analysis_results_component_combo.blockSignals(True)
        self.analysis_results_component_combo.clear()
        if options:
            for option in options:
                self.analysis_results_component_combo.addItem(option, option)
            self.analysis_results_component_combo.setEnabled(True)
            remembered = str(self.current_analysis_result_component_label or "").strip()
            if remembered in options:
                self.analysis_results_component_combo.setCurrentText(remembered)
            elif default_value in options:
                self.analysis_results_component_combo.setCurrentText(default_value)
                self.current_analysis_result_component_label = default_value
            else:
                self.analysis_results_component_combo.setCurrentIndex(0)
                self.current_analysis_result_component_label = self._get_selected_analysis_result_component_key()
        else:
            self.analysis_results_component_combo.addItem(tr_ui("analysis_results_value_placeholder"), "")
            self.analysis_results_component_combo.setEnabled(False)
        self.analysis_results_component_combo.blockSignals(False)

    def _update_analysis_results_value_combo(self, selection=None):
        self.current_analysis_selection = dict(selection or {})
        if self.analysis_results_value_combo is None:
            return
        self.analysis_results_value_combo.blockSignals(True)
        self.analysis_results_value_combo.clear()
        role = selection.get("role") if isinstance(selection, dict) else None
        items = []
        message = tr_ui("analysis_results_apply_support_help")
        if role in ("lines", "line", "linear", "element_linear"):
            items = [
                (tr_ui("analysis_result_displacements"), "deplacements"),
                (tr_ui("analysis_result_forces"), "efforts"),
                (tr_ui("analysis_result_stresses"), "contraintes"),
            ]
            message = tr_ui("analysis_results_help")
        elif role == "support_punctual":
            items = [
                (tr_ui("analysis_result_displacements"), "deplacements"),
                (tr_ui("analysis_result_forces"), "efforts"),
            ]
        elif role in ("support_linear", "support_planar", "planars", "planar", "element_planar"):
            items = [(tr_ui("analysis_result_forces"), "efforts")]

        if items:
            for label, key in items:
                self.analysis_results_value_combo.addItem(label, key)
            self.analysis_results_value_combo.setEnabled(True)
            remembered = _normalize_result_family_key(getattr(self, "current_analysis_result_family_key", ""))
            available = {key for _label, key in items}
            target_key = remembered if remembered in available else items[0][1]
            index = next((i for i, (_label, key) in enumerate(items) if key == target_key), 0)
            self.analysis_results_value_combo.setCurrentIndex(index)
            self.current_analysis_result_family_key = target_key
            self.current_analysis_result_type_label = self.analysis_results_value_combo.currentText().strip() or items[0][0]
            self.current_analysis_result_value_label = self.current_analysis_result_type_label
            self._set_analysis_results_output_message(message)
        else:
            self.analysis_results_value_combo.addItem(tr_ui("analysis_results_type_placeholder"), "")
            self.analysis_results_value_combo.setEnabled(False)
            self._set_analysis_results_output_message(tr_ui("analysis_results_select_element"))
        self.analysis_results_value_combo.blockSignals(False)
        self._update_analysis_scale_controls(selection)
        self._populate_analysis_result_component_combo()
        self._update_analysis_results_apply_button()

    def _populate_results_case_combination_combo(self, entries):
        self.current_results_cases_combinations = list(entries or [])
        if self.analysis_results_combo is None:
            return
        self.analysis_results_combo.blockSignals(True)
        self.analysis_results_combo.clear()
        if not self.current_results_cases_combinations:
            self.analysis_results_combo.addItem(tr_ui("analysis_results_case_placeholder"))
            self.analysis_results_combo.setEnabled(False)
        else:
            for entry in self.current_results_cases_combinations:
                self.analysis_results_combo.addItem(str((entry or {}).get("label", "")), entry)
            self.analysis_results_combo.setEnabled(True)
            self.analysis_results_combo.setCurrentIndex(0)
        self.analysis_results_combo.blockSignals(False)
        self._update_analysis_results_apply_button()

    def on_results_case_combination_changed(self, index: int):
        self._update_analysis_results_apply_button()

    def _update_analysis_scale_controls(self, selection=None):
        role = selection.get("role") if isinstance(selection, dict) else None
        enabled = role in ("lines", "line", "linear", "element_linear")
        if self.analysis_results_scale_label is not None:
            self.analysis_results_scale_label.setEnabled(enabled)
        if self.analysis_results_scale_spin is not None:
            self.analysis_results_scale_spin.setEnabled(enabled)

    def _create_results_three_value_table(self, row_count: int):
        table = QTableWidget(row_count, 5)
        table.setHorizontalHeaderLabels(["", "", "", "", ""])
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Fixed)
        table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        table.setShowGrid(False)
        table.setAlternatingRowColors(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionMode(QTableWidget.NoSelection)
        table.setFocusPolicy(Qt.NoFocus)
        table.setWordWrap(False)
        table.setCornerButtonEnabled(False)
        table.setFrameShape(QFrame.NoFrame)
        table.setLineWidth(0)
        table.setMidLineWidth(0)
        table.setColumnWidth(0, 80)
        table.setColumnWidth(1, 1)
        table.setColumnWidth(3, 1)
        table.setStyleSheet(
            f"""
            QTableWidget {{
                background: transparent;
                color: {FG};
                border: none;
            }}
            QTableWidget::item {{
                padding: 4px 6px;
                border: none;
            }}
            QHeaderView::section {{
                background: transparent;
                border: none;
            }}
            """
        )
        return table

    def _set_table_extra_value_item(self, table, row: int, value_text: str):
        sep = QTableWidgetItem("")
        sep.setFlags(Qt.ItemIsEnabled)
        sep.setBackground(QColor(BORDER))
        table.setItem(row, 3, sep)
        item = QTableWidgetItem(value_text)
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        table.setItem(row, 4, item)

    def _render_results(self, model_data: dict):
        if self.results_container is None:
            return
        layout = self.results_container.layout()
        if layout is None:
            layout = QVBoxLayout(self.results_container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
        self._clear_layout_widgets(layout)

        linear_rows = list((model_data or {}).get("linear_takeoff", []) or [])
        linear_material_rows = list((model_data or {}).get("linear_material_takeoff", []) or [])
        planar_rows = list((model_data or {}).get("planar_takeoff", []) or [])
        planar_material_rows = list((model_data or {}).get("planar_material_takeoff", []) or [])
        load_area_total = (model_data or {}).get("load_area_takeoff")

        sections = [
            (tr_ui("takeoff_linear_section"), "linear_section", linear_rows, "value_text", tr_ui("takeoff_empty_linear")),
            (tr_ui("takeoff_linear_material"), "linear_material", linear_material_rows, "value_text", tr_ui("takeoff_empty_linear")),
            (tr_ui("takeoff_planar_thickness"), "planar_thickness", planar_rows, "area_text", tr_ui("takeoff_empty_planar")),
            (tr_ui("takeoff_planar_material"), "planar_material", planar_material_rows, "area_text", tr_ui("takeoff_empty_planar")),
        ]

        for idx, (title, state_key, rows, value_key, empty_text) in enumerate(sections):
            if idx > 0:
                self._add_properties_spacer(layout, 8)
            header, content, content_layout = self._create_results_section(title, state_key)
            layout.addWidget(header)
            if rows:
                table = self._create_properties_table(len(rows))
                for row, item in enumerate(rows):
                    self._set_table_name_item(table, row, str(item.get("name", "N/A")))
                    self._set_table_value_item(table, row, str(item.get(value_key, "N/A")))
                self._finalize_properties_table(table)
                content_layout.addWidget(table)
            else:
                label = QLabel(empty_text)
                label.setWordWrap(True)
                label.setStyleSheet(f"color:{FG_DIM};")
                content_layout.addWidget(label)
            layout.addWidget(content)

        self._add_properties_spacer(layout, 8)
        header, content, content_layout = self._create_results_section(tr_ui("takeoff_load_area"), "load_area")
        layout.addWidget(header)
        if load_area_total is None:
            label = QLabel(tr_ui("takeoff_empty_load_area"))
            label.setWordWrap(True)
            label.setStyleSheet(f"color:{FG_DIM};")
            content_layout.addWidget(label)
        else:
            table = self._create_properties_table(1)
            self._set_table_name_item(table, 0, tr_ui("takeoff_total_area"))
            self._set_table_value_item(table, 0, display_units.fmt(load_area_total, "area"))
            self._finalize_properties_table(table)
            content_layout.addWidget(table)
        layout.addWidget(content)

        layout.addStretch(1)
        QTimer.singleShot(0, self._align_results_tables)

    def _align_results_tables(self):
        if self.results_container is None:
            return
        tables = self.results_container.findChildren(QTableWidget)
        if not tables:
            return
        left_width = 0
        value_width = 0
        for table in tables:
            if table.columnCount() < 3:
                continue
            left_width = max(left_width, table.columnWidth(0))
            value_width = max(value_width, table.columnWidth(2))
        if left_width <= 0 or value_width <= 0:
            return
        for table in tables:
            if table.columnCount() < 3:
                continue
            table.setColumnWidth(0, left_width)
            table.setColumnWidth(1, 1)
            table.setColumnWidth(2, value_width)
            frame = table.frameWidth() * 2
            total_w = frame + sum(table.columnWidth(i) for i in range(table.columnCount()))
            table.setMinimumWidth(total_w)
            table.setMaximumWidth(total_w)
            table.setFixedWidth(total_w)

    def _render_planar_element_properties(self, data: dict):
        if self.properties_container is None:
            return
        layout = self.properties_container.layout()
        if layout is None:
            layout = QVBoxLayout(self.properties_container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
        self._clear_layout_widgets(layout)

        sheet = element_properties.property_sheet("planars", data)
        if sheet["message"]:
            self._set_properties_message(sheet["message"])
            return
        self._add_properties_type_label(layout, sheet["title"])
        self._add_properties_spacer(layout, 8)

        tables = [self._render_sheet_table(section["rows"]) for section in sheet["sections"]]
        # Col-0 commune aux deux tables (impose de recalculer setFixedWidth)
        col0_w = max(table.columnWidth(0) for table in tables)
        for section, table in zip(sheet["sections"], tables):
            table.setColumnWidth(0, col0_w)
            frame = table.frameWidth() * 2
            total_w = frame + sum(table.columnWidth(i) for i in range(table.columnCount()))
            table.setMinimumWidth(total_w)
            table.setMaximumWidth(total_w)
            table.setFixedWidth(total_w)
            if section["title"]:
                self._add_properties_spacer(layout, 6)
                self._add_properties_section_title(layout, section["title"])
            layout.addWidget(table)

        layout.addStretch(1)

    def _render_load_area_properties(self, data: dict):
        if self.properties_container is None:
            return
        layout = self.properties_container.layout()
        if layout is None:
            layout = QVBoxLayout(self.properties_container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
        self._clear_layout_widgets(layout)

        sheet = element_properties.property_sheet("load_areas", data)
        self._add_properties_type_label(layout, sheet["title"])
        self._add_properties_spacer(layout, 8)

        for index, section in enumerate(sheet["sections"]):
            if index:
                self._add_properties_spacer(layout, 6)
            layout.addWidget(self._render_sheet_table(section["rows"]))
        layout.addStretch(1)

    def _render_load_properties(self, role: str, load: dict):
        """Affiche les propriétés d'une charge sélectionnée (ponctuelle, linéaire ou surfacique)."""
        if self.properties_container is None:
            return
        layout = self.properties_container.layout()
        if layout is None:
            layout = QVBoxLayout(self.properties_container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
        self._clear_layout_widgets(layout)

        sheet = element_properties.load_sheet(role, load)
        self._add_properties_type_label(layout, sheet["title"])
        self._add_properties_spacer(layout, 8)

        rows = [(name, value) for name, _kind, value in sheet["sections"][0]["rows"]]
        table = self._create_properties_table(len(rows))
        for row, (name, value) in enumerate(rows):
            self._set_table_name_item(table, row, name)
            self._set_table_value_item(table, row, value)
        self._finalize_properties_table(table)
        layout.addWidget(table)
        layout.addStretch(1)

    def _render_punctual_support_properties(self, data: dict):
        if self.properties_container is None:
            return
        layout = self.properties_container.layout()
        if layout is None:
            layout = QVBoxLayout(self.properties_container)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
        self._clear_layout_widgets(layout)

        # Les trois roles d'appui partagent la meme fiche
        sheet = element_properties.property_sheet("support_punctual", data)
        self._add_properties_type_label(layout, sheet["title"])
        self._add_properties_spacer(layout, 8)

        for section in sheet["sections"]:
            self._add_properties_section_title(layout, section["title"])
            layout.addWidget(self._render_sheet_table(section["rows"]))
        if sheet["message"]:
            message = QLabel(sheet["message"])
            message.setWordWrap(True)
            message.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            message.setStyleSheet(f"color:{FG_DIM};")
            layout.addWidget(message)
        layout.addStretch(1)

    def _sanitize_export_stem(self, value: str) -> str:
        text = str(value or "").strip()
        invalid = '<>:"/\\|?*'
        for char in invalid:
            text = text.replace(char, "_")
        text = text.replace(" ", "_")
        return text.strip("._") or "element"

    def _get_selected_linear_element_export_info(self):
        selected_info = self._get_current_selected_support_info()
        if not selected_info:
            return None
        role = str(selected_info.get("role") or "").strip()
        if role not in ("lines", "line", "linear", "element_linear"):
            return None
        index = int(selected_info.get("index", -1))
        eid = int(selected_info.get("eid"))
        props_list = list((self.current_model_data or {}).get("line_properties", []) or [])
        props = props_list[index] if 0 <= index < len(props_list) and isinstance(props_list[index], dict) else {}
        name = str(props.get("base_type_label") or props.get("type_label") or tr_ui("prop_linear_element")).strip()
        user_id = str(props.get("user_id") or eid).strip()
        return {"eid": eid, "index": index, "name": name, "user_id": user_id, "props": props}

    def _linear_export_info_for_index(self, index: int):
        eids = list((self.current_model_data or {}).get("line_eids", []) or [])
        if index < 0 or index >= len(eids) or eids[index] is None:
            return None
        eid = int(eids[index])
        props_list = list((self.current_model_data or {}).get("line_properties", []) or [])
        props = props_list[index] if 0 <= index < len(props_list) and isinstance(props_list[index], dict) else {}
        name = str(props.get("base_type_label") or props.get("type_label") or tr_ui("prop_linear_element")).strip()
        user_id = str(props.get("user_id") or eid).strip()
        return {"eid": eid, "index": index, "name": name, "user_id": user_id}

    @staticmethod
    def _unique_sheet_name(base: str, used: set) -> str:
        text = str(base or "").strip() or "element"
        for char in '[]:*?/\\':
            text = text.replace(char, "_")
        text = text[:31] or "element"
        candidate = text
        counter = 2
        while candidate.lower() in used:
            suffix = f"_{counter}"
            candidate = text[:31 - len(suffix)] + suffix
            counter += 1
        used.add(candidate.lower())
        return candidate

    @staticmethod
    def _write_case_header(ws, case_entry, analysis_case_id):
        label = str((case_entry or {}).get("label") or "").strip()
        number, sep, name = label.partition(" : ")
        if not sep:
            number = str(analysis_case_id)
            name = label
        ws.append([tr_ui("analysis_results_export_case_header")])
        ws.append([tr_ui("analysis_results_export_case_number"), number.strip()])
        ws.append([tr_ui("analysis_results_export_case_name"), name.strip()])
        ws.append([])

    @staticmethod
    def _family_tables(payloads):
        """(famille, lignes, composantes) des familles de resultats qui ont des donnees."""
        for family_key in ("deplacements", "efforts", "contraintes"):
            payload = payloads.get(family_key) if isinstance(payloads, dict) else {}
            rows = list((payload or {}).get("rows", []) or [])
            components = list((payload or {}).get("components", []) or [])
            if rows and components:
                yield family_key, rows, components

    @staticmethod
    def _append_family_table(ws, rows, components):
        ws.append([
            f"abscissa ({display_units.unit('length')})",
            *[f"{c} ({display_units.unit(_EXPORT_COMP_KIND[c])})" if c in _EXPORT_COMP_KIND else c for c in components],
        ])
        for row in rows:
            absc = display_units.conv(row.get("abscissa"), "length")
            ws.append([absc if absc is not None else "", *[row.get(key, "") for key in components]])

    def _write_linear_families_to_sheet(self, ws, payloads, sheet_titles) -> int:
        """Toutes les familles l'une sous l'autre dans la meme feuille ; renvoie leur nombre."""
        written = 0
        for family_key, rows, components in self._family_tables(payloads):
            if written:
                ws.append([])
            ws.append([sheet_titles.get(family_key, family_key)])
            self._append_family_table(ws, rows, components)
            written += 1
        return written

    def _single_linear_workbook(self, payloads, case_entry, analysis_case_id, sheet_titles):
        """Un element : une feuille par famille ; None s'il n'y a aucune donnee."""
        workbook = Workbook()
        written = 0
        for family_key, rows, components in self._family_tables(payloads):
            ws = workbook.create_sheet(title=sheet_titles.get(family_key, family_key))
            self._write_case_header(ws, case_entry, analysis_case_id)
            self._append_family_table(ws, rows, components)
            written += 1
        if not written:
            return None
        workbook.remove(workbook.worksheets[0])   # feuille vide creee par defaut
        return workbook

    def _multi_linear_workbook(self, host, multi_infos, case_entry, analysis_case_id, sheet_titles):
        """Plusieurs elements : une feuille par element ; None s'il n'y a aucune donnee."""
        workbook = Workbook()
        workbook.remove(workbook.active)
        used = set()
        total_written = 0
        for einfo in multi_infos:
            payloads = read_linear_element_all_families_export(host, int(einfo["eid"]), analysis_case_id)
            ws = workbook.create_sheet(title=self._unique_sheet_name(f"{einfo['name']}_{einfo['user_id']}", used))
            self._write_case_header(ws, case_entry, analysis_case_id)
            if self._write_linear_families_to_sheet(ws, payloads, sheet_titles):
                total_written += 1
            else:
                ws.append([tr_ui("analysis_results_export_no_data")])
        return workbook if total_written else None

    def _linear_export_request(self):
        """(element courant, cas de charge, chemin du .fto) ; None si l'export est impossible."""
        info = self._get_selected_linear_element_export_info()
        case_entry = self._get_selected_analysis_case_entry()
        session = self.project_session
        if not (info and case_entry and isinstance(session, ProjectSessionManager) and session.can_read_results()):
            return None
        fto_path = normalize_windows_path(self.fto_edit.text().strip()) if self.fto_edit is not None else ""
        if not os.path.dirname(fto_path):
            return None
        return info, case_entry, fto_path

    def _multi_linear_export_infos(self) -> list:
        """Elements d'une selection multiple entierement filaire, sinon liste vide."""
        multi = list(self._current_multi_selection or [])
        linear_roles = {"lines", "line", "linear", "element_linear"}
        if len(multi) < 2 or not all(str(it.get("role") or "") in linear_roles for it in multi):
            return []
        infos = (self._linear_export_info_for_index(int(it.get("index", -1))) for it in multi)
        return [info for info in infos if info]

    def _linear_export_path(self, fto_path: str, info: dict, multi_infos: list) -> str:
        if len(multi_infos) > 1:
            stem = self._sanitize_export_stem(os.path.splitext(os.path.basename(fto_path))[0]) or "resultats"
            file_name = f"{stem}_resultats.xlsx"
        else:
            file_name = f"{self._sanitize_export_stem(info.get('name'))}_{self._sanitize_export_stem(info.get('user_id'))}.xlsx"
        return os.path.join(os.path.dirname(fto_path), file_name)

    def _confirm_overwrite(self, path: str) -> bool:
        if not os.path.exists(path):
            return True
        return QMessageBox.question(
            self,
            tr_ui("analysis_results_export_confirm_title"),
            tr_ui("analysis_results_export_confirm_overwrite"),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) == QMessageBox.Yes

    def _save_linear_results(self, xlsx_path, info, multi_infos, case_entry):
        sheet_titles = {
            "deplacements": tr_ui("analysis_results_export_sheet_displacements"),
            "efforts": tr_ui("analysis_results_export_sheet_forces"),
            "contraintes": tr_ui("analysis_results_export_sheet_stresses"),
        }
        host = self.project_session.host.rstrip("/")
        analysis_case_id = int(case_entry.get("eid", case_entry.get("id", 0)) or 0)
        if len(multi_infos) > 1:
            eid = multi_infos[0]["eid"]
            workbook = self._multi_linear_workbook(host, multi_infos, case_entry, analysis_case_id, sheet_titles)
        else:
            eid = info.get("eid")
            payloads = read_linear_element_all_families_export(host, int(eid), analysis_case_id)
            workbook = self._single_linear_workbook(payloads, case_entry, analysis_case_id, sheet_titles)
        if workbook is None:
            self._set_analysis_results_output_message(tr_ui("analysis_results_export_no_data"))
            self.log(tr_log("results_export_no_data", eid=eid), "warn")
            return
        workbook.save(xlsx_path)
        self.log(tr_ui("analysis_results_export_workbook_success", path=xlsx_path), "ok")

    def export_analysis_results_csv(self):
        request = self._linear_export_request()
        if request is None:
            self._set_analysis_results_output_message(tr_ui("analysis_results_export_not_available"))
            return
        info, case_entry, fto_path = request
        multi_infos = self._multi_linear_export_infos()
        xlsx_path = self._linear_export_path(fto_path, info, multi_infos)
        if not self._confirm_overwrite(xlsx_path):
            return
        try:
            self._save_linear_results(xlsx_path, info, multi_infos, case_entry)
        except Exception:
            self.log(tr_log("results_export_write_error", path=xlsx_path), "error")

    def _viewer_selection_export_eids(self):
        if self.viewer is None:
            return []
        items = self.viewer.get_selected_items() or []
        if not items:
            return []
        md = self.current_model_data or {}
        role_key = {
            "lines": "line_eids", "line": "line_eids", "linear": "line_eids", "element_linear": "line_eids",
            "planars": "planar_eids", "planar": "planar_eids", "element_planar": "planar_eids",
            "support_punctual": "punctual_support_eids",
            "support_linear": "linear_support_eids",
            "support_planar": "planar_support_eids",
        }
        eids = []
        for it in items:
            key = role_key.get(str(it.get("role") or "").strip())
            if not key:
                continue
            arr = list(md.get(key, []) or [])
            idx = int(it.get("index", -1))
            if 0 <= idx < len(arr) and arr[idx] is not None:
                try:
                    eids.append(int(arr[idx]))
                except (TypeError, ValueError):
                    pass
        return eids

    def export_ifc_from_viewer(self):
        if self._ifc_worker is not None and self._ifc_worker.isRunning():
            return
        if ad_ifc_exporter is None:
            msg = tr_ui("export_ifc_module_missing")
            self.log(msg, "error")
            QMessageBox.critical(self, tr_ui("export_ifc_title"), msg)
            return

        fto_path = normalize_windows_path(_field_text(self.fto_edit))
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            tr_ui("export_ifc_title"),
            os.path.splitext(fto_path)[0] + ".ifc" if fto_path else "export.ifc",
            tr_ui("export_ifc_filter"),
        )
        if not out_path:
            return

        session = _as_session(self.project_session)
        reuse = _session_holds_file(session, fto_path)
        if not reuse and not fto_path:
            msg = tr_ui("export_ifc_no_project")
            self.log(msg, "warn")
            QMessageBox.warning(self, tr_ui("export_ifc_title"), msg)
            return

        selection_eids = self._viewer_selection_export_eids()
        self.log(_ifc_scope_message(selection_eids), "info")
        self.log(tr_log("ifc_export_module_version", version=getattr(ad_ifc_exporter, "VERSION", "?")), "info")
        self.log(tr_log("ifc_export_started", path=out_path), "info")

        export_fn, kwargs = _ifc_export_job(reuse, session, fto_path, _field_text(self.host_edit), out_path, selection_eids)
        self._ifc_worker = IfcExportWorker(export_fn, kwargs)
        self._ifc_worker.log.connect(self.log)
        self._ifc_worker.success.connect(lambda: self._on_ifc_export_success(out_path))
        self._ifc_worker.error.connect(self._on_ifc_export_error)
        self._ifc_worker.version_refused.connect(self._on_api_version_refused)
        self._ifc_worker.start()

    def _on_ifc_export_success(self, out_path):
        success_message = tr_ui("export_ifc_success", path=normalize_windows_path(out_path))
        QMessageBox.information(self, tr_ui("export_ifc_title"), success_message)

    def _on_ifc_export_error(self, details):
        self.log(tr_log("ifc_export_failed", details=details), "error")
        QMessageBox.critical(self, tr_ui("export_ifc_title"), tr_ui("export_ifc_failed", details=details))

    def export_html_from_viewer(self):
        title = tr_ui("export_html_title")
        model_data = self.current_model_data
        if model_data is None:
            QMessageBox.warning(self, title, tr_ui("export_html_no_model"))
            return
        # Les acteurs de charges ne suivent un changement de cas ou de type qu'apres leur reconstruction
        loads_pending = self.html_export_loads and (
            self._loads_worker is not None
            or (self._loads_debounce_timer is not None and self._loads_debounce_timer.isActive()))
        if self._profiles_worker is not None or loads_pending:
            QMessageBox.warning(self, title, tr_ui("export_html_busy"))
            return

        def collect(selection=None):
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                return html_export.collect_scene(
                    self.viewer, selection, loads=self.html_export_loads, grid=self.html_export_grid,
                    wire=self.html_export_wire)
            finally:
                QApplication.restoreOverrideCursor()

        try:
            scene = collect()
            if not any(e["role"] != "grid" for e in scene):
                QMessageBox.warning(self, title, tr_ui("export_html_empty"))
                return
            chosen = html_export.exportable_selection(scene, self.viewer.get_selected_items() or [])
            limit = False
            if chosen:
                answer = QMessageBox.question(
                    self, title, tr_ui("export_html_ask_selection", count=len(chosen)),
                    QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Yes,
                )
                if answer == QMessageBox.Cancel:
                    return
                limit = answer == QMessageBox.Yes
                if limit:
                    scene = collect(chosen)

            path = model_data.get("normalized_path") or ""
            stem = os.path.splitext(path)[0]
            out_path, _ = QFileDialog.getSaveFileName(
                self, title, stem + ".html" if stem else "export.html", tr_ui("export_html_filter"),
            )
            if not out_path:
                return
            # Les dialogues laissent passer les signaux : un chargement a pu remplacer le modele.
            if self.current_model_data is not model_data:
                message = tr_ui("export_html_model_changed")
                self.log(message, "warn")
                QMessageBox.warning(self, title, message)
                return
            self.log(tr_ui("export_html_scope_selection", count=len(chosen)) if limit
                     else tr_ui("export_html_scope_displayed"), "info")

            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                with open(resource_path(os.path.join("html_viewer", "viewer.bundle.js")), encoding="utf-8") as f:
                    bundle = f.read()
                payload = html_export.build_payload(
                    self.viewer, scene, model_data,
                    fit=limit,
                    title=os.path.basename(stem) or "export",
                    ui={key: tr_ui(key) for key in viewer_config.lang_fr.MSG_UI
                        if key.startswith(("html_page_", "html_type_"))},
                    colors=dict(zip(("panel", "fg", "dim", "accent", "border"), self._ribbon_colors())),
                    system_label=self._system_tree_label,
                    unchecked_systems=self._unchecked_system_eids()
                    | {html_export.load_case_node_key(eid) for eid in self._hidden_load_cases},
                    loads_root_label=tr_ui("loads_tree_root"),
                    hide_loads=self.html_export_loads and self.html_export_loads_hidden,
                    icons=self._html_view_icons(),
                )
                html_export.write_atomic(out_path, html_export.render_html(payload, bundle))
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as exc:
            message = tr_ui("export_html_failed", details=str(exc) or type(exc).__name__)
            self.log(message, "error")
            QMessageBox.critical(self, title, message)
            return

        message = tr_ui("export_html_success", path=normalize_windows_path(out_path))
        self.log(message, "info")
        QMessageBox.information(self, title, message)

    def apply_analysis_results(self):
        self.current_linear_diagram_payload = None
        selected_info = self._get_current_selected_support_info()
        current_selection = dict(self.current_analysis_selection or {})
        case_entry = self._get_selected_analysis_case_entry()
        family_key = self._get_selected_analysis_result_family_key()
        family_label = self.analysis_results_value_combo.currentText().strip() if self.analysis_results_value_combo is not None else ""
        value_key = self._get_selected_analysis_result_component_key()
        value_label = self.analysis_results_component_combo.currentText().strip() if self.analysis_results_component_combo is not None else ""
        if not selected_info or not case_entry:
            self._set_analysis_results_output_message(tr_ui("analysis_results_select_supported_element_and_case"))
            return
        role = str(selected_info.get("role") or "").strip()
        if not family_key:
            self._set_analysis_results_output_message(tr_ui("analysis_results_invalid_type"))
            return
        if role in ("lines", "line", "linear", "element_linear") and not value_key:
            self._set_analysis_results_output_message(tr_ui("analysis_results_invalid_linear_value"))
            return

        if self.viewer is not None:
            self.viewer.clear_result_diagram()
            self.viewer.clear_planar_support_result_centroid()

        analysis_case_id = int((case_entry or {}).get("eid", (case_entry or {}).get("id", 0)) or 0)
        self.current_analysis_result_family_key = family_key
        self.current_analysis_result_type_label = family_label or _analysis_result_display_label(family_key)
        self.current_analysis_result_value_label = self.current_analysis_result_type_label
        self.current_analysis_result_component_label = value_key or value_label

        # --- Sélection multiple de filaires : charger chaque élément ---
        LINEAR_ROLES = {"lines", "line", "linear", "element_linear"}
        multi = list(self._current_multi_selection or [])
        is_multi_linear = (
            len(multi) > 1
            and all(str(it.get("role") or "") in LINEAR_ROLES for it in multi)
            and role in LINEAR_ROLES
        )

        if is_multi_linear:
            # Récupérer tous les EIDs et positions des filaires sélectionnés
            all_line_eids = list((self.current_model_data or {}).get("line_eids", []) or [])
            all_lines = list((self.current_model_data or {}).get("lines", []) or [])
            all_line_props = list((self.current_model_data or {}).get("line_properties", []) or [])
            targets = []
            for it in multi:
                idx = int(it.get("index", -1))
                if 0 <= idx < len(all_line_eids) and all_line_eids[idx] is not None:
                    targets.append({
                        "index": idx,
                        "eid": int(all_line_eids[idx]),
                        "role": it.get("role"),
                    })
            if not targets:
                self._set_analysis_results_output_message(tr_ui("analysis_results_select_supported_element_and_case"))
                return
            self.analysis_results_apply_btn.setEnabled(False)
            self._set_analysis_results_output_message(tr_ui("analysis_results_loading"))
            self._multi_linear_pending = list(targets)
            self._multi_linear_params = {
                "case_id": analysis_case_id,
                "family_key": family_key,
                "value_key": value_key,
                "all_lines": all_lines,
                "all_line_props": all_line_props,
                "family_label": family_label,
                "value_label": value_label,
                "loaded_count": 0,
                "total": len(targets),
            }
            self._start_next_multi_linear_worker()
            return

        # --- Sélection unique ---
        centroid_info = None
        if self.viewer is not None and role == "support_planar":
            try:
                centroid_info = self.viewer.get_planar_support_centroid_info(int(current_selection.get("index", -1)))
            except Exception:
                centroid_info = None

        self.analysis_results_apply_btn.setEnabled(False)
        self._set_analysis_results_output_message(tr_ui("analysis_results_loading"))
        self.analysis_results_worker = LoadAnalysisResultsWorker(
            self.project_session,
            int(selected_info.get("eid")),
            analysis_case_id,
            family_key,
            role,
            value_key,
        )
        self.analysis_results_worker.success.connect(lambda payload, role=role, centroid=centroid_info: self._on_analysis_results_loaded(payload, role, centroid))
        self.analysis_results_worker.error.connect(self._on_analysis_results_error)
        self.analysis_results_worker.finished.connect(self._on_analysis_results_worker_finished)
        self.analysis_results_worker.start()

    def _start_next_multi_linear_worker(self):
        """Lance le worker pour le prochain filaire de la file multi-sélection."""
        params = self._multi_linear_params
        pending = self._multi_linear_pending
        if not pending or self.project_session is None:
            if self.analysis_results_apply_btn is not None:
                self.analysis_results_apply_btn.setEnabled(True)
            loaded = params.get("loaded_count", 0)
            total = params.get("total", 0)
            if loaded == total and total > 0:
                display_family = params.get("family_label") or _analysis_result_display_label(params.get("family_key", ""))
                display_comp = params.get("value_label") or params.get("value_key", "")
                display_title = f"{display_family} {display_comp}" if display_comp else display_family
                self._set_analysis_results_output_message(
                    tr_ui("analysis_diagrams_shown_multi", title=display_title, loaded=loaded, total=total)
                )
            return
        target = pending.pop(0)
        worker = LoadAnalysisResultsWorker(
            self.project_session,
            int(target["eid"]),
            int(params["case_id"]),
            str(params["family_key"]),
            str(target["role"]),
            str(params["value_key"]),
        )
        worker.success.connect(lambda payload, t=target: self._on_multi_linear_result_loaded(payload, t))
        worker.error.connect(lambda err: self._on_multi_linear_result_error(err))
        worker.finished.connect(lambda: self._start_next_multi_linear_worker())
        self.analysis_results_worker = worker
        worker.start()

    def _on_multi_linear_result_loaded(self, payload, target: dict):
        """Appelé quand le résultat d'un filaire en sélection multiple est chargé."""
        if not isinstance(payload, dict) or payload.get("kind") != "linear_diagram":
            return
        params = self._multi_linear_params
        params["loaded_count"] = params.get("loaded_count", 0) + 1
        series = list(payload.get("series") or [])
        if not series or self.viewer is None:
            return
        idx = int(target.get("index", -1))
        all_lines = params.get("all_lines", [])
        all_props = params.get("all_line_props", [])
        if idx < 0 or idx >= len(all_lines):
            return
        line_property = all_props[idx] if 0 <= idx < len(all_props) else {}
        unit = str(payload.get("unit") or "").strip()
        diagram_decimals = payload.get("decimals", 3)
        # Ajouter le diagramme sans effacer les précédents (add_linear_result_diagram)
        self.viewer.add_linear_result_diagram(all_lines[idx], series, str(payload.get("title") or ""), line_property, unit=unit, decimals=diagram_decimals)

    def _on_multi_linear_result_error(self, error_text: str):
        params = getattr(self, "_multi_linear_params", {})
        params["loaded_count"] = params.get("loaded_count", 0) + 1

    def _on_analysis_results_loaded(self, payload, support_role: str = "", centroid_info=None):
        role = str(support_role or (self.current_analysis_selection or {}).get("role") or "").strip()
        if isinstance(payload, dict) and payload.get("kind") == "linear_diagram":
            series = list(payload.get("series") or [])
            if self.viewer is not None:
                self.viewer.clear_result_diagram()
            if not series:
                self.current_linear_diagram_payload = None
                self._set_analysis_results_output_message(tr_ui("analysis_no_diagram_value"))
                return
            line_index = int((self.current_analysis_selection or {}).get("index", -1))
            lines = list((self.current_model_data or {}).get("lines", []) or [])
            if self.viewer is None or line_index < 0 or line_index >= len(lines):
                self.current_linear_diagram_payload = None
                self._set_analysis_results_output_message(tr_ui("analysis_diagram_element_not_found"))
                return
            line_properties = list((self.current_model_data or {}).get("line_properties", []) or [])
            line_property = line_properties[line_index] if 0 <= line_index < len(line_properties) else {}
            payload = dict(payload)
            payload["selection"] = dict(self.current_analysis_selection or {})
            self.current_linear_diagram_payload = payload
            unit = str(payload.get("unit") or "").strip()
            diagram_decimals = payload.get("decimals", 3)
            self.viewer.set_linear_result_diagram(lines[line_index], series, str(payload.get("title") or ""), line_property, unit=unit, decimals=diagram_decimals)
            max_abs = max(abs(float((entry or {}).get("value", 0.0))) for entry in series)
            suffix = f" {unit}" if unit else ""
            display_family = self.analysis_results_value_combo.currentText().strip() if self.analysis_results_value_combo is not None else _analysis_result_display_label(str(payload.get("family_label") or ""))
            display_component = self.analysis_results_component_combo.currentText().strip() if self.analysis_results_component_combo is not None else str(payload.get("value_label") or "").strip()
            display_title = f"{display_family} {display_component}" if display_component else display_family
            self._set_analysis_results_output_message(
                tr_ui("analysis_results_linear_diagram_shown", title=display_title, points=len(series), max_abs=f"{max_abs:.6g}", suffix=suffix)
            )
            return
        if self.viewer is not None and role in ("lines", "line", "linear", "element_linear"):
            self.viewer.clear_result_diagram()
        rows = list(payload or []) if isinstance(payload, list) else []
        if role == "support_planar":
            if self.viewer is not None:
                if rows and isinstance(centroid_info, dict):
                    self.viewer.show_planar_support_result_centroid(centroid_info)
                else:
                    self.viewer.clear_planar_support_result_centroid()
            if isinstance(centroid_info, dict):
                try:
                    rows.extend([
                        {"kind": "section_title", "name": tr_ui("prop_cg_coordinates")},
                        {"name": "X", "value": display_units.fmt(centroid_info.get("x"), "length")},
                        {"name": "Y", "value": display_units.fmt(centroid_info.get("y"), "length")},
                        {"name": "Z", "value": display_units.fmt(centroid_info.get("z"), "length")},
                    ])
                except Exception:
                    pass
        elif self.viewer is not None:
            self.viewer.clear_planar_support_result_centroid()
        self._render_analysis_results_rows("", rows)
    def _on_analysis_results_error(self, error_text: str):
        self.current_linear_diagram_payload = None
        if self.viewer is not None:
            self.viewer.clear_planar_support_result_centroid()
        self._set_analysis_results_output_message(tr_ui("analysis_results_read_error"))
        text = str(error_text or "").strip()
        if text:
            self.log(tr_log("log_results_read_error"), "error")
            for line in text.splitlines()[:12]:
                self.log(line, "error")

    def _on_analysis_results_worker_finished(self):
        self.analysis_results_worker = None
        self._update_analysis_results_apply_button()

    def on_viewer_selection_changed(self, selection_list: list):
        """Gestionnaire de changement de sélection.

        Reçoit une liste de dicts {"role": str, "index": int}.
        Liste vide = aucune sélection.
        """
        # Toujours refleter la selection courante : sans ca une ancienne
        # multi-selection restait active et ecrasait une selection unique
        # ulterieure au moment d'afficher les resultats.
        self._current_multi_selection = list(selection_list or [])
        self.current_linear_diagram_payload = None
        if self.viewer is not None:
            self.viewer.clear_planar_support_result_centroid()
            self.viewer.clear_result_diagram()
        if self.viewer is not None and not self.viewer.has_isolated_selection():
            self._apply_isolate_button_icon(False)

        if self.model_check.on_selection(selection_list):
            return

        # --- Aucune sélection ---
        if not selection_list:
            self.current_analysis_selection = {}
            self._update_analysis_results_value_combo({})
            self._set_properties_message(tr_ui("select_element"))
            return

        # --- Sélection unique ---
        if len(selection_list) == 1:
            selection = selection_list[0]
            self._update_analysis_results_value_combo(selection)
            role = selection.get("role")

            if role in ("lines", "line", "linear", "element_linear"):
                items = list((self.current_model_data or {}).get("line_properties", []) or [])
                index = int(selection.get("index", -1))
                if 0 <= index < len(items):
                    self._render_linear_element_properties(items[index])
                else:
                    self._set_properties_message(tr_ui("prop_no_linear"))
                return

            if role == "support_punctual":
                items = list((self.current_model_data or {}).get("punctual_support_properties", []) or [])
                index = int(selection.get("index", -1))
                if 0 <= index < len(items):
                    self._render_punctual_support_properties(items[index])
                else:
                    self._set_properties_message(tr_ui("prop_no_support_punctual"))
                return

            if role == "support_linear":
                items = list((self.current_model_data or {}).get("linear_support_properties", []) or [])
                index = int(selection.get("index", -1))
                if 0 <= index < len(items):
                    self._render_punctual_support_properties(items[index])
                else:
                    self._set_properties_message(tr_ui("prop_no_support_linear"))
                return

            if role == "support_planar":
                items = list((self.current_model_data or {}).get("planar_support_properties", []) or [])
                index = int(selection.get("index", -1))
                if 0 <= index < len(items):
                    self._render_punctual_support_properties(items[index])
                else:
                    self._set_properties_message(tr_ui("prop_no_support_planar"))
                return

            if role in ("planars", "planar", "element_planar"):
                items = list((self.current_model_data or {}).get("planar_properties", []) or [])
                index = int(selection.get("index", -1))
                if 0 <= index < len(items):
                    self._render_planar_element_properties(items[index])
                else:
                    self._set_properties_message(tr_ui("prop_no_planar"))
                return

            if role == "load_areas":
                items = list((self.current_model_data or {}).get("load_area_properties", []) or [])
                index = int(selection.get("index", -1))
                if 0 <= index < len(items):
                    self._render_load_area_properties(items[index])
                else:
                    self._set_properties_message(tr_ui("prop_no_load_area"))
                return

            if role == "punctual_load":
                loads = list((self.current_model_data or {}).get("punctual_loads", []) or [])
                index = int(selection.get("index", -1))
                if 0 <= index < len(loads):
                    self._render_load_properties("punctual_load", loads[index])
                else:
                    self._set_properties_message(tr_ui("prop_no_punctual_load"))
                return

            if role == "linear_load":
                loads = list((self.current_model_data or {}).get("linear_loads", []) or [])
                index = int(selection.get("index", -1))
                if 0 <= index < len(loads):
                    self._render_load_properties("linear_load", loads[index])
                else:
                    self._set_properties_message(tr_ui("prop_no_linear_load"))
                return

            if role == "planar_load":
                loads = list((self.current_model_data or {}).get("planar_loads", []) or [])
                index = int(selection.get("index", -1))
                if 0 <= index < len(loads):
                    self._render_load_properties("planar_load", loads[index])
                else:
                    self._set_properties_message(tr_ui("prop_no_planar_load"))
                return

            self._set_properties_message(tr_ui("properties_available_hint"))
            return

        # --- Sélection multiple (len >= 2) ---
        count = len(selection_list)
        roles = set(item.get("role") for item in selection_list)

        # Déterminer si homogène : tous "lines" / tous "planars" / tous supports identiques
        LINEAR_ROLES = {"lines", "line", "linear", "element_linear"}
        PLANAR_ROLES = {"planars", "planar", "element_planar"}
        all_roles_normalized = set()
        for r in roles:
            if r in LINEAR_ROLES:
                all_roles_normalized.add("lines")
            elif r in PLANAR_ROLES:
                all_roles_normalized.add("planars")
            else:
                all_roles_normalized.add(r)

        is_homogeneous = len(all_roles_normalized) == 1
        unified_role = next(iter(all_roles_normalized)) if is_homogeneous else None

        # Panneau Propriétés : toujours "sélection multiple"
        self._set_properties_message(tr_ui("multi_select_properties_unavailable"))
        # Résultats d'analyse : seulement si homogène filaires
        if is_homogeneous and unified_role == "lines":
            # Utiliser le premier item pour les combos (les résultats seront chargés et superposés)
            first = selection_list[0]
            self._update_analysis_results_value_combo(first)
            self.current_analysis_selection = dict(first)
            self._set_analysis_results_output_message(tr_ui("multi_select_results_linear_hint"))
        else:
            # Hétérogène ou non-filaire : griser les résultats
            self._update_analysis_results_value_combo({})
            self.current_analysis_selection = {}
            self._set_analysis_results_output_message(tr_ui("multi_select_results_heterogeneous"))

    def _install_view_shortcuts(self):
        if self.shortcut_view_front_back is not None:
            return

        def bind(shortcut_attr: str, key_sequence: str, handler):
            shortcut = QShortcut(QKeySequence(key_sequence), self)
            shortcut.setContext(Qt.ApplicationShortcut)
            shortcut.activated.connect(handler)
            setattr(self, shortcut_attr, shortcut)

        bind("shortcut_view_front_back", "Alt+&", self.viewer_front_back_proxy)
        bind("shortcut_view_left_right", "Alt+é", self.viewer_left_right_proxy)
        bind("shortcut_view_top_bottom", 'Alt+"', self.viewer_top_bottom_proxy)
        bind("shortcut_view_iso", "Alt+'", self.viewer_iso_proxy)

    def show_viewer_context_menu(self):
        if self.viewer is None or self.current_model_data is None:
            return
        menu = QMenu(self)
        has_sel = bool(self.viewer.get_selected_items())

        def add(text, btn_or_fn):
            fn = btn_or_fn.click if hasattr(btn_or_fn, "click") else btn_or_fn
            act = menu.addAction(text, fn)
            if hasattr(btn_or_fn, "isEnabled"):
                act.setEnabled(btn_or_fn.isEnabled())

        clip_key = "ctx_clip_off" if self.viewer.is_clip_box_active() else "ctx_clip_on"
        if has_sel:
            iso_key = "ctx_unisolate" if self.viewer.has_isolated_selection() else "ctx_isolate"
            add(tr_ui(iso_key), self.isolate_btn)
            add(tr_ui("ctx_invert"), self.invert_btn)
            add(tr_ui("ctx_clear_selection"), self.viewer.clear_selection)
            add(tr_ui("ctx_zoom_selection"), self.viewer.zoom_to_selection)
            add(tr_ui(clip_key + "_selection"), self.clip_btn)
        else:
            if self.viewer.has_isolated_selection():
                add(tr_ui("ctx_unisolate"), self.cancel_isolation)
            add(tr_ui("ctx_fit"), self.fit_btn)
            add(tr_ui("ctx_iso"), self.view_iso_btn)
            add(tr_ui(clip_key), self.clip_btn)
            add(tr_ui("ctx_flight"), self.flight_btn)
            add(tr_ui("ctx_window_select"), self.window_select_btn)
            add(tr_ui("ctx_zoom_window"), self.zoom_window_btn)
            add(tr_ui("ctx_png"), self.camera_btn)
        menu.exec(QCursor.pos())

    def viewer_fit_proxy(self):
        if self.viewer:
            self.viewer.fit_view()

    def viewer_front_back_proxy(self):
        if not self.viewer:
            return
        if self._front_is_back:
            self.viewer.set_front_view()
        else:
            self.viewer.set_back_view()
        self._front_is_back = not self._front_is_back

    def viewer_left_right_proxy(self):
        if not self.viewer:
            return
        if self._left_is_right:
            self.viewer.set_left_view()
        else:
            self.viewer.set_right_view()
        self._left_is_right = not self._left_is_right

    def viewer_top_bottom_proxy(self):
        if not self.viewer:
            return
        if self._top_is_bottom:
            self.viewer.set_top_view()
        else:
            self.viewer.set_bottom_view()
        self._top_is_bottom = not self._top_is_bottom

    def viewer_iso_proxy(self):
        if self.viewer:
            self.viewer.set_isometric_view()

    def _extract_filter_choices(self, model_data: dict):
        line_props = list((model_data or {}).get("line_properties", []) or [])
        planar_props = list((model_data or {}).get("planar_properties", []) or [])
        sections = sorted({str((p or {}).get("section", "N/A")) for p in line_props})
        thicknesses = sorted({str((p or {}).get("thickness", "N/A")) for p in planar_props})
        materials = sorted({str((p or {}).get("material", "N/A")) for p in (line_props + planar_props)})

        section_counts: dict = {}
        for p in line_props:
            k = str((p or {}).get("section", "N/A"))
            section_counts[k] = section_counts.get(k, 0) + 1

        thickness_counts: dict = {}
        for p in planar_props:
            k = str((p or {}).get("thickness", "N/A"))
            thickness_counts[k] = thickness_counts.get(k, 0) + 1

        material_counts: dict = {}
        for p in (line_props + planar_props):
            k = str((p or {}).get("material", "N/A"))
            material_counts[k] = material_counts.get(k, 0) + 1

        return sections, thicknesses, materials, section_counts, thickness_counts, material_counts

    def open_scene_light_dialog(self):
        if self.viewer is None:
            return
        if self._scene_light_dialog is None:
            self._scene_light_dialog = SceneLightDialog(self.viewer, self)
        self._scene_light_dialog.show()
        self._scene_light_dialog.raise_()
        self._scene_light_dialog.activateWindow()

    def open_filter_dialog(self):
        if self.current_model_data is None or self.viewer is None:
            return
        dlg = FilterDialog(
            self.current_sections,
            self.current_thicknesses,
            self.current_materials,
            self.selected_sections,
            self.selected_thicknesses,
            self.selected_materials,
            self.filter_dialog_tab_index,
            self,
            section_counts=self.current_section_counts,
            thickness_counts=self.current_thickness_counts,
            material_counts=self.current_material_counts,
        )
        if dlg.exec() == QDialog.Accepted:
            sections, thicknesses, materials = dlg.get_values()
            self.filter_dialog_tab_index = dlg.get_active_tab_index()
            self.selected_sections = set(str(v) for v in sections)
            self.selected_thicknesses = set(str(v) for v in thicknesses)
            self.selected_materials = set(str(v) for v in materials)
            self.viewer.set_structural_filters(self.selected_sections, self.selected_thicknesses, self.selected_materials, rebuild_profiles=False)
            self._update_display_checkboxes()
            self._refresh_mesh_display()
            self._refresh_profiles_if_needed()

    def clear_structural_filters(self):
        if self.current_model_data is None or self.viewer is None:
            return
        self.selected_sections = set(self.current_sections)
        self.selected_thicknesses = set(self.current_thicknesses)
        self.selected_materials = set(self.current_materials)
        self.viewer.set_structural_filters(self.selected_sections, self.selected_thicknesses, self.selected_materials, rebuild_profiles=False)
        self._update_display_checkboxes()
        self._refresh_mesh_display()
        self._refresh_profiles_if_needed()

    def _make_isolate_icon(self, active: bool):
        """Icone isoler (SVG). Couleur : accent si actif, sinon adaptee au theme."""
        import base64
        raw_svg = base64.b64decode(''.join(self._SVG_VECTOR_DATA["isoler"]))
        if active:
            accent = ACCENT if isinstance(ACCENT, str) and ACCENT.startswith("#") else "#2F6FDB"
            raw_svg = raw_svg.replace(b'stroke="#000000"', f'stroke="{accent}"'.encode())
        elif getattr(self, 'theme_name', DEFAULT_THEME) == 'dark':
            raw_svg = raw_svg.replace(b'stroke="#000000"', b'stroke="#ffffff"')
        pm = QPixmap()
        pm.loadFromData(raw_svg)
        if pm.isNull():
            pm = QPixmap(32, 32)
            pm.fill(Qt.transparent)
        return QIcon(pm)

    def _apply_isolate_button_icon(self, active: bool):
        if self.isolate_btn is None:
            return
        self.isolate_btn.setIcon(self._make_isolate_icon(bool(active)))
        self.isolate_btn.setIconSize(QSize(24, 24))
        self.isolate_btn.setChecked(bool(active))
        self.isolate_btn.setToolTip(tr_ui("tooltip_isolation_active") if active else tr_ui("tooltip_isolate"))

    def save_vtk_screenshot(self):
        """Enregistre la vue graphique VTK en PNG a cote du fichier .fto ouvert.

        Le nom est celui du fichier ouvert, indice _1, _2, ... sans jamais
        ecraser une image deja presente.
        """
        if self.viewer is None:
            return
        fto_path = normalize_windows_path(self.fto_edit.text().strip()) if self.fto_edit is not None else ""
        if fto_path:
            out_dir = os.path.dirname(fto_path) or os.getcwd()
            base = os.path.splitext(os.path.basename(fto_path))[0]
        else:
            out_dir = os.getcwd()
            base = "capture"

        index = 1
        while True:
            candidate = os.path.join(out_dir, f"{base}_{index}.png")
            if not os.path.exists(candidate):
                break
            index += 1

        try:
            if self.png_export_mode == "multiplier":
                self.viewer.save_screenshot(candidate, scale=self.png_export_scale)
            else:
                self.viewer.save_screenshot(candidate, target_size=PNG_EXPORT_RESOLUTIONS[self.png_export_mode])
        except Exception as exc:
            self.log(tr_log("screenshot_failed", details=str(exc)))
            return
        self.log(tr_log("screenshot_saved", path=candidate))

    @staticmethod
    def _normalize_selection_items(items):
        """Ensemble (role, index) normalisé pour comparer deux sélections."""
        result = set()
        for it in (items or []):
            if not isinstance(it, dict):
                continue
            role = str(it.get("role") or "").strip()
            try:
                index = int(it.get("index", -1))
            except (TypeError, ValueError):
                index = -1
            if role and index >= 0:
                result.add((role, index))
        return result

    def on_window_select_toggled(self, checked: bool):
        if self.viewer is not None:
            self.viewer.set_window_select_mode(bool(checked))

    def on_zoom_window_toggled(self, checked: bool):
        if self.viewer is not None:
            self.viewer.set_zoom_window_mode(bool(checked))

    def on_flight_toggled(self, checked: bool):
        if self.viewer is not None:
            self.viewer.set_flight_mode(bool(checked))

    def on_clip_toggled(self, checked: bool):
        if self.viewer is not None:
            self.viewer.set_clip_box_active(checked)

    def _sync_clip_button(self, active: bool):
        if self.clip_btn is not None and self.clip_btn.isChecked() != active:
            self.clip_btn.blockSignals(True)
            self.clip_btn.setChecked(active)
            self.clip_btn.blockSignals(False)
        if self.frame_btn is not None:
            self.frame_btn.setEnabled(active)

    def on_clip_frame_toggled(self, checked: bool):
        if self.viewer is not None:
            self.viewer.set_clip_box_frame_visible(checked)

    def open_clip_margin_dialog(self):
        value, ok = QInputDialog.getDouble(
            self, tr_ui("clip_box_margin_title"), tr_ui("clip_box_margin_label"),
            self.viewer.get_clip_box_margin(), 0.0, 50.0, 1,
        )
        if ok:
            self.viewer.set_clip_box_margin(value)
            self.save_config()

    def on_minimap_toggled(self, checked: bool):
        if self.viewer is not None:
            self.viewer.set_minimap_visible(checked)
        if not self._suspend_config_save:
            self.save_config()

    _ROLE_COUNT_KEYS = {
        "lines": "selection_count_lines",
        "planars": "selection_count_planars",
        "load_areas": "selection_count_load_areas",
        "support_punctual": "selection_count_support_punctual",
        "support_linear": "selection_count_support_linear",
        "support_planar": "selection_count_support_planar",
        "punctual_load": "selection_count_punctual_load",
        "linear_load": "selection_count_linear_load",
        "planar_load": "selection_count_planar_load",
        "imposed_displacement": "selection_count_imposed_displacement",
    }

    def _log_items_summary(self, header_key: str, items: list) -> bool:
        counts = {}
        for it in (items or []):
            role = str((it or {}).get("role") or "")
            counts[role] = counts.get(role, 0) + 1
        body = [
            "  - " + tr_ui(key, count=counts[role])
            for role, key in self._ROLE_COUNT_KEYS.items()
            if counts.get(role)
        ]
        if not body:
            return False
        self.log(tr_ui(header_key), "info")
        for line in body:
            self.log(line, "info")
        return True

    def on_invert_selection(self):
        if self.viewer is None:
            return
        items = self.viewer.invert_selection()
        if items is not None:
            self._log_selection_summary(items)

    def _log_selection_summary(self, items: list):
        if not self._log_items_summary("selection_summary_header", items):
            self.log(tr_ui("selection_summary_none"), "info")

    def _sync_window_select_button(self, active: bool):
        _set_checked_silently(self.window_select_btn, active)

    def on_measure_toggled(self, mode: str, checked: bool):
        if self.viewer is not None:
            self.viewer.set_measure_mode(mode if checked else None)

    def _sync_measure_buttons(self, mode: str):
        for btn, m in ((self.measure_distance_btn, "distance"), (self.measure_angle_btn, "angle")):
            _set_checked_silently(btn, mode == m)
        if getattr(self, "ribbon", None) is not None:
            self.ribbon.bridge.refresh()  # blockSignals : le ruban ne sait pas que l'etat a change

    def _sync_zoom_window_button(self, active: bool):
        _set_checked_silently(self.zoom_window_btn, active)

    def _sync_flight_button(self, active: bool):
        _set_checked_silently(self.flight_btn, active)

    def _on_flight_mode_shortcut_guard(self, active: bool):
        # Empeche les raccourcis de QAction (Ctrl+Q, Alt+S/W, ...) de se
        # declencher pendant que le focus est dans la vue 3D en mode Navigation,
        # ou ils entrent en collision avec les touches de deplacement/modificateurs.
        widget = self.viewer.vtk_widget
        if active:
            widget.installEventFilter(self)
        else:
            widget.removeEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.ShortcutOverride and obj is self.viewer.vtk_widget:
            event.accept()
            return True
        # Qt traite Tab comme navigation de focus avant keyPressEvent : on
        # l'intercepte ici pour le cycle de selection (sinon le focus saute
        # vers un champ texte).
        if event.type() == QEvent.KeyPress and obj is self.viewer.vtk_widget and event.key() == Qt.Key_Tab:
            self.viewer._cycle_selection(bool(event.modifiers() & Qt.ControlModifier))
            return True
        return super().eventFilter(obj, event)

    def cancel_isolation(self):
        self.viewer.set_isolated_selection(None, rebuild_profiles=False)
        self._apply_isolate_button_icon(False)
        self.log(tr_ui("isolation_summary_cleared"), "info")
        self._update_display_checkboxes()
        self._refresh_mesh_display()
        self._refresh_profiles_if_needed()

    def toggle_isolation(self):
        if self.current_model_data is None or self.viewer is None:
            self._apply_isolate_button_icon(False)
            return

        # Récupérer tous les items sélectionnés
        selected_items = self.viewer.get_selected_items() if self.viewer is not None else []
        if not selected_items:
            # Repli sur current_analysis_selection si aucune sélection viewer active
            selection = dict(self.current_analysis_selection or {})
            role = str(selection.get("role") or "").strip()
            index = int(selection.get("index", -1))
            if role and index >= 0:
                selected_items = [{"role": role, "index": index}]

        if self.viewer.has_isolated_selection():
            current = self._normalize_selection_items(selected_items)
            isolated = self._normalize_selection_items(self.viewer.get_isolated_selection())
            if not current or current == isolated:
                # Sélection inchangée ou vide → annuler l'isolation
                self.viewer.set_isolated_selection(None, rebuild_profiles=False)
                self._apply_isolate_button_icon(False)
                self.log(tr_ui("isolation_summary_cleared"), "info")
            else:
                # Sélection différente → isoler les éléments actuellement sélectionnés
                self.viewer.set_isolated_selection(selected_items, rebuild_profiles=False)
                self._apply_isolate_button_icon(True)
                self._log_items_summary("isolation_summary_header", selected_items)
            self._update_display_checkboxes()
            self._refresh_mesh_display()
            self._refresh_profiles_if_needed()
            return

        # Pas d'isolation active → isoler la sélection courante
        if not selected_items:
            self._set_analysis_results_output_message(tr_ui("isolation_select_element_first"))
            self._apply_isolate_button_icon(False)
            return
        # Passer la liste complète — set_isolated_selection accepte une list
        self.viewer.set_isolated_selection(selected_items, rebuild_profiles=False)
        self._apply_isolate_button_icon(True)
        self._log_items_summary("isolation_summary_header", selected_items)
        self._update_display_checkboxes()
        self._refresh_profiles_if_needed()
        self._refresh_mesh_display()

    def on_analysis_scale_changed(self, value: float):
        if self.viewer is not None:
            self.viewer.set_linear_result_scale_factor(value)
        if self.analysis_results_scale_spin is not None:
            self.analysis_results_scale_spin.setToolTip(tr_ui("tooltip_analysis_diagram_scale", value=f"{float(value):.1f}"))
        self._refresh_current_linear_diagram()

    def _refresh_current_linear_diagram(self):
        payload = self.current_linear_diagram_payload if isinstance(self.current_linear_diagram_payload, dict) else None
        if not payload or payload.get("kind") != "linear_diagram":
            return
        selection = dict(payload.get("selection") or {})
        line_index = int(selection.get("index", -1))
        lines = list((self.current_model_data or {}).get("lines", []) or [])
        if self.viewer is None or line_index < 0 or line_index >= len(lines):
            return
        line_properties = list((self.current_model_data or {}).get("line_properties", []) or [])
        line_property = line_properties[line_index] if 0 <= line_index < len(line_properties) else {}
        series = list(payload.get("series") or [])
        if not series:
            self.viewer.clear_result_diagram()
            return
        unit = str(payload.get("unit") or "").strip()
        diagram_decimals = payload.get("decimals", 3)
        self.viewer.set_linear_result_diagram(lines[line_index], series, str(payload.get("title") or ""), line_property, unit=unit, decimals=diagram_decimals)

    def _format_display_checkbox_text(self, key, count=None):
        label = tr_ui(key)
        if count is None:
            return label
        return f"{label} ({count})"

    def _update_display_checkboxes(self):
        counts = self.viewer.get_display_counts()
        self.chk_lines.setText(self._format_display_checkbox_text("show_lines", counts["lines"]))
        self.chk_planars.setText(self._format_display_checkbox_text("show_planars", counts["planars"]))
        self.chk_load_areas.setText(self._format_display_checkbox_text("show_load_areas", counts["load_areas"]))
        self.chk_support_punctual.setText(self._format_display_checkbox_text("show_support_punctual", counts["support_punctual"]))
        self.chk_support_linear.setText(self._format_display_checkbox_text("show_support_linear", counts["support_linear"]))
        self.chk_support_planar.setText(self._format_display_checkbox_text("show_support_planar", counts["support_planar"]))
        self.chk_marker.setText(tr_ui("show_marker"))
        self.chk_grid.setText(tr_ui("show_grid"))
        # chk_punctual_loads : libellé avec compteur
        if self.chk_punctual_loads is not None:
            n = counts.get("punctual_loads", 0)
            self.chk_punctual_loads.setText(self._format_display_checkbox_text("show_punctual_loads", n))
        if self.chk_linear_loads is not None:
            n = counts.get("linear_loads", 0)
            self.chk_linear_loads.setText(self._format_display_checkbox_text("show_linear_loads", n))
        if self.chk_planar_loads is not None:
            n = counts.get("planar_loads", 0)
            self.chk_planar_loads.setText(self._format_display_checkbox_text("show_planar_loads", n))
        # Le maillage n'est disponible que si le fichier chargé possède des résultats.
        has_results = bool(self.current_model_has_analysis_results)
        if self.chk_mesh is not None:
            self.chk_mesh.setEnabled(has_results)

    def _refresh_mesh_display(self):
        """Reconstruit le maillage VTK pour ne montrer que les éléments visibles.

        N'est appelé que si la case 'Afficher le maillage' est cochée et que
        des données FEM sont disponibles. Sans effet sinon.
        """
        if self.viewer is None:
            return
        if self.chk_mesh is None or not self.chk_mesh.isChecked():
            return
        if not self._fem_nodes or not self._fem_connectivity_by_eid:
            return
        self.viewer.refresh_mesh(self._fem_nodes, self._fem_connectivity_by_eid)

    def clear_log(self):
        self.log_edit.clear()

    def _set_load_progress(self, value: int, message: str = ""):
        value = max(0, min(100, int(value)))
        if self.load_progress_bar is not None:
            self.load_progress_bar.setValue(value)
            self.load_progress_bar.setFormat(f"{value} %")
        if self.load_progress_label is not None:
            self.load_progress_label.setText(message or tr_ui("loading"))

    def on_load_progress(self, value: int, message: str):
        if self.load_progress_container is not None:
            self.load_progress_container.setVisible(True)
        self._set_load_progress(value, message)

    def _update_transparency_controls_state(self):
        mode = self.cmb_display_mode.currentData() if self.cmb_display_mode else None
        enabled = mode not in ("full", "profiles_full", "profiles_wire")
        if self.transparency_slider is not None:
            self.transparency_slider.setEnabled(enabled)
        if self.transparency_value_label is not None:
            color = FG_DIM if enabled else BORDER
            self.transparency_value_label.setStyleSheet(f"color:{color}; min-width:48px;")

        # "Transparence profilés" : actif uniquement en Profilés + Faces cachées
        profiles_enabled = (mode == "profiles_hidden")
        if self.profiles_transparency_slider is not None:
            self.profiles_transparency_slider.setEnabled(profiles_enabled)
        if self.profiles_transparency_value_label is not None:
            color = FG_DIM if profiles_enabled else BORDER
            self.profiles_transparency_value_label.setStyleSheet(f"color:{color}; min-width:48px;")

        # "Couleurs par section" : sans effet en Filaire 3D (gris uniforme)
        if self.chk_color_by_section is not None:
            self.chk_color_by_section.setEnabled(mode != "profiles_wire")

        # "Épaisseur des surfaciques" : actif uniquement en mode Profilés (+ ...)
        if self.chk_planar_thickness is not None:
            self.chk_planar_thickness.setEnabled(mode in _PROFILE_MODES)

    def _update_api_button_state(self):
        running = bool(self.api_server_process and self.api_server_process.poll() is None)
        if not running:
            self.api_server_process = None
            self.api_server_started_by_viewer = False
        if self.api_on_btn is None:
            return
        self.api_on_btn.setIcon(self._make_api_icon("api_on", dim=not running))
        self.api_off_btn.setIcon(self._make_api_icon("api_off", dim=running))
        self.api_restart_btn.setIcon(self._make_api_icon("api_restart", dim=not running))
        self.api_restart_btn.setEnabled(running)
        for btn, active in ((self.api_on_btn, running), (self.api_off_btn, not running)):
            btn.setProperty("stateActive", active)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._update_load_btn_state()
        if getattr(self, "ribbon", None) is not None:
            self.ribbon.bridge.refresh_icons()  # icones attenuees et etat actif

    def apply_language(self, code: str) -> None:
        if code not in LANGUAGES:
            return
        self._pending_language = code
        self.save_config()
        QMessageBox.information(self, tr_ui("menu_language"), tr_ui("language_restart_required"))

    def apply_theme(self, theme_name: str):
        self.theme_name = theme_name if theme_name in QT_MATERIAL_THEMES else DEFAULT_THEME
        set_active_theme(self.theme_name)

        # Apply qt-material stylesheet
        theme_file = QT_MATERIAL_THEMES.get(self.theme_name, QT_MATERIAL_THEMES[DEFAULT_THEME])
        apply_stylesheet(self.app_ref, theme=theme_file, extra={
            'font_family': 'Be Vietnam Pro',
            'font_size': '13px',
            'density_scale': '-1',
            **QT_MATERIAL_EXTRA_COLORS[self.theme_name],
        })
        # Surcharge compacte pour QMenu (extra['QMenu'] non fiable sur tous les OS)
        self.app_ref.setStyleSheet(
            self.app_ref.styleSheet() +
            f"""
            QMenu {{
                margin: 10px;
                border-radius: 8px;
            }}
            QToolTip {{
                margin: 6px;
                padding: 2px 4px;
                border: 1px solid {BORDER};
                border-radius: 8px;
                background-color: {PANEL};
                color: {FG};
                font-family: "Be Vietnam Pro";
                font-size: 10pt;
            }}
            QMenu::item {{
                padding: -2px 12px -2px 8px;
                min-height: 18px;
            }}
            QMenu::separator {{
                height: 1px;
                margin: 2px 6px;
            }}
            QPushButton, QTabBar, QGroupBox, QDockWidget, QToolBox::tab, QHeaderView::section {{
                text-transform: none;
            }}
            QCheckBox::indicator, QGroupBox::indicator, QListView::indicator, QTableView::indicator, QTreeView::indicator {{
                width: 16px;
                height: 16px;
            }}
            QPushButton {{
                border-radius: 6px;
            }}
            QGroupBox {{
                border: 2px solid {ACCENT};
                border-radius: 6px;
            }}
            QGroupBox::title {{
                color: {ACCENT};
                font-weight: bold;
            }}
            """
        )

        # Re-apply our custom tweaks on top
        self._apply_style()
        self._refresh_toolbar_icons()
        self._refresh_action_icons()
        self._refresh_ribbon_theme()

        if self.transparency_value_label is not None:
            self.transparency_value_label.setStyleSheet(f"color:{FG_DIM}; min-width:48px;")
        if self.load_progress_label is not None:
            self.load_progress_label.setStyleSheet(f"color:{FG_DIM};")

        for card in self.findChildren(Card):
            card.apply_theme()

        if self.viewer is not None:
            self.viewer.apply_theme()

        self._update_transparency_controls_state()
        self._update_api_button_state()
        if self.act_theme_dark is not None:
            self.act_theme_dark.setChecked(self.theme_name == "dark")
        if self.act_theme_light is not None:
            self.act_theme_light.setChecked(self.theme_name == "light")

        if self.current_model_data is not None:
            self._render_results(self.current_model_data)
        if not self._suspend_config_save:
            self.save_config()


    def open_configuration_dialog(self):
        dlg = ApiServerConfigDialog(self.api_server_exe, self)
        if dlg.exec() == QDialog.Accepted:
            self.api_server_exe = dlg.get_value()
            self.save_config()

    def open_api_url_dialog(self):
        current = self.api_host or DEFAULT_HOST
        dlg = ApiUrlConfigDialog(current, self)
        if dlg.exec() == QDialog.Accepted:
            new_url = dlg.get_value() or DEFAULT_HOST
            self.api_host = new_url
            if getattr(self, "host_edit", None) is not None:
                self.host_edit.setText(new_url)
            self.save_config()
            self.log(tr_log("api_url_loaded", url=new_url))

    def open_png_export_dialog(self):
        dlg = PngExportConfigDialog(self.png_export_mode, self.png_export_scale, self)
        if dlg.exec() != QDialog.Accepted:
            return
        self.png_export_mode = dlg.get_mode()
        self.png_export_scale = dlg.get_scale()
        self.save_config()
        label = tr_ui("png_export_mode_multiplier") if self.png_export_mode == "multiplier" else tr_ui(f"png_export_mode_{self.png_export_mode}")
        self.log(tr_log("png_export_mode_set", label=label))

    def open_html_export_dialog(self):
        dlg = HtmlExportOptionsDialog(
            self.html_export_loads, self.html_export_loads_hidden, self.html_export_grid, self.html_export_wire, self)
        if dlg.exec() != QDialog.Accepted:
            return
        self.html_export_loads = dlg.get_loads()
        self.html_export_loads_hidden = dlg.get_loads_hidden()
        self.html_export_grid = dlg.get_grid()
        self.html_export_wire = dlg.get_wire()
        self.save_config()

    def open_units_dialog(self):
        dlg = UnitsDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        for kind, (unit_label, dec) in dlg.get_values().items():
            display_units.set_unit(kind, unit_label)
            display_units.set_decimals(kind, dec)
        self.save_config()
        self._refresh_after_units_change()

    def _refresh_after_units_change(self):
        _refresh_measure_units(self.viewer)
        md = self.current_model_data
        if not isinstance(md, dict):
            return
        if not rebuild_properties_and_takeoff(md):
            # Cache d'objets bruts absent (modele charge par une version anterieure) :
            # repli sur le rechargement complet.
            if self.fto_edit is not None and self.fto_edit.text().strip():
                self.load_model()
            return
        # Ne pas toucher aux filtres structurels ni a la visibilite ici : le
        # viewer garde en interne les proprietes formatees avec l'ancienne unite,
        # donc re-deriver l'ensemble des epaisseurs selectionnees masquerait tous
        # les surfaciques (aucune correspondance ancien/nouveau libelle) sans
        # possibilite de les reactiver.
        self._render_results(md)
        if self.viewer is not None and not self.model_check.on_units_changed():
            selection = self.viewer.get_selected_items()
            if selection:
                self.on_viewer_selection_changed(selection)

    def open_calc_ef_dialog(self):
        try:
            current = int(self.calc_ef_timeout)
        except (TypeError, ValueError):
            current = DEFAULT_CALC_EF_TIMEOUT
        current = max(0, min(CALC_EF_TIMEOUT_MAX, current))
        value, ok = QInputDialog.getInt(
            self,
            tr_ui("calc_ef_dialog_title"),
            tr_ui("calc_ef_dialog_label"),
            current,
            0,
            CALC_EF_TIMEOUT_MAX,
            60,
        )
        if not ok:
            return
        self.calc_ef_timeout = int(value)
        self.save_config()
        label = f"{value} s" if value > 0 else tr_ui("label_unlimited")
        self.log(tr_log("calc_ef_timeout_set", value=label), "info")

    def launch_analysis_from_viewer(self):
        if not _calculation_wanted(self):
            return

        fto_path = normalize_windows_path(_field_text(self.fto_edit))
        host = _api_host(_field_text(self.host_edit))
        session = _as_session(self.project_session)
        reuse = _session_holds_file(session, fto_path)
        if not reuse and not _calc_file_ready(self, fto_path):
            return

        self._calc_launch_fto = fto_path or _session_file(session)
        self._calc_reload_fto = ""

        if self.side_tabs is not None:
            self._activate_side_tab(0)

        self.calc_btn.setEnabled(False)
        self.load_btn.setEnabled(False)
        self._start_calc_timer()

        self.calc_worker = LaunchAnalysisWorker(host, fto_path, self.calc_ef_timeout, reuse)
        self.calc_worker.log.connect(self.log)
        self.calc_worker.success.connect(self._on_calc_success)
        self.calc_worker.error.connect(self._on_calc_error)
        self.calc_worker.version_refused.connect(self._on_api_version_refused)
        self.calc_worker.finished.connect(self._on_calc_finished)
        self.calc_worker.start()

    def _start_calc_timer(self):
        self._calc_start_ts = time.monotonic()
        if self.load_progress_container is not None:
            self.load_progress_container.setVisible(True)
        if self.load_progress_bar is not None:
            self.load_progress_bar.setRange(0, 0)
            self.load_progress_bar.setFormat("")
        self._update_calc_timer_label()
        if self._calc_elapsed_timer is None:
            self._calc_elapsed_timer = QTimer(self)
            self._calc_elapsed_timer.setInterval(1000)
            self._calc_elapsed_timer.timeout.connect(self._update_calc_timer_label)
        self._calc_elapsed_timer.start()

    def _update_calc_timer_label(self):
        if self.load_progress_label is not None:
            elapsed = time.monotonic() - self._calc_start_ts
            self.load_progress_label.setText(tr_ui("calc_ef_timer", elapsed=_fmt_hms(elapsed)))

    def _stop_calc_timer(self):
        if self._calc_elapsed_timer is not None:
            self._calc_elapsed_timer.stop()
        if self.load_progress_bar is not None:
            self.load_progress_bar.setRange(0, 100)
            self.load_progress_bar.setValue(0)
            self.load_progress_bar.setFormat("0 %")
        if self.load_progress_container is not None:
            self.load_progress_container.setVisible(False)

    def _on_calc_success(self, ok: bool, elapsed: float):
        if ok:
            self.log(tr_log("calc_ef_success", elapsed=_fmt_hms(elapsed)), "ok")
            self._calc_reload_fto = self._calc_launch_fto
        else:
            self.log(tr_log("calc_ef_failed_data", elapsed=_fmt_hms(elapsed)), "error")

    def _on_calc_error(self, details: str):
        self.log(tr_log("calc_ef_error", details=details), "error")

    def _on_calc_finished(self):
        self._stop_calc_timer()
        self._refresh_calc_button()
        self.load_btn.setEnabled(True)
        self.calc_worker = None

        reload_fto = self._calc_reload_fto
        self._calc_reload_fto = ""
        if reload_fto and os.path.isfile(reload_fto):
            self.log(tr_log("calc_ef_reload"), "info")
            if self.fto_edit is not None:
                self.fto_edit.setText(reload_fto)
            self._pending_expect_results = True
            self.load_model()

    def open_controls_dialog(self):
        ControlsDialog(self).exec()

    def open_about_dialog(self):
        dlg = AboutDialog(self)
        dlg.exec()

    def start_api_server(self):
        if self.api_server_process and self.api_server_process.poll() is None:
            return
        exe_path = normalize_windows_path(self.api_server_exe)
        self.api_server_exe = exe_path

        if not exe_path or not os.path.isfile(exe_path):
            self.log(tr_err("api_server_exe_not_found", path=exe_path), "error")
            QMessageBox.warning(self, tr_ui("menu_configuration"), tr_err("api_server_exe_not_found", path=exe_path))
            return

        try:
            self.log(tr_log("api_server_starting", path=exe_path), "info")
            self.api_server_process = subprocess.Popen([exe_path, "/console"], cwd=os.path.dirname(exe_path) or None)
            self.api_server_started_by_viewer = True
            self._update_api_button_state()
            self.log(tr_log("api_server_started"), "ok")
            self.check_licence_after_api_start()
        except Exception as e:
            details = str(e).strip() or e.__class__.__name__
            self.log(tr_err("api_server_start_failed", details=details), "error")
            QMessageBox.critical(self, tr_ui("menu_configuration"), tr_err("api_server_start_failed", details=details))

    def stop_api_server(self, log_on_success: bool = True):
        try:
            if self.api_server_process and self.api_server_process.poll() is None:
                self.api_server_process.terminate()
                try:
                    self.api_server_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.api_server_process.kill()
                if log_on_success:
                    self.log(tr_log("api_server_stopped"), "ok")
        finally:
            self.api_server_process = None
            self.api_server_started_by_viewer = False
            self._update_api_button_state()

    def _restart_api_server(self) -> bool:
        exe_path = normalize_windows_path(self.api_server_exe)
        self.api_server_exe = exe_path
        if not exe_path or not os.path.isfile(exe_path):
            self.log(tr_err("api_server_exe_not_found", path=exe_path), "error")
            return False
        self.stop_api_server(log_on_success=False)
        try:
            self.log(tr_log("api_server_restarting"), "info")
            self.api_server_process = subprocess.Popen([exe_path, "/console"], cwd=os.path.dirname(exe_path) or None)
            self.api_server_started_by_viewer = True
            self._update_api_button_state()
        except Exception as e:
            details = str(e).strip() or e.__class__.__name__
            self.log(tr_err("api_server_start_failed", details=details), "error")
            return False

        host = self.host_edit.text().strip().rstrip("/") if self.host_edit is not None else ""
        if wait_for_api(host):
            self.log(tr_log("api_server_restarted"), "ok")
            return True
        self.log(tr_log("log_api_not_responding_after_restart"), "error")
        return False

    def _reset_api_between_model_loads_if_needed(self) -> bool:
        session = self.project_session if isinstance(self.project_session, ProjectSessionManager) else None
        if session is None or not session.keep_open or not session.has_results:
            return True
        self.log(tr_log("api_session_full_reset_before_model_change"), "warn")
        try:
            if self.viewer is not None:
                self.viewer.clear_result_diagram()
                self.viewer.clear_selection()
        except Exception:
            pass
        session.reset_api_session()
        self.project_session = None
        return self._restart_api_server()

    def open_settings_dialog(self):
        dlg = SettingsDialog(
            self.viewer.linear_line_width,
            self.viewer.planar_line_width,
            self.viewer.opening_line_width,
            self.viewer.load_area_line_width,
            self.viewer.support_punctual_size,
            self.viewer.support_punctual_line_width,
            self.viewer.support_linear_line_width,
            self.viewer.support_planar_line_width,
            self.viewer.linear_color,
            self.viewer.planar_color,
            self.viewer.opening_color,
            self.viewer.load_area_color,
            self.viewer.support_punctual_color,
            self.viewer.support_linear_color,
            self.viewer.support_planar_color,
            self.viewer.selection_line_width,
            self.viewer.selection_color,
            self.viewer.mesh_line_width,
            self.viewer.mesh_color,
            self.viewer.punctual_load_line_width,
            self.viewer.punctual_load_color,
            self.viewer.linear_load_line_width,
            self.viewer.linear_load_color,
            self.viewer.planar_load_line_width,
            self.viewer.planar_load_color,
            *self.viewer.get_clip_box_style(),
            self.viewer.get_clip_box_edge_width(),
            self
        )
        if dlg.exec() == QDialog.Accepted:
            values = dlg.get_values()

            self.viewer.set_line_widths(
                values["linear_width"],
                values["planar_width"],
                values["opening_width"],
                values["load_area_width"]
            )
            self.viewer.set_support_styles(
                values["support_punctual_size"],
                values["support_punctual_line_width"],
                values["support_linear_line_width"],
                values["support_planar_line_width"]
            )
            self.viewer.set_colors(
                values["linear_color"],
                values["planar_color"],
                values["opening_color"],
                values["load_area_color"],
                values["support_punctual_color"],
                values["support_linear_color"],
                values["support_planar_color"],
            )
            self.viewer.set_selection_style(
                values["selection_color"],
                values["selection_line_width"]
            )
            self.viewer.set_mesh_style(
                values["mesh_color"],
                values["mesh_width"]
            )
            self.viewer.set_punctual_load_style(
                values["punctual_load_color"],
                values["punctual_load_line_width"],
            )
            self.viewer.set_linear_load_style(
                values["linear_load_color"],
                values["linear_load_line_width"],
            )
            self.viewer.set_planar_load_style(
                values["planar_load_color"],
                values["planar_load_line_width"],
            )
            self.viewer.set_clip_box_style(values["clip_box_color"], values["clip_edge_color"], values["clip_edge_width"])
            self._mark_loads_dirty("punctual", "linear", "planar")

            self.log(
                tr_log(
                    "settings_applied",
                    linear=values["linear_width"],
                    planar=values["planar_width"],
                    openings=values["opening_width"],
                    load_areas=values["load_area_width"],
                    support_size=values["support_punctual_size"],
                    support_punctual=values["support_punctual_line_width"],
                    support_linear=values["support_linear_line_width"],
                    support_planar=values["support_planar_line_width"],
                ),
                "ok"
            )
            self.save_config()

    def _toggle_visibility(self, viewer_method: str, log_on: str, log_off: str, checked: bool):
        """Helper commun pour les toggles de visibilite : appelle viewer_method et logge."""
        if self.viewer:
            getattr(self.viewer, viewer_method)(checked)
        self.log(tr_log(log_on if checked else log_off), "info")

    def on_toggle_lines(self, checked: bool):
        self._toggle_visibility("set_show_lines", "show_lines_on", "show_lines_off", checked)

    def on_toggle_planars(self, checked: bool):
        self._toggle_visibility("set_show_planars", "show_planars_on", "show_planars_off", checked)

    def on_toggle_load_areas(self, checked: bool):
        self._toggle_visibility("set_show_load_areas", "show_load_areas_on", "show_load_areas_off", checked)

    def on_toggle_support_punctual(self, checked: bool):
        self._toggle_visibility("set_show_support_punctual", "show_support_punctual_on", "show_support_punctual_off", checked)

    def on_toggle_support_linear(self, checked: bool):
        self._toggle_visibility("set_show_support_linear", "show_support_linear_on", "show_support_linear_off", checked)

    def on_toggle_support_planar(self, checked: bool):
        self._toggle_visibility("set_show_support_planar", "show_support_planar_on", "show_support_planar_off", checked)

    def on_toggle_marker(self, checked: bool):
        self._toggle_visibility("set_show_marker", "show_marker_on", "show_marker_off", checked)

    def on_toggle_grid(self, checked: bool):
        self._toggle_visibility("set_show_grid", "show_grid_on", "show_grid_off", checked)
        if not self._suspend_config_save:
            self.save_config()

    def open_grid_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(tr_ui("grid_title"))
        form = QFormLayout(dlg)
        spins = []
        for label_key, value in zip(("grid_step_x_label", "grid_step_y_label"), self.viewer.get_grid_step()):
            spin = QDoubleSpinBox()
            spin.setRange(0.1, 1000.0)
            spin.setDecimals(2)
            spin.setValue(value)
            form.addRow(tr_ui(label_key), spin)
            spins.append(spin)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec() == QDialog.Accepted:
            self.viewer.set_grid_step(spins[0].value(), spins[1].value())
            self.save_config()

    def on_toggle_mesh(self, checked: bool):
        if self.viewer:
            if checked:
                self._refresh_mesh_display()
            else:
                self.viewer.set_show_mesh(False)
        self.log(tr_log("show_mesh_on" if checked else "show_mesh_off"), "info")

    def _trigger_loads_rebuild(self):
        """Planifie la reconstruction des charges avec debounce (150 ms).

        Les appels rapides successifs (molette spinbox) sont fusionnes :
        seul le dernier declenchement effectif lance le worker.
        """
        if self.viewer is None:
            return
        # Initialiser le timer au premier appel
        if self._loads_debounce_timer is None:
            self._loads_debounce_timer = QTimer(self)
            self._loads_debounce_timer.setSingleShot(True)
            self._loads_debounce_timer.timeout.connect(self._start_loads_worker)
        # Relancer le compte a rebours a chaque appel
        self._loads_debounce_timer.start(150)

    def _cancel_loads_worker(self):
        """Annule le worker en cours et attend sa fin complete."""
        if self._loads_worker is None:
            return
        w = self._loads_worker
        self._loads_worker = None
        # Deconnecter tous les signaux pour eviter les callbacks fantomes
        try:
            w.progress.disconnect()
            w.finished_batch.disconnect()
            w.error.disconnect()
        except Exception:
            pass
        w.cancel()
        w.wait()   # Attente bloquante mais courte : le worker verifie _cancelled

    def _mark_loads_dirty(self, *types: str):
        """Marque un ou plusieurs types de charges ('punctual'/'linear'/'planar')
        comme necessitant une reconstruction, puis planifie le rebuild. Les
        types non listes ne sont pas touches -> pas de reconstruction inutile
        des charges deja affichees et inchangees."""
        for t in types:
            self._loads_dirty[t] = True
        self._trigger_loads_rebuild()

    def _load_action(self, visible: bool, dirty: bool) -> str:
        if not visible:
            return "clear"
        return "build" if dirty else "keep"

    def _start_loads_worker(self):
        """Effectivement lance le BuildLoadsWorker (appele par le debounce timer)."""
        if self.viewer is None:
            return
        # Annuler proprement tout worker precedent
        self._cancel_loads_worker()

        p_action = self._load_action(self.viewer._show_punctual_loads, self._loads_dirty.get("punctual", True))
        l_action = self._load_action(self.viewer._show_linear_loads, self._loads_dirty.get("linear", True))
        s_action = self._load_action(self.viewer._show_planar_loads, self._loads_dirty.get("planar", True))

        # Rien a (re)construire (que des 'keep'/'clear') : appliquer directement,
        # sans thread ni barre de progression.
        if "build" not in (p_action, l_action, s_action):
            self.viewer.apply_loads_polydata_batch({
                "punctual_action": p_action,
                "linear_action":   l_action,
                "planar_action":   s_action,
            })
            return

        if self.load_progress_container is not None:
            self.load_progress_container.setVisible(True)
        self._set_load_progress(0, tr_ui("progress_build_punctual_loads"))

        self._loads_worker = BuildLoadsWorker(self.viewer, p_action, l_action, s_action)
        self._loads_worker.progress.connect(self._on_loads_progress)
        self._loads_worker.finished_batch.connect(self._on_loads_batch_ready)
        self._loads_worker.error.connect(self._on_loads_error)
        self._loads_worker.start()

    def _on_loads_progress(self, value: int, message: str):
        self._set_load_progress(value, message)

    def _on_loads_batch_ready(self, batch: dict):
        if self.viewer is not None:
            self.viewer.apply_loads_polydata_batch(batch)
        for t in ("punctual", "linear", "planar"):
            if batch.get(f"{t}_action") == "build":
                self._loads_dirty[t] = False
        if self.load_progress_container is not None:
            self.load_progress_container.setVisible(False)
        self._set_load_progress(0, "")
        self._loads_worker = None

    def _on_loads_error(self, error_text: str):
        self.log(tr_log("log_loads_build_error", details=error_text.splitlines()[0]), "error")
        if self.load_progress_container is not None:
            self.load_progress_container.setVisible(False)
        self._loads_worker = None

    def _toggle_loads(self, kind: str, checked: bool):
        """Affiche ou masque les charges `kind` (punctual, linear, planar)."""
        if self.viewer:
            setattr(self.viewer, f"_show_{kind}_loads", checked)
        self.log(tr_log(f"show_{kind}_loads_{'on' if checked else 'off'}"), "info")
        self._mark_loads_dirty(kind)

    def _on_load_auto_scale_toggled(self, checked: bool):
        if self.viewer is None:
            return
        self.viewer.load_auto_scale = bool(checked)
        for kind in ("punctual", "linear", "planar"):
            spin = getattr(self, f"spin_{kind}_load_scale")
            if spin is not None:
                spin.setEnabled(not checked and bool(getattr(self.viewer, f"_{kind}_load_data")))
        self._mark_loads_dirty("punctual", "linear", "planar")

    def _set_load_scale(self, kind: str, value: float):
        if self.viewer is None:
            return
        setattr(self.viewer, f"{kind}_load_scale", max(0.1, float(value)))
        self._mark_loads_dirty(kind)

    def on_toggle_color_by_section(self, checked: bool):
        if self.viewer:
            self.viewer.set_color_by_section(checked)
        self.log(
            tr_ui("color_by_section_on") if checked else tr_ui("color_by_section_off"),
            "info",
        )

    def on_toggle_planar_thickness(self, checked: bool):
        if self.viewer:
            self.viewer.set_planar_thickness_enabled(checked)

    def on_display_mode_changed(self, index: int):
        mode = self.cmb_display_mode.currentData()
        if self.viewer is None:
            return

        entering_profiles = mode in _PROFILE_MODES and self.viewer._display_mode not in _PROFILE_MODES
        if entering_profiles:
            self._trigger_profiles_build(mode)
            return

        self.viewer.set_display_mode(mode)
        self._update_transparency_controls_state()
        self.log(tr_log(_DISPLAY_MODE_LOG_MAP.get(mode, "mode_wireframe")), "info")

    def _refresh_profiles_if_needed(self):
        """A appeler apres un changement d'isolation ou de filtres structuraux
        fait avec rebuild_profiles=False : si l'affichage courant est un mode
        Profiles, relance la construction du solide en arriere-plan (barre de
        progression), sinon ne fait rien (rien de couteux a reconstruire)."""
        if self.viewer is None or self.cmb_display_mode is None:
            return
        mode = self.cmb_display_mode.currentData()
        if mode in _PROFILE_MODES:
            self._trigger_profiles_build(mode)

    def _trigger_profiles_build(self, mode: str):
        """Construit le solide des profils en arriere-plan (BuildProfilesWorker)
        pour ne pas geler l'UI et animer la barre de progression element par
        element - seule l'entree dans un mode Profiles est couteuse."""
        # Un seul worker a la fois : une demande pendant une construction est
        # memorisee et rejouee une fois (avec l'etat le plus recent) a la fin.
        if self._profiles_worker is not None:
            self._profiles_pending_mode = mode
            return
        line_indexes = self.viewer._filtered_line_indexes()
        filtered_lines = self.viewer._select_items_by_indexes(self.viewer._model_data.get("lines", []), line_indexes)
        filtered_line_sections = self.viewer._select_items_by_indexes(
            self.viewer._model_data.get("line_sections", []) or [], line_indexes
        )

        self.cmb_display_mode.setEnabled(False)
        if self.load_progress_container is not None:
            self.load_progress_container.setVisible(True)
        self._set_load_progress(0, tr_ui("progress_build_profiles", done=0, total=len(filtered_lines)))

        self._profiles_worker = BuildProfilesWorker(self.viewer, mode, line_indexes, filtered_lines, filtered_line_sections)
        self._profiles_worker.progress.connect(self._on_profiles_progress)
        self._profiles_worker.finished_ok.connect(self._on_profiles_build_ready)
        self._profiles_worker.error.connect(self._on_profiles_build_error)
        self._profiles_worker.start()

    def _on_profiles_progress(self, value: int, message: str):
        self._set_load_progress(value, message)

    def _on_profiles_build_ready(self, base_pd):
        mode = self._profiles_worker._mode if self._profiles_worker is not None else None
        pending = self._finish_profiles_worker()
        if pending is not None:
            # Resultat perime (visibilite modifiee pendant la construction)
            self._trigger_profiles_build(pending)
            return
        if self.viewer is not None and mode is not None:
            self.viewer._display_mode = mode
            self.viewer._apply_profiles_build_result(base_pd)
            self.viewer._measure.invalidate()
            self.viewer._rebuild_planar_faces_actor()
            self.viewer._apply_visibility_state()
            self.viewer.render_window.Render()
        if self.load_progress_container is not None:
            self.load_progress_container.setVisible(False)
        self._set_load_progress(0, "")
        self.cmb_display_mode.setEnabled(True)
        self._update_transparency_controls_state()
        if mode is not None:
            self.log(tr_log(_DISPLAY_MODE_LOG_MAP.get(mode, "mode_wireframe")), "info")

    def _finish_profiles_worker(self):
        """Attend la fin du thread (evite de detruire un QThread actif), libere
        le worker et renvoie le mode d'une demande en attente (ou None)."""
        if self._profiles_worker is not None:
            self._profiles_worker.wait()
        self._profiles_worker = None
        pending, self._profiles_pending_mode = self._profiles_pending_mode, None
        return pending

    def _on_profiles_build_error(self, error_text: str):
        self.log(tr_log("log_profiles_build_error", details=error_text.splitlines()[0]), "error")
        self._finish_profiles_worker()
        if self.load_progress_container is not None:
            self.load_progress_container.setVisible(False)
        self.cmb_display_mode.setEnabled(True)

    def on_transparency_changed(self, value: int):
        if self.transparency_value_label:
            self.transparency_value_label.setText(
                tr_ui("transparency_value", value=value)
            )

        if self.viewer:
            self.viewer.set_faces_transparency(value)

    def on_profiles_transparency_changed(self, value: int):
        if self.profiles_transparency_value_label:
            self.profiles_transparency_value_label.setText(
                tr_ui("transparency_value", value=value)
            )
        if self.viewer:
            self.viewer.set_profiles_transparency(value)

    def browse_fto(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            tr_ui("browse_title"),
            self._resolve_initial_browse_dir(),
            tr_ui("browse_filter")
        )
        if filename:
            self.fto_edit.setText(normalize_windows_path(filename))
            self.save_config()

    def log(self, message: str, level: str = "info"):
        colors = {
            "info": FG_DIM,
            "ok": ACCENT2,
            "warn": WARN,
            "error": ERROR_COL,
        }
        prefixes = {
            "info": "",
            "ok": "✓ ",
            "warn": "⚠ ",
            "error": "✗ ",
        }
        color = colors.get(level, FG_DIM)
        prefix = prefixes.get(level, "")
        safe_text = html.escape(prefix + message)
        self.log_edit.append(f'<span style="color:{color};">{safe_text}</span>')
        self.log_edit.moveCursor(QTextCursor.End)

    def _close_project_session(self, log_message: str = "") -> bool:
        session = self.project_session if isinstance(self.project_session, ProjectSessionManager) else None
        if session is None:
            return False
        closed = session.close()
        if closed and log_message:
            self.log(log_message, "info")
        return closed

    def close_current_project(self):
        self._close_project_session(tr_log("project_closed_by_user"))

        self.current_model_data = None
        self._update_window_title()
        self.model_check.on_model_changed()
        self.current_sections = []
        self.current_thicknesses = []
        self.current_materials = []
        self.current_section_counts = {}
        self.current_thickness_counts = {}
        self.current_material_counts = {}
        self.selected_sections = set()
        self.selected_thicknesses = set()
        self.selected_materials = set()
        self.current_analysis_result_value_label = tr_ui("analysis_result_displacements")
        self.current_model_has_analysis_results = False
        self.current_analysis_status = {}
        self._refresh_calc_button()
        self._fem_nodes = []
        self._fem_connectivity_by_eid = {}
        self._punctual_load_cases = []
        self._linear_load_cases = []
        self._planar_load_cases = []
        self._populate_systems_tab(None)
        self._populate_status_tab(None)

        if self.viewer is not None:
            self.viewer.clear_scene()
            self.viewer.load_mesh([], [])
            self.viewer.render_window.Render()
            self._update_display_checkboxes()

        for chk in (self.chk_punctual_loads, self.chk_linear_loads, self.chk_planar_loads):
            if chk is not None:
                chk.setEnabled(False)
                chk.blockSignals(True)
                chk.setChecked(False)
                chk.blockSignals(False)
        if self.chk_mesh is not None:
            self.chk_mesh.setEnabled(False)
            self.chk_mesh.blockSignals(True)
            self.chk_mesh.setChecked(False)
            self.chk_mesh.blockSignals(False)
        self._populate_results_case_combination_combo([])
        self._set_properties_message(tr_ui("properties_select_element"))
        self._set_analysis_results_status(False)
        self._update_analysis_results_value_combo(None)
        self._set_analysis_results_output_message(tr_ui("analysis_results_empty"))
        self._set_load_progress(0, tr_ui("progress_loading_pending"))
        self._update_load_btn_state()
        self._update_transparency_controls_state()

    def _sync_project_session_state(self, model_data: dict, session_manager=None):
        self.current_analysis_result_value_label = tr_ui("analysis_result_displacements")
        self.current_model_has_analysis_results = bool((model_data or {}).get("has_analysis_results")) if isinstance(model_data, dict) else False
        self.current_analysis_status = dict((model_data or {}).get("analysis_status") or {}) if isinstance(model_data, dict) else {}
        session = session_manager if isinstance(session_manager, ProjectSessionManager) else None
        if session is None and isinstance(self.worker, LoadModelWorker):
            session = self.worker.session_manager
        self.project_session = session

    def _refresh_calc_button(self):
        """Grise visuellement le bouton de calcul EF si le modele est deja maille
        et calcule, sans le desactiver : Ctrl+clic permet de forcer le calcul
        (voir launch_analysis_from_viewer)."""
        if self.calc_btn is None:
            return
        status = self.current_analysis_status
        done = bool(status.get("femIsCalculated")) and status.get("meshState") == "mesh_available"
        self._calc_done = done
        self.calc_btn.setEnabled(True)
        # Effet desactive hors etat "calcule" : a opacite 1.0 Qt n'affiche plus le bouton.
        self._calc_btn_opacity_effect.setEnabled(done)
        self._calc_btn_opacity_effect.setOpacity(0.4)
        tooltip = tr_ui("calc_ef_button_not_needed") if done else tr_ui("calc_ef_button")
        if done:
            tooltip += "\n" + tr_ui("calc_ef_button_force_hint")
        self.calc_btn.setToolTip(tooltip)

    def set_loading(self, loading: bool):
        widgets = [
            self.load_btn, self.calc_btn, self.fit_btn, self.zoom_window_btn,
            self.view_front_btn, self.view_left_btn, self.view_top_btn, self.view_iso_btn,
            self.filter_btn, self.clear_filter_btn, self.isolate_btn, self.camera_btn, self.invert_btn, self.scene_light_btn,
            self.window_select_btn, self.flight_btn, self.minimap_btn, self.clip_btn, self.frame_btn,
            self.measure_distance_btn, self.measure_angle_btn,
            self.transparency_slider, self.profiles_transparency_slider,
            self.api_on_btn, self.api_off_btn, self.api_restart_btn,
            self.chk_lines, self.chk_planars, self.chk_load_areas,
            self.chk_support_punctual, self.chk_support_linear, self.chk_support_planar,
            self.chk_marker, self.chk_color_by_section, self.chk_planar_thickness, self.cmb_display_mode, self.clear_log_btn
        ]
        for w in widgets:
            if w is not None:
                w.setEnabled(not loading)
        if not loading:
            self._refresh_calc_button()
            self._sync_clip_button(self.viewer.is_clip_box_active() if self.viewer is not None else False)

        # Au demarrage du chargement : decocher et annuler les modes actifs de la
        # carte Actions (selection par fenetre, zoom fenetre, isolation, navigation).
        if loading:
            if self.viewer is not None:
                self.viewer.set_window_select_mode(False)
                self.viewer.set_zoom_window_mode(False)
                self.viewer.set_flight_mode(False)
                if self.viewer.has_isolated_selection():
                    self.viewer.set_isolated_selection(None)
            for btn in (self.window_select_btn, self.zoom_window_btn, self.flight_btn):
                if btn is not None and btn.isChecked():
                    btn.blockSignals(True)
                    btn.setChecked(False)
                    btn.blockSignals(False)
            self._apply_isolate_button_icon(False)

        # chk_mesh est géré séparément : il doit toujours être décoché et grisé
        # pendant le chargement, et rester grisé après si aucun résultat n'est dispo.
        if self.chk_mesh is not None:
            if loading:
                self.chk_mesh.setEnabled(False)
                self.chk_mesh.blockSignals(True)
                self.chk_mesh.setChecked(False)
                self.chk_mesh.blockSignals(False)
            else:
                # L'état définitif est appliqué par _update_display_checkboxes
                # appelé dans on_model_loaded / on_model_error.
                pass

        # chk_punctual_loads : grisé et décoché pendant le chargement
        if self.chk_punctual_loads is not None:
            if loading:
                self.chk_punctual_loads.setEnabled(False)
                self.chk_punctual_loads.blockSignals(True)
                self.chk_punctual_loads.setChecked(False)
                self.chk_punctual_loads.blockSignals(False)
        if self.spin_punctual_load_scale is not None and loading:
            self.spin_punctual_load_scale.setEnabled(False)
        if self.chk_linear_loads is not None:
            if loading:
                self.chk_linear_loads.setEnabled(False)
                self.chk_linear_loads.blockSignals(True)
                self.chk_linear_loads.setChecked(False)
                self.chk_linear_loads.blockSignals(False)
        if self.spin_linear_load_scale is not None and loading:
            self.spin_linear_load_scale.setEnabled(False)

        if loading:
            if self.load_progress_container is not None:
                self.load_progress_container.setVisible(True)
            self._set_load_progress(0, tr_ui("progress_preparing_load"))
        else:
            if self.load_progress_container is not None:
                self.load_progress_container.setVisible(False)
            self._set_load_progress(0, tr_ui("progress_loading_pending"))
            self._update_transparency_controls_state()
            self._update_api_button_state()
            self._update_load_btn_state()

    def load_model(self):
        expect_results = self._pending_expect_results
        self._pending_expect_results = False

        raw_path = self.fto_edit.text().strip()
        host = self.host_edit.text().strip().rstrip("/")

        if not raw_path:
            self.log(tr_err("no_file_selected"), "error")
            return

        fto_path = normalize_windows_path(raw_path)
        self.fto_edit.setText(fto_path)
        self.save_config()

        if not os.path.exists(fto_path):
            self.log(tr_err("file_not_found", path=fto_path), "error")
            return

        if not os.path.isfile(fto_path):
            self.log(tr_err("path_not_file", path=fto_path), "error")
            return

        self.clear_log()
        self.log(tr_log("api_connection", host=host), "info")
        if not self._reset_api_between_model_loads_if_needed():
            self.log(tr_log("log_reset_before_load_failed"), "error")
            return
        self._close_project_session(tr_log("project_closed_before_new_load"))

        self.set_loading(True)
        self.worker = LoadModelWorker(host, fto_path, expect_results=expect_results)
        self.worker.log.connect(self.log)
        self.worker.progress.connect(self.on_load_progress)
        self.worker.success.connect(self.on_model_loaded)
        self.worker.error.connect(self.on_model_error)
        self.worker.version_refused.connect(self.on_model_version_refused)
        self.worker.finished.connect(lambda: self.set_loading(False))
        self.worker.start()

    def on_model_loaded(self, model_data: ModelDataDict):
        self.model_check.on_model_changed()
        self.current_model_data = model_data
        self._update_window_title()
        self._sync_project_session_state(model_data)
        (self.current_sections, self.current_thicknesses, self.current_materials,
         self.current_section_counts, self.current_thickness_counts, self.current_material_counts) = self._extract_filter_choices(model_data)
        self.selected_sections = set(self.current_sections)
        self.selected_thicknesses = set(self.current_thicknesses)
        self.selected_materials = set(self.current_materials)
        if self.chk_color_by_section is not None:
            self.chk_color_by_section.blockSignals(True)
            self.chk_color_by_section.setChecked(True)
            self.chk_color_by_section.blockSignals(False)
        if self.chk_planar_thickness is not None:
            self.chk_planar_thickness.blockSignals(True)
            self.chk_planar_thickness.setChecked(True)
            self.chk_planar_thickness.blockSignals(False)
        self._set_load_progress(100, tr_ui("progress_render_done"))
        self.viewer.load_model(model_data)
        self.viewer.set_color_by_section(True)
        self.viewer.set_planar_thickness_enabled(True)
        self.viewer.set_linear_result_scale_factor(self.analysis_results_scale_spin.value() if self.analysis_results_scale_spin is not None else 10.0)
        self.viewer.set_isolated_selection(None)
        self._apply_isolate_button_icon(False)
        self.viewer.set_structural_filters(self.selected_sections, self.selected_thicknesses, self.selected_materials)

        # Chargement du maillage FEM si disponible
        self._fem_nodes = list((model_data or {}).get("fem_nodes", []) or [])
        self._fem_connectivity_by_eid = dict((model_data or {}).get("fem_by_eid", {}) or {})
        if self._fem_nodes and self._fem_connectivity_by_eid:
            total_faces = sum(len(f) for f in self._fem_connectivity_by_eid.values())
            self.log(tr_log(
                "log_fem_mesh_loaded",
                nodes=len(self._fem_nodes), elements=len(self._fem_connectivity_by_eid), faces=total_faces,
            ), "ok")
            # Le maillage VTK sera construit à la demande via on_toggle_mesh /
            # _refresh_mesh_display. On efface tout acteur résiduel pour l'instant.
            self.viewer.load_mesh([], [])
        else:
            self._fem_nodes = []
            self._fem_connectivity_by_eid = {}
            self.viewer.load_mesh([], [])
            if (model_data or {}).get("has_analysis_results"):
                self.log(tr_log("log_fem_mesh_no_data"), "warn")
        self._set_properties_message(tr_ui("properties_select_element"))
        self._populate_systems_tab(model_data)
        self._populate_status_tab(model_data)
        self._render_results(model_data)
        self._set_analysis_results_status((model_data or {}).get("has_analysis_results"))
        self._populate_results_case_combination_combo((model_data or {}).get("results_cases_combinations", []))
        self._update_analysis_results_value_combo(None)
        self._set_analysis_results_output_message(tr_ui("analysis_results_empty"))

        # Nouveau modele : les charges affichees precedemment (s'il y en a) ne
        # correspondent plus aux donnees -> forcer la reconstruction au prochain affichage.
        self._loads_dirty = {"punctual": True, "linear": True, "planar": True}

        # Charges ponctuelles - stocker les données, le worker fera le rendu
        self._punctual_load_cases = list((model_data or {}).get("punctual_load_cases", []) or [])
        punctual_loads = list((model_data or {}).get("punctual_loads", []) or [])
        self.viewer._punctual_load_data = list(punctual_loads)
        self.viewer.punctual_load_count = len(punctual_loads)
        has_punctual = bool(punctual_loads)
        if self.chk_punctual_loads is not None:
            self.chk_punctual_loads.setEnabled(has_punctual)
            self.chk_punctual_loads.blockSignals(True)
            self.chk_punctual_loads.setChecked(False)
            self.chk_punctual_loads.blockSignals(False)
        if self.spin_punctual_load_scale is not None:
            self.spin_punctual_load_scale.setEnabled(has_punctual and not self.viewer.load_auto_scale)
        if hasattr(self, "_loads_punctual_status_label") and self._loads_punctual_status_label is not None:
            if has_punctual:
                self._loads_punctual_status_label.setText(
                    tr_ui("loads_punctual_count", count=len(punctual_loads))
                )
            else:
                self._loads_punctual_status_label.setText(tr_ui("loads_punctual_empty"))

        # Charges linéaires
        self._linear_load_cases = list((model_data or {}).get("linear_load_cases", []) or [])
        linear_loads = list((model_data or {}).get("linear_loads", []) or [])
        self.viewer._linear_load_data = list(linear_loads)
        self.viewer.linear_load_count = len(linear_loads)
        has_linear = bool(linear_loads)
        if self.chk_linear_loads is not None:
            self.chk_linear_loads.setEnabled(has_linear)
            self.chk_linear_loads.blockSignals(True)
            self.chk_linear_loads.setChecked(False)
            self.chk_linear_loads.blockSignals(False)
        if self.spin_linear_load_scale is not None:
            self.spin_linear_load_scale.setEnabled(has_linear and not self.viewer.load_auto_scale)
        if hasattr(self, "_loads_linear_status_label") and self._loads_linear_status_label is not None:
            if has_linear:
                self._loads_linear_status_label.setText(
                    tr_ui("loads_linear_count", count=len(linear_loads))
                )
            else:
                self._loads_linear_status_label.setText(tr_ui("loads_linear_empty"))

        # Charges surfaciques
        self._planar_load_cases = list((model_data or {}).get("planar_load_cases", []) or [])
        planar_loads = list((model_data or {}).get("planar_loads", []) or [])
        self.viewer._planar_load_data = list(planar_loads)
        self.viewer.planar_load_count = len(planar_loads)
        # Desactive/reinitialise a chaque nouveau chargement (comme _show_punctual_loads
        # /_linear_loads et leurs case_filter dans viewer_widget.load_model()) : la checkbox
        # ci-dessous est reinitialisee visuellement via blockSignals, donc _toggle_loads
        # n'est pas declenche et self.viewer._show_planar_loads doit etre resynchronise ici.
        self.viewer._show_planar_loads = False
        self.viewer._planar_load_case_filter = None
        has_planar = bool(planar_loads)
        if self.chk_planar_loads is not None:
            self.chk_planar_loads.setEnabled(has_planar)
            self.chk_planar_loads.blockSignals(True)
            self.chk_planar_loads.setChecked(False)
            self.chk_planar_loads.blockSignals(False)
        if self.spin_planar_load_scale is not None:
            self.spin_planar_load_scale.setEnabled(has_planar and not self.viewer.load_auto_scale)
        if hasattr(self, "_loads_planar_status_label") and self._loads_planar_status_label is not None:
            if has_planar:
                self._loads_planar_status_label.setText(
                    tr_ui("loads_planar_count", count=len(planar_loads))
                )
            else:
                self._loads_planar_status_label.setText(tr_ui("loads_planar_empty"))

        # Re-peupler la combo maintenant que les trois listes de cas sont connues

        self._update_display_checkboxes()
        self.viewer.apply_display_state(
            show_lines=self.chk_lines.isChecked(),
            show_planars=self.chk_planars.isChecked(),
            show_load_areas=self.chk_load_areas.isChecked(),
            show_support_punctual=self.chk_support_punctual.isChecked(),
            show_support_linear=self.chk_support_linear.isChecked(),
            show_support_planar=self.chk_support_planar.isChecked(),
            show_marker=self.chk_marker.isChecked(),
            display_mode=self.cmb_display_mode.currentData(),
            transparency_percent=self.transparency_slider.value(),
            profiles_transparency_percent=self.profiles_transparency_slider.value(),
        )

        self.log(tr_log("render_updated"), "ok")
        self.log(
            tr_log(
                "display_counts",
                linear=model_data["linear_count"],
                planar=model_data["planar_count"],
                load_areas=model_data["load_area_count"],
                openings=model_data["openings_count"],
            ),
            "ok"
        )
        self.log(
            tr_log(
                "support_counts",
                punctual=model_data["punctual_support_count"],
                linear=model_data["linear_support_count"],
                planar=model_data["planar_support_count"],
            ),
            "ok"
        )
        self.model_check.update_actions()

    def check_licence_after_api_start(self):
        host = self.host_edit.text().strip().rstrip("/")
        self._licence_worker = LicenceCheckWorker(host)
        self._licence_worker.checked.connect(self._on_licence_checked)
        self._licence_worker.start()

    def _on_licence_checked(self, ok: bool, detail: str):
        if ok:
            self.log(tr_log("licence_ok"), "ok")
            return
        self.log(tr_err("licence_startup_failed"), "error")
        if detail:
            self.log(detail, "error")

    def _on_api_version_refused(self, message: str):
        for line in message.splitlines():
            self.log(line, "error")
        QMessageBox.warning(self, tr_ui("api_version_title"), message)

    def on_model_version_refused(self, message: str):
        self._reset_after_load_failure()
        self._on_api_version_refused(message)

    def _reset_after_load_failure(self):
        self.project_session = None
        self.current_model_has_analysis_results = False
        self.current_analysis_status = {}
        self._set_load_progress(0, tr_ui("progress_loading_interrupted"))
        self._set_analysis_results_status(False)
        self._update_analysis_results_value_combo(None)
        self._set_analysis_results_output_message(tr_ui("analysis_results_empty"))
        if self.chk_mesh is not None:
            self.chk_mesh.setEnabled(False)
            self.chk_mesh.blockSignals(True)
            self.chk_mesh.setChecked(False)
            self.chk_mesh.blockSignals(False)
        self._fem_nodes = []
        self._fem_connectivity_by_eid = {}
        if self.viewer is not None:
            self.viewer.load_mesh([], [])

    def on_model_error(self, error_text: str):
        self._reset_after_load_failure()
        text = error_text.strip()
        known = _known_load_error(text)
        for key in known:
            self.log(tr_err(key), "error")
        if known:
            return

        self._populate_results_case_combination_combo([])
        self.log(tr_err("load_error"), "error")
        for line in text.splitlines():
            self.log(line, "error")

    def closeEvent(self, event):
        # quit() n'interrompt pas un run() bloque dans une requete HTTP : on
        # demande confirmation, puis terminate() en dernier recours.
        busy = [w for w in (self.worker, self.analysis_results_worker, self.calc_worker, self._ifc_worker)
                if w is not None and w.isRunning()]
        if busy and QMessageBox.question(
            self, tr_ui("close_busy_title"), tr_ui("close_busy_text"),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) != QMessageBox.Yes:
            event.ignore()
            return

        try:
            if self._loads_debounce_timer is not None:
                self._loads_debounce_timer.stop()
        except RuntimeError:
            pass

        try:
            self._cancel_loads_worker()
        except RuntimeError:
            pass

        try:
            if self._calc_elapsed_timer is not None:
                self._calc_elapsed_timer.stop()
        except RuntimeError:
            pass

        for w in busy:
            try:
                w.quit()
                if not w.wait(1000):
                    w.terminate()
                    w.wait()
            except RuntimeError:
                pass

        try:
            self._close_project_session(tr_log("project_closed_on_exit"))
        except RuntimeError:
            pass

        try:
            if self.api_server_started_by_viewer and self.api_server_process and self.api_server_process.poll() is None:
                self.api_server_process.terminate()
                try:
                    self.api_server_process.wait(timeout=5)
                except Exception:
                    self.api_server_process.kill()
                self.log(tr_log("api_server_stopped_on_exit"), "info")
        except (AttributeError, OSError, RuntimeError):
            pass

        super().closeEvent(event)


def install_qt_translators(app, language):
    """Installe les catalogues Qt (boutons standards Oui / Non / Annuler / Fermer,
    dialogue de couleur...) de la langue donnee. qtbase_<lang> porte ces textes ;
    qt_<lang> n'est qu'un catalogue-meta. Cherche dans les traductions de PySide6
    puis dans un dossier `translations` a cote de l'application."""
    directories = [QLibraryInfo.path(QLibraryInfo.TranslationsPath), os.path.join(get_app_dir(), "translations")]
    installed = []
    for name in (f"qtbase_{language}", f"qt_{language}"):
        for directory in directories:
            translator = QTranslator(app)
            if os.path.isdir(directory) and translator.load(name, directory):
                app.installTranslator(translator)
                installed.append(translator)
                break
    return installed


def main():
    set_windows_app_user_model_id("graitec.viewer.desktop")
    app = QApplication(sys.argv)
    register_app_fonts()
    popup_filter = PopupShadowFilter(app)
    app.installEventFilter(popup_filter)
    app_icon = load_app_icon("cube.ico", "cube.png", "icon.ico", "icon.png")
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    w = MainWindow(app=app)

    install_qt_translators(app, get_language())

    w.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
