# -*- coding: utf-8 -*-
"""Controle du modele 3D : worker, controleur, fenetres de rapport et de parametres."""

import csv
import html
import math
import os
import re

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QValidator
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QHeaderView, QListView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QProgressDialog, QPushButton, QScrollArea, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

import display_units as du
import model_check as mc
from viewer_config import font_face_css, tr_ui

ENGINE_KEYS = (
    "lines", "line_eids", "line_properties", "planars", "planar_eids", "planar_properties",
    "punctual_supports", "punctual_support_eids", "punctual_support_properties",
    "linear_supports", "planar_supports", "planar_support_eids", "planar_support_properties",
    "load_areas", "load_area_eids", "load_area_properties",
    "linear_support_eids", "linear_support_properties",
)


def engine_view(model_data):
    """Sous-ensemble en lecture seule transmis au thread de detection."""
    data = model_data or {}
    return {k: data.get(k) for k in ENGINE_KEYS}


def severity_label(severity):
    return tr_ui("mc_sev_" + severity)


def kind_label(kind):
    return tr_ui("mc_kind_" + kind)


def elements_text(a):
    parts = []
    numbers = tuple(a.numbers) + (None,) * len(a.items)
    for (_role, index), eid, number in zip(a.items, a.eids, numbers):
        value = number if number not in (None, "") else eid
        parts.append(str(value) if value is not None else f"#{index}")
    return ", ".join(parts)


def coords_text(point):
    dec = du.decimals("length")
    return " ; ".join(f"{du.conv(c, 'length'):.{dec}f}" for c in point)


# unite du moteur -> (grandeur display_units, facteur vers l'unite API : m, rad, m2)
_UNIT_KIND = {"mm": ("tolerance", 1e-3), "deg": ("angle", math.pi / 180.0), "m2": ("area", 1.0)}


def measure_text(value, unit):
    """Mesure ou seuil dans l'unite et la precision de Parametres > Unite et
    precision ; notation scientifique sous la precision (evite un 0 trompeur)."""
    if value is None:
        return ""
    if unit not in _UNIT_KIND:
        return f"{value:.4g} {unit}".strip()
    kind, factor = _UNIT_KIND[unit]
    return du.fmt(value * factor, kind)


def counts(anomalies):
    errors = sum(1 for a in anomalies if a.severity == mc.ERROR)
    warnings = sum(1 for a in anomalies if a.severity == mc.WARNING)
    infos = sum(1 for a in anomalies if a.severity == mc.INFO)
    return errors, warnings, infos


def summary_text(anomalies):
    if not anomalies:
        return tr_ui("mc_status_none")
    e, w, i = counts(anomalies)
    return tr_ui("mc_status_summary", errors=e, warnings=w, infos=i)


# type d'element -> role du moteur ; une anomalie sans element ("aucun appui") n'a pas de type
ELEMENT_TYPES = (
    ("line", mc.ROLE_LINE),
    ("planar", mc.ROLE_PLANAR),
    ("support_punctual", mc.ROLE_SUPPORT),
    ("support_linear", mc.ROLE_LINEAR_SUPPORT),
    ("support_planar", mc.ROLE_PLANAR_SUPPORT),
    ("load_area", mc.ROLE_LOAD_AREA),
)


def element_type(a):
    for key, role in ELEMENT_TYPES:
        if any(r == role for r, _ in a.items):
            return key
    return None


def filter_rows(anomalies, severity=None, kind=None, etype=None):
    return [(i, a) for i, a in enumerate(anomalies)
            if (severity is None or a.severity == severity) and (kind is None or a.kind == kind)
            and (etype is None or element_type(a) == etype)]


def row_cells(a):
    return [severity_label(a.severity), kind_label(a.kind), elements_text(a), coords_text(a.point),
            measure_text(a.measured, a.unit), measure_text(a.threshold, a.unit)]


def _headers():
    return [tr_ui("mc_col_severity"), tr_ui("mc_col_type"), tr_ui("mc_col_elements"),
            tr_ui("mc_col_coords", unit=du.unit("length")), tr_ui("mc_col_measure"), tr_ui("mc_col_threshold")]


_EXPORT_SUFFIXES = (".md", ".html", ".htm", ".csv")


def export_path_with_suffix(path, selected_filter):
    """Ajoute l'extension du filtre choisi quand le nom saisi n'en porte aucune de connue."""
    if str(path).lower().endswith(_EXPORT_SUFFIXES):
        return path
    found = re.search(r"\(\*(\.\w+)\)", str(selected_filter or ""))
    return path + found.group(1) if found else path


def export_start_path(fto_path):
    """Chemin propose a l'export : <dossier du .fto>/<nom du .fto>_controle.csv.
    Dossier inexistant : nom seul (Qt choisit le dossier) ; chemin vide : vide."""
    text = str(fto_path or "").strip()
    if not text:
        return ""
    name = os.path.splitext(os.path.basename(text))[0] + "_controle.md"
    folder = os.path.dirname(text)
    return os.path.join(folder, name) if folder and os.path.isdir(folder) else name


def md_cell(text):
    return str(text).replace("|", "\\|")


_HTML_STYLE = (
    'body{font-family:"Be Vietnam Pro",Segoe UI,Arial,sans-serif;margin:24px}'
    "table{border-collapse:collapse}"
    "th,td{border:1px solid #bbb;padding:4px 10px;text-align:left}"
    "th{background:#eee}"
)


def export_html(cells, path):
    title = html.escape(tr_ui("mc_report_title"))
    head = "".join(f"<th>{html.escape(h)}</th>" for h in _headers())
    body = "\n".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in row) + "</tr>" for row in cells)
    page = (f"<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\"><title>{title}</title>"
            f"<style>{font_face_css()}{_HTML_STYLE}</style></head><body>\n<h1>{title}</h1>\n"
            f"<table>\n<tr>{head}</tr>\n{body}\n</table>\n</body></html>\n")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(page)


def export_rows(rows, path):
    """Exporte les lignes (celles qui passent les filtres) en Markdown, HTML, CSV (;) ou texte."""
    cells = [row_cells(a) for _i, a in rows]
    if str(path).lower().endswith((".html", ".htm")):
        export_html(cells, path)
        return
    if str(path).lower().endswith(".csv"):
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(_headers())
            writer.writerows(cells)
        return
    if str(path).lower().endswith(".md"):
        header = [md_cell(h) for h in _headers()]
        lines = [f"# {tr_ui('mc_report_title')}", "",
                 "| " + " | ".join(header) + " |",
                 "|" + "|".join(" --- " for _ in header) + "|"]
        lines += ["| " + " | ".join(md_cell(c) for c in row) + " |" for row in cells]
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(lines) + "\n")
        return
    with open(path, "w", encoding="utf-8") as f:
        f.write("\t".join(_headers()) + "\n")
        for row in cells:
            f.write("\t".join(row) + "\n")


def anomaly_card_html(a):
    rows = [
        (tr_ui("mc_card_type"), kind_label(a.kind)),
        (tr_ui("mc_card_severity"), severity_label(a.severity)),
        (tr_ui("mc_card_elements"), elements_text(a) or "-"),
        (tr_ui("mc_card_coords"), coords_text(a.point) + " " + du.unit("length")),
        (tr_ui("mc_card_measure"), measure_text(a.measured, a.unit) or "-"),
        (tr_ui("mc_card_threshold"), measure_text(a.threshold, a.unit) or "-"),
    ]
    return "<br>".join(f"<b>{label}</b> : {value}" for label, value in rows)


class ModelCheckWorker(QThread):
    progress = Signal(int, int)
    done = Signal(object)
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, model_view, thresholds, parent=None):
        super().__init__(parent)
        self._model = model_view
        self._thresholds = thresholds
        self._cancel = False

    def request_cancel(self):
        self._cancel = True

    def run(self):
        try:
            result = mc.detect(self._model, self._thresholds,
                               progress=lambda d, t: self.progress.emit(d, t),
                               cancelled=lambda: self._cancel)
        except mc.DetectionCancelled:
            self.cancelled.emit()
            return
        except Exception as exc:   # le thread ne doit jamais laisser une exception non rapportee
            self.failed.emit(str(exc))
            return
        self.done.emit(result)


_GROUPS = (
    ("mc_group_connections", (("connection_tol_mm", "mm"),)),
    ("mc_group_dup_overlap", (("duplicate_tol_mm", "mm"), ("duplicate_angle_deg", "deg"),
                              ("overlap_dist_mm", "mm"), ("overlap_min_len_mm", "mm"),
                              ("overlap_angle_deg", "deg"))),
    ("mc_group_elements", (("min_element_len_mm", "mm"), ("merge_tol_mm", "mm"), ("collinear_angle_deg", "deg"))),
    ("mc_group_surfaces", (("min_surface_area_m2", "m2"), ("min_edge_len_mm", "mm"),
                           ("coincident_vertex_tol_mm", "mm"))),
    ("mc_group_supports", (("check_supports", "bool"), ("report_overlapping_supports", "bool"))),
    ("mc_group_report", (("include_info", "bool"),)),
    ("mc_group_display", (("symbol_transparency_pct", "pct"), ("symbol_min_size_mm", "mm"), ("symbol_max_size_mm", "mm"))),
)


class _SpinBox(QDoubleSpinBox):
    """Champ numerique : tout le texte est selectionne a la prise de focus (la
    saisie remplace la valeur) et la molette n'agit que champ actif (sinon elle
    modifie des valeurs en faisant defiler la fenetre)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setKeyboardTracking(False)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        QTimer.singleShot(0, self.selectAll)

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class _UnitSpinBox(_SpinBox):
    """Champ dont l'affichage suit la precision de Unite et precision : une valeur
    non nulle plus petite que la precision s'affiche en notation scientifique
    (comme dans le tableau du rapport). Le nombre de decimales interne est eleve :
    seul l'affichage est arrondi."""

    def __init__(self, precision, parent=None):
        super().__init__(parent)
        self._precision = int(precision)
        self.setDecimals(12)

    def precision(self):
        return self._precision

    def textFromValue(self, value):
        if value != 0.0 and abs(value) < 10.0 ** (-self._precision):
            return f"{value:.2e}"
        return f"{value:.{self._precision}f}"

    def _number(self, text):
        return float(text.replace(self.suffix(), "").strip().replace(",", "."))

    def valueFromText(self, text):
        try:
            return self._number(text)
        except ValueError:
            return self.value()

    def validate(self, text, pos):
        try:
            value = self._number(text)
        except ValueError:
            body = text.replace(self.suffix(), "").strip().replace(",", ".")
            partial = re.fullmatch(r"[+-]?\d*\.?\d*(e[+-]?\d*)?", body, re.IGNORECASE)
            return (QValidator.Intermediate if partial else QValidator.Invalid), text, pos
        ok = self.minimum() <= value <= self.maximum()
        return (QValidator.Acceptable if ok else QValidator.Intermediate), text, pos


def _display_factor(kind):
    """Facteur stockage (mm, deg, m2) -> valeur affichee, selon Unite et precision."""
    grandeur, to_api = _UNIT_KIND[kind]
    return to_api * du.scale(grandeur)


class ModelCheckSettingsDialog(QDialog):
    def __init__(self, thresholds, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr_ui("mc_settings_title"))
        self.setModal(True)
        self.resize(520, 640)
        self._widgets = {}
        self._kinds = {}
        self._base = mc.Thresholds()
        self._shown = {}
        layout = QVBoxLayout(self)
        body = QWidget()
        body_layout = QVBoxLayout(body)
        labels = []
        for group_key, params in _GROUPS:
            box = QGroupBox(tr_ui(group_key))
            form = QFormLayout(box)
            for name, kind in params:
                if kind == "bool":
                    widget = QCheckBox()
                else:
                    lo, hi = mc.BOUNDS[name]
                    if kind == "pct":
                        widget = _SpinBox()
                        widget.setRange(lo, hi)
                        widget.setDecimals(0)
                        widget.setSuffix(" %")
                    else:
                        factor = _display_factor(kind)
                        widget = _UnitSpinBox(du.decimals(_UNIT_KIND[kind][0]))
                        widget.setRange(lo * factor, hi * factor)
                        widget.setSuffix(" " + du.unit(_UNIT_KIND[kind][0]))
                self._widgets[name] = widget
                self._kinds[name] = kind
                labels.append(QLabel(tr_ui("mc_param_" + name)))
                if kind == "bool":
                    field = QHBoxLayout()
                    field.addStretch(1)
                    field.addWidget(widget)
                else:
                    widget.setAlignment(Qt.AlignRight)
                    field = widget
                form.addRow(labels[-1], field)
            body_layout.addWidget(box)
        # Meme largeur de libelle dans tous les groupes : les champs s'alignent d'un groupe a l'autre.
        for label in labels:
            label.ensurePolished()
        widest = max(label.sizeHint().width() for label in labels)
        for label in labels:
            label.setMinimumWidth(widest)
        body_layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.RestoreDefaults)
        buttons.button(QDialogButtonBox.RestoreDefaults).setText(tr_ui("mc_defaults"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(self.restore_defaults)
        layout.addWidget(buttons)
        self._widgets["check_supports"].toggled.connect(self._sync_enabled)
        self.set_values(thresholds)

    def _sync_enabled(self, *_):
        self._widgets["report_overlapping_supports"].setEnabled(self._widgets["check_supports"].isChecked())

    def set_values(self, th):
        self._base = th
        self._shown = {}
        for name, widget in self._widgets.items():
            value = getattr(th, name)
            if isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
                continue
            kind = self._kinds[name]
            widget.setValue(float(value) * (1.0 if kind == "pct" else _display_factor(kind)))
            self._shown[name] = widget.value()
        self._sync_enabled()

    def restore_defaults(self):
        self.set_values(mc.Thresholds())

    def values(self):
        """Thresholds saisis. Un champ non modifie garde sa valeur exacte (l'affichage
        arrondi a la precision ne doit pas alterer un seuil que l'utilisateur n'a pas touche)."""
        out = {}
        for name, widget in self._widgets.items():
            if isinstance(widget, QCheckBox):
                out[name] = widget.isChecked()
            elif abs(widget.value() - self._shown.get(name, widget.value())) < 1e-12:
                out[name] = getattr(self._base, name)
            else:
                kind = self._kinds[name]
                out[name] = widget.value() / (1.0 if kind == "pct" else _display_factor(kind))
        return mc.Thresholds(**out).clamped()


def _fit_popup(combo):
    """Liste deroulante au rendu de l'application : vue QListView (sinon le style
    decale la liste) et largeur de liste au moins egale au texte le plus long."""
    combo.setView(QListView())
    fm = combo.fontMetrics()
    widest = max(fm.horizontalAdvance(combo.itemText(i)) for i in range(combo.count()))
    combo.view().setMinimumWidth(widest + 48)
    combo.setMinimumWidth(widest + 48)


class AnomalyReportDialog(QDialog):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self._controller = controller
        self.setWindowTitle(tr_ui("mc_report_title"))
        self.setModal(False)
        self.resize(900, 520)
        layout = QVBoxLayout(self)
        self._counts = QLabel()
        layout.addWidget(self._counts)
        filters = QHBoxLayout()
        filters.addWidget(QLabel(tr_ui("mc_filter_severity")))
        self._severity = QComboBox()
        self._severity.addItem(tr_ui("mc_filter_all"), None)
        for sev in (mc.ERROR, mc.WARNING, mc.INFO):
            self._severity.addItem(severity_label(sev), sev)
        filters.addWidget(self._severity)
        filters.addWidget(QLabel(tr_ui("mc_filter_type")))
        self._kind = QComboBox()
        self._kind.addItem(tr_ui("mc_filter_all_types"), None)
        for kind in mc.KINDS:
            self._kind.addItem(kind_label(kind), kind)
        filters.addWidget(self._kind)
        filters.addWidget(QLabel(tr_ui("mc_filter_element_type")))
        self._etype = QComboBox()
        self._etype.addItem(tr_ui("mc_filter_all_elements"), None)
        for key, _role in ELEMENT_TYPES:
            self._etype.addItem(tr_ui("mc_etype_" + key), key)
        for combo in (self._severity, self._kind, self._etype):
            _fit_popup(combo)
        filters.addWidget(self._etype)
        filters.addStretch(1)
        layout.addLayout(filters)
        self._table = QTableWidget(0, 7)
        self._table.setHorizontalHeaderLabels(_headers() + [""])
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.verticalHeader().setVisible(False)
        # "Elements" absorbe la largeur restante et passe a la ligne : pas d'ascenseur horizontal
        self._table.setWordWrap(True)
        self._table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(6, QHeaderView.Fixed)
        header.sectionResized.connect(lambda *_: self._fit_rows())
        layout.addWidget(self._table, 1)
        bottom = QHBoxLayout()
        export = QPushButton(tr_ui("mc_export"))
        export.clicked.connect(self._export)
        bottom.addWidget(export)
        bottom.addStretch(1)
        close = QPushButton(tr_ui("mc_close"))
        close.clicked.connect(self.close)
        bottom.addWidget(close)
        layout.addLayout(bottom)
        self._severity.currentIndexChanged.connect(self.refresh)
        self._kind.currentIndexChanged.connect(self.refresh)
        self._etype.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def _fit_rows(self):
        """Hauteur de ligne selon le texte des elements, au minimum celle du bouton "Voir"."""
        table = self._table
        # largeur de la colonne etiree = zone visible moins les autres colonnes (Qt n'emet pas sectionResized)
        others = sum(table.columnWidth(c) for c in range(table.columnCount()) if c != 2)
        width = max(table.viewport().width() - others, table.columnWidth(2)) - 12
        base = table.verticalHeader().defaultSectionSize()
        if table.rowCount():
            base = max(base, table.cellWidget(0, 6).sizeHint().height() + 4)
        fm = table.fontMetrics()
        for r in range(table.rowCount()):
            item = table.item(r, 2)
            text = item.text() if item is not None else ""
            lines_h = fm.boundingRect(0, 0, max(width, 1), 100000, Qt.TextWordWrap, text).height()
            table.setRowHeight(r, max(base, lines_h + 10))

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._fit_rows)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self._fit_rows)

    def _rows(self):
        return filter_rows(self._controller.anomalies, self._severity.currentData(), self._kind.currentData(),
                           self._etype.currentData())

    def refresh(self):
        anomalies = self._controller.anomalies
        e, w, i = counts(anomalies)
        text = f"{tr_ui('mc_count_errors', n=e)}    {tr_ui('mc_count_warnings', n=w)}"
        if self._controller.thresholds.include_info:
            text += f"    {tr_ui('mc_count_infos', n=i)}"
        self._counts.setText(text)
        rows = self._rows()
        self._table.setHorizontalHeaderLabels(_headers() + [""])
        self._table.setRowCount(len(rows))
        for r, (index, a) in enumerate(rows):
            for c, cell in enumerate(row_cells(a)):
                self._table.setItem(r, c, QTableWidgetItem(cell))
            button = QPushButton(tr_ui("mc_view"))
            button.clicked.connect(lambda _=False, idx=index: self._controller.view(idx))
            self._table.setCellWidget(r, 6, button)
        if rows:
            width = self._table.cellWidget(0, 6).sizeHint().width() + 16
            self._table.setColumnWidth(6, max(width, 90))
        self._fit_rows()

    def _export(self):
        fto_edit = getattr(self._controller.window, "fto_edit", None)
        start = export_start_path(fto_edit.text() if fto_edit is not None else "")
        path, chosen = QFileDialog.getSaveFileName(self, tr_ui("mc_export_title"), start, tr_ui("mc_export_filter"))
        if path:
            export_rows(self._rows(), export_path_with_suffix(path, chosen))


class ModelCheckController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.thresholds = mc.Thresholds()
        self.anomalies = []     # anomalies visibles (informations filtrees selon le parametre)
        self._all = []
        self._ran = False
        self._worker = None
        self._progress = None
        self._report = None
        self._gen = 0    # incremente par clear() : les resultats d'une detection perimee sont ignores
        self.act_run = self.act_report = self.act_toggle = self.act_clear = self.act_settings = None

    # --- actions (affichees dans le ruban) ---
    def build_actions(self):
        w = self.window
        self.act_run = QAction(tr_ui("mc_action_run"), w)
        self.act_run.triggered.connect(self.run)
        self.act_report = QAction(tr_ui("mc_action_report"), w)
        self.act_report.triggered.connect(self.show_report)
        self.act_toggle = QAction(tr_ui("mc_action_toggle"), w, checkable=True)
        self.act_toggle.setChecked(True)
        self.act_toggle.toggled.connect(self.set_symbols_visible)
        self.act_clear = QAction(tr_ui("mc_action_clear"), w)
        self.act_clear.triggered.connect(self.clear)
        self.act_settings = QAction(tr_ui("mc_action_settings"), w)
        self.act_settings.triggered.connect(self.open_settings)
        self.update_actions()

    def update_actions(self):
        if self.act_run is None:
            return
        has_model = self.window.current_model_data is not None
        self.act_run.setEnabled(has_model and self._worker is None)
        for act in (self.act_report, self.act_toggle, self.act_clear):
            act.setEnabled(has_model and self._ran)

    # --- execution ---
    def run(self):
        w = self.window
        if w.current_model_data is None or self._worker is not None or w.viewer is None:
            return
        worker = ModelCheckWorker(engine_view(w.current_model_data), self.thresholds, self)
        dialog = QProgressDialog(tr_ui("mc_progress_text"), tr_ui("mc_progress_cancel"), 0, 0, w)
        dialog.setWindowTitle(tr_ui("mc_progress_title"))
        dialog.setWindowModality(Qt.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.canceled.connect(worker.request_cancel)
        worker.progress.connect(lambda d, t: (dialog.setMaximum(t), dialog.setValue(d)))
        gen = self._gen
        worker.done.connect(lambda result, g=gen: self._on_done(result, g))
        worker.cancelled.connect(lambda g=gen: self._on_cancelled(g))
        worker.failed.connect(lambda message, g=gen: self._on_failed(message, g))
        self._worker, self._progress = worker, dialog
        self.update_actions()
        dialog.show()
        worker.start()

    def _finish(self):
        if self._progress is not None:
            self._progress.close()
            self._progress.deleteLater()
        worker = self._worker
        self._progress = None
        self._worker = None
        if worker is not None:
            worker.wait()
            worker.deleteLater()
        self.update_actions()

    def _status(self, text):
        self.window.log(text, "info")

    def _on_done(self, result, gen=None):
        self._finish()
        if gen is not None and gen != self._gen:
            return
        self._all = list(result)
        self._ran = True
        self._publish()

    def _on_cancelled(self, gen=None):
        self._finish()
        if gen is not None and gen != self._gen:
            return
        self._status(tr_ui("mc_status_cancelled"))

    def _on_failed(self, message, gen=None):
        self._finish()
        if gen is not None and gen != self._gen:
            return
        self._status(tr_ui("mc_status_failed", message=message))

    def _publish(self):
        th = self.thresholds
        self.anomalies = [a for a in self._all if th.include_info or a.severity != mc.INFO]
        viewer = self.window.viewer
        if viewer is not None:
            viewer.set_anomalies(self.anomalies, th)
            viewer.set_anomalies_visible(self.act_toggle.isChecked() if self.act_toggle is not None else True)
        self._status(summary_text(self.anomalies))
        if self._report is not None:
            self._report.refresh()
        self.update_actions()

    # --- actions de menu ---
    def show_report(self):
        if not self._ran:
            self._status(tr_ui("mc_report_no_results"))
            return
        if self._report is None:
            self._report = AnomalyReportDialog(self, self.window)
            self._report.setAttribute(Qt.WA_DeleteOnClose)
            self._report.finished.connect(lambda _=0: setattr(self, "_report", None))
        self._report.show()
        self._report.raise_()

    def set_symbols_visible(self, visible):
        if self.window.viewer is not None:
            self.window.viewer.set_anomalies_visible(bool(visible))

    def clear(self):
        self._gen += 1
        if self._worker is not None:
            self._worker.request_cancel()
        self._all, self.anomalies, self._ran = [], [], False
        viewer = self.window.viewer
        if viewer is not None:
            viewer.clear_anomalies()
            viewer.clear_selection()
        if self._report is not None:
            self._report.close()
        self.update_actions()

    def open_settings(self):
        dialog = ModelCheckSettingsDialog(self.thresholds, self.window)
        if dialog.exec() != QDialog.Accepted:
            return
        old, new = self.thresholds, dialog.values()
        self.thresholds = new
        self.window.save_config()
        if not self._ran:
            return
        detection_changed = any(getattr(old, f) != getattr(new, f) for f in new.__dataclass_fields__
                                if f not in ("include_info", "symbol_transparency_pct", "symbol_min_size_mm",
                                                "symbol_max_size_mm"))
        self._publish()
        if detection_changed:
            self._status(tr_ui("mc_status_rerun"))

    def view(self, index):
        viewer = self.window.viewer
        if viewer is None or not (0 <= index < len(self.anomalies)):
            return
        viewer.select_anomaly(index)
        viewer.focus_anomaly(index)

    def on_units_changed(self):
        """Apres un changement d'unite : rapport et fiche de l'anomalie active
        reaffiches dans la nouvelle unite. Renvoie True si la fiche l'a ete."""
        if self._report is not None:
            self._report.refresh()
        viewer = self.window.viewer
        index = viewer.active_anomaly_index() if viewer is not None else None
        if index is None or not (0 <= index < len(self.anomalies)):
            return False
        self.window._set_properties_message(anomaly_card_html(self.anomalies[index]))
        return True

    def on_model_changed(self):
        self.clear()

    def on_selection(self, selection_list):
        """Appele en tete de on_viewer_selection_changed. Renvoie True si la
        fiche de l'anomalie a ete affichee dans le panneau Proprietes."""
        viewer = self.window.viewer
        index = viewer.consume_anomaly_selection() if viewer is not None else None
        if index is None or not (0 <= index < len(self.anomalies)):
            return False
        self.window.current_analysis_selection = {}
        self.window._update_analysis_results_value_combo({})
        self.window._set_properties_message(anomaly_card_html(self.anomalies[index]))
        return True
