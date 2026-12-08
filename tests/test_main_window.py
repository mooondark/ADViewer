# -*- coding: utf-8 -*-
"""Fenetre principale : configuration, charges, ruban et etat de l'API (config.ini dans un dossier temporaire)."""

import base64
import configparser
import os
import sys
from unittest.mock import MagicMock

import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QCheckBox

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ad_model_data
import main_window as mw
from viewer_config import tr_ui
from PySide6.QtQuick import QQuickItem
from PySide6.QtQuickWidgets import QQuickWidget
from PySide6.QtWidgets import QApplication
from viewer_config import register_app_fonts


def _new_window(tmp_path):
    app = QApplication.instance() or QApplication([])
    if app.platformName() == "offscreen":
        pytest.skip("VTK exige un vrai contexte OpenGL (lancer avec QT_QPA_PLATFORM=windows)")
    return mw.MainWindow(app=app)


@pytest.fixture(scope="module")
def _shared(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("viewer")
    patches = pytest.MonkeyPatch()
    patches.setattr(mw, "get_app_dir", lambda: str(tmp_path))
    patches.setattr(mw.UpdateCheckWorker, "start", lambda self: None)     # pas de reseau
    w = _new_window(tmp_path)
    yield w
    w.close()
    w.deleteLater()
    patches.undo()


@pytest.fixture
def window(_shared):
    """Une seule fenetre pour tout le module (la creer coute plusieurs secondes), remise a zero entre les tests."""
    yield _shared
    w = _shared
    w.api_server_process, w.api_server_started_by_viewer, w.project_session = None, False, None
    w._suspend_config_save = False
    w.act_minimap_bottom_left.trigger()
    w.act_minimap_size_large.trigger()
    w.minimap_btn.setChecked(False)
    w.chk_grid.setChecked(True)
    w.zoom_window_btn.setChecked(False)
    w.apply_theme("light")
    w._update_api_button_state()
    w.current_model_data = None
    w._update_window_title()


def _saved(window):
    window.save_config()
    cfg = configparser.ConfigParser()
    cfg.read(window._config_path(), encoding="utf-8")
    return cfg


def test_save_config_writes_the_defaults_without_leaving_a_temp_file(window):
    cfg = _saved(window)
    general = cfg["general"]
    assert general["theme"] == window.theme_name
    assert (general["minimap_corner"], general["minimap_size"]) == ("bottom_left", "large")
    assert general["minimap_visible"] == "false" and general["grid_visible"] == "true"
    assert not os.path.exists(window._config_path() + ".tmp")
    assert {"general", "styles", "colors"} <= set(cfg.sections())


def test_save_config_follows_the_ui_state(window):
    window.act_minimap_bottom_right.trigger()
    window.act_minimap_size_small.trigger()
    window.minimap_btn.setChecked(True)
    window.chk_grid.setChecked(False)
    general = _saved(window)["general"]
    assert (general["minimap_corner"], general["minimap_size"]) == ("bottom_right", "small")
    assert general["minimap_visible"] == "true" and general["grid_visible"] == "false"


def test_save_config_does_nothing_while_saving_is_suspended(window):
    window._suspend_config_save = True
    os.remove(window._config_path())
    window.save_config()
    assert not os.path.exists(window._config_path())


def test_html_export_loads_defaults_to_off_and_survives_a_reload(window):
    assert window.html_export_loads is False
    assert _saved(window)["general"]["html_export_loads"] == "0"
    window.html_export_loads = True
    try:
        assert _saved(window)["general"]["html_export_loads"] == "1"
        window.html_export_loads = False
        window._load_or_create_config()
        assert window.html_export_loads is True
    finally:
        window.html_export_loads = False
        window.save_config()


def test_html_export_grid_defaults_to_on_and_survives_a_reload(window):
    assert window.html_export_grid is True
    assert _saved(window)["general"]["html_export_grid"] == "1"
    window.html_export_grid = False
    try:
        assert _saved(window)["general"]["html_export_grid"] == "0"
        window.html_export_grid = True
        window._load_or_create_config()
        assert window.html_export_grid is False
    finally:
        window.html_export_grid = True
        window.save_config()


def test_html_export_wire_defaults_to_on_and_survives_a_reload(window):
    assert window.html_export_wire is True
    assert _saved(window)["general"]["html_export_wire"] == "1"
    window.html_export_wire = False
    try:
        assert _saved(window)["general"]["html_export_wire"] == "0"
        window.html_export_wire = True
        window._load_or_create_config()
        assert window.html_export_wire is False
    finally:
        window.html_export_wire = True
        window.save_config()


def test_html_export_loads_hidden_defaults_to_on_and_survives_a_reload(window):
    assert window.html_export_loads_hidden is True
    assert _saved(window)["general"]["html_export_loads_hidden"] == "1"
    window.html_export_loads_hidden = False
    try:
        assert _saved(window)["general"]["html_export_loads_hidden"] == "0"
        window.html_export_loads_hidden = True
        window._load_or_create_config()
        assert window.html_export_loads_hidden is False
    finally:
        window.html_export_loads_hidden = True
        window.save_config()


def test_html_export_dialog_reports_its_checkboxes(window):
    dialog = mw.HtmlExportOptionsDialog(False, True, False, False, window)
    assert dialog.get_loads() is False and dialog.get_loads_hidden() is True and dialog.get_grid() is False and dialog.get_wire() is False
    dialog = mw.HtmlExportOptionsDialog(True, False, True, True, window)
    assert dialog.get_loads() is True and dialog.get_loads_hidden() is False and dialog.get_grid() is True and dialog.get_wire() is True and dialog.windowTitle() == mw.tr_ui("html_export_dialog_title")


def test_loads_hidden_checkbox_follows_the_loads_checkbox(window):
    dialog = mw.HtmlExportOptionsDialog(False, True, True, True, window)
    assert not dialog._loads_hidden.isEnabled()
    dialog._loads.setChecked(True)
    assert dialog._loads_hidden.isEnabled()


def test_html_export_dialog_applies_and_saves_the_choice(window, monkeypatch):
    class Accepted:
        def __init__(self, loads, loads_hidden, grid, wire, parent): pass
        def exec(self): return mw.QDialog.Accepted
        def get_loads(self): return True
        def get_loads_hidden(self): return False
        def get_grid(self): return False
        def get_wire(self): return False
    saved = []
    monkeypatch.setattr(mw, "HtmlExportOptionsDialog", Accepted)
    monkeypatch.setattr(window, "save_config", lambda: saved.append(1))
    window.open_html_export_dialog()
    try:
        assert window.html_export_loads is True and window.html_export_loads_hidden is False and window.html_export_grid is False and window.html_export_wire is False and saved == [1]
    finally:
        window.html_export_loads = False
        window.html_export_loads_hidden = True
        window.html_export_grid = True
        window.html_export_wire = True


class _Process:
    def __init__(self, exit_code=None):
        self.exit_code = exit_code

    def poll(self):
        return self.exit_code

    def terminate(self):
        self.exit_code = 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.exit_code = -9


def _key(window, obj):
    return next(k for k, v in window.ribbon.bridge._buttons.items() if v is obj)


# --- cases et echelles de charges ---------------------------------------------

class _Spy:
    """Appels a _mark_loads_dirty et messages du journal."""

    def __init__(self):
        self.dirty, self.logs = [], []


@pytest.fixture
def loads(window, monkeypatch):
    spy = _Spy()
    monkeypatch.setattr(window, "_mark_loads_dirty", lambda *kinds: spy.dirty.append(kinds))
    monkeypatch.setattr(window, "log", lambda text, level="info": spy.logs.append(text))
    return spy


@pytest.mark.parametrize("kind", ["punctual", "linear", "planar"])
def test_load_checkbox_shows_or_hides_that_kind_of_loads(window, loads, kind):
    chk = getattr(window, f"chk_{kind}_loads")
    states = []
    for _ in range(2):
        chk.setChecked(not chk.isChecked())
        states.append(chk.isChecked())
        assert getattr(window.viewer, f"_show_{kind}_loads") == chk.isChecked()
    assert loads.dirty == [(kind,), (kind,)]
    assert loads.logs == [mw.tr_log(f"show_{kind}_loads_{'on' if v else 'off'}") for v in states]


@pytest.mark.parametrize("kind", ["punctual", "linear", "planar"])
def test_load_scale_spinbox_sets_the_viewer_scale_with_a_floor(window, loads, kind):
    spin = getattr(window, f"spin_{kind}_load_scale")
    old_min = spin.minimum()
    try:
        spin.setMinimum(0.0)
        spin.setValue(2.5)
        assert getattr(window.viewer, f"{kind}_load_scale") == 2.5
        spin.setValue(0.0)
        assert getattr(window.viewer, f"{kind}_load_scale") == 0.1
    finally:
        spin.setMinimum(old_min)
        spin.setValue(max(1.0, old_min))
    assert loads.dirty[:2] == [(kind,), (kind,)]


# --- titre de la fenetre -----------------------------------------------------

def test_window_title_shows_the_open_file_only_while_a_model_is_loaded(window):
    base = f"{mw.tr_ui('app_title')} - v{mw.APP_VERSION}"
    window.fto_edit.setText(r"C:\dossier\exemple.fto")
    window._update_window_title()
    assert window.windowTitle() == base                       # champ rempli mais aucun modele charge
    window.current_model_data = {"lines": []}
    window._update_window_title()
    assert window.windowTitle() == base + " (exemple.fto)"
    window.fto_edit.setText("")
    window._update_window_title()
    assert window.windowTitle() == base


# --- ruban -------------------------------------------------------------------

def test_ribbon_has_every_tab_in_order_and_hides_the_driven_widgets(window):
    titles = [t["title"] for t in window.ribbon.bridge.model]
    keys = ["ribbon_tab_home", "ribbon_tab_view", "ribbon_tab_selection", "ribbon_tab_tools",
            "ribbon_tab_check", "menu_settings", "menu_help"]
    assert titles == [mw.tr_ui(k) for k in keys]
    assert not window.fit_btn.isVisible() and not window.transparency_slider.isVisible()


def test_tools_tab_has_cad_group_between_display_and_calc(window):
    tools = next(t for t in window.ribbon.bridge.model if t["title"] == tr_ui("ribbon_tab_tools"))
    groups = [g["title"] for g in tools["groups"]]
    assert groups == [tr_ui(k) for k in ("ribbon_group_display", "ribbon_group_cad", "ribbon_group_calc")]
    cad = tools["groups"][1]["items"]
    assert [i["id"] for i in cad] == [_key(window, window.measure_distance_btn), _key(window, window.measure_angle_btn)]
    for kind in ("measure_distance", "measure_angle"):
        colors = {}
        for theme in ("light", "dark"):
            window.apply_theme(theme)
            colors[theme] = _opaque_colors(window._make_view_icon(kind))
        assert colors["light"] and colors["dark"] and colors["light"] != colors["dark"]


def test_a_ribbon_click_drives_the_real_button(window):
    assert not window.zoom_window_btn.isChecked()
    window.ribbon.bridge.trigger(_key(window, window.zoom_window_btn))
    assert window.zoom_window_btn.isChecked()


def test_ribbon_follows_the_theme(window):
    window.apply_theme("light")
    assert window.ribbon.bridge.theme["panel"] == "#dde4ee"
    window.apply_theme("dark")
    assert window.ribbon.bridge.theme["panel"] != "#dde4ee"


# --- etat de l'API -----------------------------------------------------------

def test_api_buttons_when_the_api_is_stopped(window):
    window._update_api_button_state()
    bridge, off_key = window.ribbon.bridge, _key(window, window.api_off_btn)
    assert not window.api_restart_btn.isEnabled()
    assert bridge.checked(off_key, 0) and not bridge.checked(_key(window, window.api_on_btn), 0)


def test_api_buttons_when_the_api_is_running_and_icons_reload(window):
    window.api_server_process = _Process()
    icon_rev = window.ribbon.bridge.iconRev
    window._update_api_button_state()
    bridge = window.ribbon.bridge
    assert window.api_restart_btn.isEnabled()
    assert bridge.checked(_key(window, window.api_on_btn), 0) and not bridge.checked(_key(window, window.api_off_btn), 0)
    assert bridge.iconRev > icon_rev


def test_a_dead_api_process_is_forgotten(window):
    window.api_server_process = _Process(exit_code=1)
    window.api_server_started_by_viewer = True
    window._update_api_button_state()
    assert window.api_server_process is None and window.api_server_started_by_viewer is False


# --- demarrage et redemarrage de l'API --------------------------------------

def test_start_api_with_a_missing_executable_warns_and_does_not_start(window, monkeypatch, tmp_path):
    warned = []
    monkeypatch.setattr(mw.QMessageBox, "warning", lambda *a: warned.append(a))
    window.api_server_exe = str(tmp_path / "nope.exe")
    window.start_api_server()
    assert warned and window.api_server_process is None


def test_start_api_launches_the_executable_and_checks_the_licence(window, monkeypatch, tmp_path):
    exe = tmp_path / "api.exe"
    exe.write_text("")
    launched, licence = [], []
    monkeypatch.setattr(mw.subprocess, "Popen", lambda cmd, **kw: launched.append(cmd) or _Process())
    monkeypatch.setattr(window, "check_licence_after_api_start", lambda: licence.append(1))
    window.api_server_exe = str(exe)
    window.start_api_server()
    assert launched == [[str(exe), "/console"]] and licence == [1]
    assert window.api_server_started_by_viewer and window.api_restart_btn.isEnabled()


def test_restart_api_reports_success_or_timeout(window, monkeypatch, tmp_path):
    exe = tmp_path / "api.exe"
    exe.write_text("")
    window.api_server_exe = str(exe)
    monkeypatch.setattr(mw.subprocess, "Popen", lambda cmd, **kw: _Process())
    monkeypatch.setattr(mw, "wait_for_api", lambda host: True)
    assert window._restart_api_server() is True
    monkeypatch.setattr(mw, "wait_for_api", lambda host: False)
    assert window._restart_api_server() is False


def test_restart_api_fails_when_the_executable_is_missing_or_cannot_start(window, monkeypatch, tmp_path):
    window.api_server_exe = str(tmp_path / "nope.exe")
    assert window._restart_api_server() is False
    exe = tmp_path / "api.exe"
    exe.write_text("")
    window.api_server_exe = str(exe)

    def boom(cmd, **kw):
        raise OSError("not executable")

    monkeypatch.setattr(mw.subprocess, "Popen", boom)
    assert window._restart_api_server() is False


def test_reset_between_loads_restarts_the_api_only_when_results_are_open(window, monkeypatch):
    restarts = []
    monkeypatch.setattr(window, "_restart_api_server", lambda: restarts.append(1) or True)
    assert window._reset_api_between_model_loads_if_needed() is True and not restarts   # pas de session

    session = mw.ProjectSessionManager("http://x")
    window.project_session = session
    assert window._reset_api_between_model_loads_if_needed() is True and not restarts   # session sans resultats

    session.keep_open = session.has_results = True
    resets = []
    monkeypatch.setattr(session, "reset_api_session", lambda: resets.append(1))
    assert window._reset_api_between_model_loads_if_needed() is True
    assert restarts == [1] and resets == [1] and window.project_session is None


# --- configuration : valeurs par defaut et lectures du viewer -------------------

def test_is_checked_uses_the_default_only_for_a_missing_widget(window):
    assert window._is_checked(None) is False and window._is_checked(None, True) is True
    box = QCheckBox()
    box.setChecked(True)
    assert window._is_checked(box) is True and window._is_checked(box, False) is True
    box.setChecked(False)
    assert window._is_checked(box, True) is False


def test_config_general_falls_back_to_the_defaults_when_widgets_are_missing(window, monkeypatch):
    for name in ("chk_grid", "minimap_btn", "act_minimap_bottom_right", "act_minimap_size_small"):
        monkeypatch.setattr(window, name, None)
    general = window._config_general()
    assert general["grid_visible"] == "true" and general["minimap_visible"] == "false"
    assert (general["minimap_corner"], general["minimap_size"]) == ("bottom_left", "large")


def test_config_reads_the_grid_steps_and_the_clip_colors_from_the_viewer(window, monkeypatch):
    monkeypatch.setattr(window.viewer, "get_grid_step", lambda: (3.5, 7.5))
    monkeypatch.setattr(window.viewer, "get_clip_box_style", lambda: ((0.1, 0.2, 0.3), (0.4, 0.5, 0.6)))
    general, colors = window._config_general(), window._config_colors()
    assert (general["grid_step_x"], general["grid_step_y"]) == ("3.5", "7.5")
    assert colors["clip_box_color"] == "0.100000,0.200000,0.300000"
    assert colors["clip_edge_color"] == "0.400000,0.500000,0.600000"


# --- ruban : widgets pilotes, icones, theme --------------------------------------

def test_ribbon_sits_first_and_reparents_then_hides_the_driven_widgets(window):
    assert window._root_layout.itemAt(0).widget() is window.ribbon
    for widget in (window.fit_btn, window.transparency_slider, window.transparency_value_label,
                   window.profiles_transparency_value_label):
        assert widget.parent() is window and widget.isHidden()


def _opaque_colors(icon):
    img = icon.pixmap(64, 64).toImage().convertToFormat(QImage.Format_ARGB32)
    return {img.pixelColor(x, y).rgb() & 0xFFFFFF for x in range(img.width()) for y in range(img.height())
            if img.pixelColor(x, y).alpha() > 200}


def test_embedded_svg_icons_are_black_in_the_light_theme_and_white_in_the_dark_theme(window, monkeypatch):
    monkeypatch.setattr(window, "theme_name", "light")
    assert _opaque_colors(window._file_svg_icon("help_about")) == {0x000000}
    monkeypatch.setattr(window, "theme_name", "dark")
    assert _opaque_colors(window._file_svg_icon("help_about")) == {0xFFFFFF}


def test_html_export_button_follows_ifc(window, monkeypatch):
    home = window.ribbon.bridge.model[0]
    group = next(g for g in home["groups"] if g["title"] == tr_ui("ribbon_group_export"))
    assert [i["label"] for i in group["items"]] == [tr_ui("ribbon_ifc"), tr_ui("ribbon_html")]
    assert group["items"][1]["id"] == _key(window, window.act_export_html)
    for theme, color in (("light", 0x000000), ("dark", 0xFFFFFF)):
        window.apply_theme(theme)
        assert _opaque_colors(window.act_export_html.icon()) == {color}
    called = []
    monkeypatch.setattr(mw.QMessageBox, "warning", lambda parent, title, text: called.append(text))
    window.ribbon.bridge.trigger(group["items"][1]["id"])
    assert called == [tr_ui("export_html_no_model")]


def test_html_icon_declares_a_recolorable_fill():
    svg = base64.b64decode("".join(mw.MainWindow._SVG_VECTOR_DATA["export_html"]))
    assert b'fill="#000000"' in svg


def _max_alpha(button):
    img = button.icon().pixmap(48, 48).toImage().convertToFormat(QImage.Format_ARGB32)
    return max(img.pixelColor(x, y).alpha() for x in range(img.width()) for y in range(img.height()))


def test_api_icons_are_dimmed_when_the_action_is_not_available(window):
    window._update_api_button_state()                      # API arretee : seul Arreter est disponible
    assert _max_alpha(window.api_on_btn) < 120 and _max_alpha(window.api_restart_btn) < 120
    assert _max_alpha(window.api_off_btn) > 200
    window.api_server_process = _Process()                 # API demarree : Demarrer n'est plus disponible
    window._update_api_button_state()
    assert _max_alpha(window.api_on_btn) > 200 and _max_alpha(window.api_restart_btn) > 200
    assert _max_alpha(window.api_off_btn) < 120


# --- API : demarrage, redemarrage, reinitialisation ------------------------------

@pytest.fixture
def logs(window, monkeypatch):
    out = []
    monkeypatch.setattr(window, "log", lambda text, level="info": out.append((text, level)))
    return out


class _Popen:
    """Remplace subprocess.Popen : enregistre les appels, ou leve `error`."""

    def __init__(self, error=None):
        self.calls, self.error = [], error

    def __call__(self, cmd, **kwargs):
        if self.error:
            raise self.error
        self.calls.append((cmd, kwargs))
        return _Process()


def _exe(tmp_path):
    exe = tmp_path / "api.exe"
    exe.write_text("")
    return exe


def test_start_api_does_nothing_when_it_is_already_running(window, monkeypatch, tmp_path):
    popen = _Popen()
    monkeypatch.setattr(mw.subprocess, "Popen", popen)
    window.api_server_exe = str(_exe(tmp_path))
    window.api_server_process = _Process()
    window.start_api_server()
    assert popen.calls == []


def test_start_api_runs_in_the_executable_folder_and_names_the_error_class(window, monkeypatch, logs, tmp_path):
    exe = _exe(tmp_path)
    window.api_server_exe = str(exe)
    popen = _Popen()
    monkeypatch.setattr(mw.subprocess, "Popen", popen)
    monkeypatch.setattr(window, "check_licence_after_api_start", lambda: None)
    window.start_api_server()
    assert popen.calls[0][1]["cwd"] == str(tmp_path)
    window.api_server_process = None
    monkeypatch.setattr(mw.subprocess, "Popen", _Popen(OSError()))          # message vide : on log le nom de la classe
    monkeypatch.setattr(mw.QMessageBox, "critical", lambda *a: None)
    window.start_api_server()
    assert any("OSError" in text for text, level in logs if level == "error")


def test_restart_api_with_an_unknown_executable_never_starts_a_process(window, monkeypatch, logs, tmp_path):
    popen = _Popen()
    monkeypatch.setattr(mw.subprocess, "Popen", popen)
    for exe in ("", str(tmp_path / "nope.exe")):
        window.api_server_exe = exe
        assert window._restart_api_server() is False
    assert popen.calls == []
    assert [level for text, level in logs] == ["error", "error"]


def test_restart_api_stops_the_old_process_quietly_and_marks_the_new_one(window, monkeypatch, logs, tmp_path):
    exe = _exe(tmp_path)
    window.api_server_exe = str(exe)
    old = window.api_server_process = _Process()
    popen = _Popen()
    monkeypatch.setattr(mw.subprocess, "Popen", popen)
    monkeypatch.setattr(mw, "wait_for_api", lambda host: True)
    assert window._restart_api_server() is True
    assert old.exit_code == 0 and window.api_server_process is not old        # l'ancien processus est arrete
    assert mw.tr_log("api_server_stopped") not in [text for text, level in logs]   # sans message d'arret
    assert window.api_server_started_by_viewer is True
    assert popen.calls[0][1]["cwd"] == str(tmp_path)


def test_restart_api_names_the_error_class_when_the_message_is_empty(window, monkeypatch, logs, tmp_path):
    window.api_server_exe = str(_exe(tmp_path))
    monkeypatch.setattr(mw.subprocess, "Popen", _Popen(OSError()))
    assert window._restart_api_server() is False
    assert any("OSError" in text for text, level in logs if level == "error")


@pytest.mark.parametrize("keep_open, has_results, restarts", [(False, False, 0), (True, False, 0),
                                                             (False, True, 0), (True, True, 1)])
def test_reset_between_loads_needs_both_an_open_session_and_results(window, monkeypatch, keep_open, has_results, restarts):
    calls = []
    monkeypatch.setattr(window, "_restart_api_server", lambda: calls.append(1) or True)
    session = mw.ProjectSessionManager("http://x")
    session.keep_open, session.has_results = keep_open, has_results
    monkeypatch.setattr(session, "reset_api_session", lambda: None)
    window.project_session = session
    assert window._reset_api_between_model_loads_if_needed() is True
    assert len(calls) == restarts


# --- reglages : ces tests reconstruisent les actions, donc a placer en dernier
# (le ruban de la fenetre partagee pointerait ensuite sur les anciennes actions) ---

DIALOG_ACTIONS = {
    "act_line_widths": "open_settings_dialog", "act_png_export": "open_png_export_dialog",
    "act_html_export": "open_html_export_dialog",
    "act_units": "open_units_dialog", "act_calc_ef": "open_calc_ef_dialog",
    "act_scene_light": "open_scene_light_dialog", "act_clip_margin": "open_clip_margin_dialog",
    "act_grid": "open_grid_dialog", "act_api_server": "open_configuration_dialog",
    "act_api_url": "open_api_url_dialog",
}


def _rebuild_with_recorder(window, monkeypatch, *methods):
    calls = []
    for m in methods:
        monkeypatch.setattr(window, m, lambda *a, _m=m: calls.append((_m,) + a))
    window._build_settings_actions()
    return calls


def test_each_settings_dialog_action_runs_its_dialog(window, monkeypatch):
    calls = _rebuild_with_recorder(window, monkeypatch, *DIALOG_ACTIONS.values())
    for attr in DIALOG_ACTIONS:
        getattr(window, attr).trigger()
    assert [c[0] for c in calls] == list(DIALOG_ACTIONS.values())


def test_radio_actions_apply_their_value_and_are_exclusive(window, monkeypatch):
    calls = _rebuild_with_recorder(window, monkeypatch, "apply_theme", "apply_view_projection",
                                   "apply_minimap_corner", "apply_minimap_size", "apply_language")
    window.act_theme_dark.trigger()
    window.act_theme_light.trigger()
    window.act_view_projection_orthogonal.trigger()
    window.act_minimap_bottom_right.trigger()
    window.act_minimap_size_small.trigger()
    window.act_languages[1].trigger()
    assert calls == [("apply_theme", "dark"), ("apply_theme", "light"),
                     ("apply_view_projection", "orthogonal"), ("apply_minimap_corner", "bottom_right"),
                     ("apply_minimap_size", "small"), ("apply_language", "en")]
    assert window.act_theme_light.isChecked() and not window.act_theme_dark.isChecked()
    assert not window.act_minimap_bottom_left.isChecked() and window.act_minimap_bottom_right.isChecked()


def test_settings_actions_start_with_the_documented_defaults(window):
    window._build_settings_actions()
    assert window.act_minimap_bottom_left.isChecked() and window.act_minimap_size_large.isChecked()
    assert [a.isChecked() for a in window.act_languages] == [code == mw.get_language() for code in mw.LANGUAGES]
    assert [a.text() for a in window.act_languages] == [label for label, _m in mw.LANGUAGES.values()]


# --- mode d'affichage et transparences par defaut ------------------------------
def test_startup_uses_profiles_hidden_and_the_default_transparencies(window):
    assert window.cmb_display_mode.currentData() == "profiles_hidden"
    assert window.viewer._display_mode == "profiles_hidden"
    assert (window.transparency_slider.value(), window.profiles_transparency_slider.value()) == (20, 0)
    assert (window.viewer._transparency_percent, window.viewer._profiles_transparency_percent) == (20, 0)
    assert window.transparency_value_label.text() == tr_ui("transparency_value", value=20)
    assert window.profiles_transparency_value_label.text() == tr_ui("transparency_value", value=0)
    assert window.transparency_slider.isEnabled() and window.profiles_transparency_slider.isEnabled()
    assert window.chk_color_by_section.isEnabled() and window.chk_planar_thickness.isEnabled()


class _IdleLoadWorker:
    def __init__(self, *args, **kwargs):
        self.log = self.progress = self.success = self.error = self.version_refused = self.finished = MagicMock()
        self.session_manager = None

    def start(self):
        pass

    def isRunning(self):
        return False


def _set_mode(window, mode):
    window.cmb_display_mode.blockSignals(True)
    window.cmb_display_mode.setCurrentIndex(window.cmb_display_mode.findData(mode))
    window.cmb_display_mode.blockSignals(False)
    window.viewer.set_display_mode(mode)


def _beams(count):
    section_objects = {1: {"name": "IPE 300", "type": "I_SYMETRIC"}}
    lines, sections = [], []
    for i in range(count):
        p1, p2 = {"x": 0.0, "y": float(i), "z": 0.0}, {"x": 4.0, "y": float(i), "z": 0.0}
        element = {"generalBeamType": "Beam", "section": {"value": 1}, "sectionOrientationAngle": 0.0,
                   "geomPtStart": p1, "geomPtEnd": p2}
        sections.append(ad_model_data._build_line_section_render(element, p1, p2, section_objects))
        lines.append([(p1["x"], p1["y"], p1["z"]), (p2["x"], p2["y"], p2["z"])])
    return ad_model_data.build_model_data({"lines": lines, "line_sections": sections,
                                           "line_properties": [{"section": "IPE 300"} for _ in lines]})


@pytest.fixture
def loader(window, monkeypatch, tmp_path):
    """load(model) : load_model() reel sans thread, puis la reponse du worker."""
    fto = tmp_path / "m.fto"
    fto.write_bytes(b"")
    monkeypatch.setattr(mw, "LoadModelWorker", _IdleLoadWorker)

    def load(model=None, error=None):
        window.fto_edit.setText(str(fto))
        window.load_model()
        if error is None:
            window.on_model_loaded(model)
        else:
            window.on_model_error(error)
        window.set_loading(False)

    yield load
    window.worker = None
    window.transparency_slider.setValue(20)
    window.profiles_transparency_slider.setValue(0)
    _set_mode(window, "profiles_hidden")


@pytest.mark.parametrize("mode", ["wireframe", "profiles_hidden", "profiles_full", "profiles_wire"])
def test_loading_a_model_keeps_the_display_mode(window, loader, mode):
    _set_mode(window, mode)
    loader(_beams(1))
    profiles = mode in mw._PROFILE_MODES
    assert window.cmb_display_mode.currentData() == mode
    assert window.viewer._display_mode == mode
    assert (window.viewer._profiles_actor is not None) == profiles
    assert window.chk_planar_thickness.isEnabled() == profiles
    assert window.chk_color_by_section.isEnabled() == (mode != "profiles_wire")


def test_a_failed_load_keeps_the_display_mode(window, loader):
    _set_mode(window, "profiles_full")
    loader(error="boom")
    assert window.cmb_display_mode.currentData() == "profiles_full"
    assert window.viewer._display_mode == "profiles_full"


def test_a_second_load_shows_the_profiles_of_the_new_model(window, loader):
    _set_mode(window, "profiles_hidden")
    loader(_beams(1))
    one = window.viewer._profiles_base_pd.GetNumberOfCells()
    loader(_beams(2))
    assert window.viewer._profiles_base_pd.GetNumberOfCells() == 2 * one > 0


def test_a_model_without_linear_elements_loads_in_profile_mode(window, loader):
    _set_mode(window, "profiles_hidden")
    loader(_beams(0))
    assert window.viewer._display_mode == "profiles_hidden"


def test_loading_keeps_the_transparencies_set_by_the_user(window, loader):
    window.transparency_slider.setValue(40)
    window.profiles_transparency_slider.setValue(10)
    loader(_beams(1))
    assert (window.viewer._transparency_percent, window.viewer._profiles_transparency_percent) == (40, 10)


def test_leaving_profiles_after_a_load_removes_the_profiles(window, loader):
    _set_mode(window, "profiles_hidden")
    loader(_beams(1))
    assert window.viewer._profiles_actor is not None
    window.cmb_display_mode.setCurrentIndex(window.cmb_display_mode.findData("wireframe"))
    assert window.viewer._display_mode == "wireframe" and window.viewer._profiles_actor is None


def test_html_page_view_buttons_get_the_viewer_icons_of_the_current_theme(window):
    by_theme = {}
    for theme in ("light", "dark"):
        window.apply_theme(theme)
        urls = window._html_view_icons()
        assert list(urls) == ["fit", "front", "top", "right", "iso", "distance", "angle", "mode_profiles", "mode_wire"]
        for url in urls.values():
            head, data = url.split(",", 1)
            assert head == "data:image/png;base64"
            image = mw.QPixmap()
            assert image.loadFromData(base64.b64decode(data), "PNG") and image.width() >= 24
        assert len(set(urls.values())) == 9
        by_theme[theme] = urls
    assert all(by_theme["light"][name] != by_theme["dark"][name] for name in by_theme["light"])



def test_every_ribbon_tab_fits_a_1536_pixel_wide_window(window):
    """1536 px : largeur logique d'un ecran 1920 a 125 %. Ruban de 1520 px, marges de 6 px."""
    register_app_fonts()
    widget = window.findChildren(QQuickWidget)[0]
    root = widget.rootObject()
    body = root.findChild(QQuickItem, "body")
    widths = {}
    for index, tab in enumerate(widget.bridge.model):
        root.setProperty("cur", index)
        for _ in range(3):
            QApplication.processEvents()
        body.ensurePolished()
        widths[tab["title"]] = body.implicitWidth()
    root.setProperty("cur", 0)
    assert {title: w for title, w in widths.items() if w > 1508} == {}
