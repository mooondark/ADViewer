# -*- coding: utf-8 -*-
"""Police embarquee Be Vietnam Pro : vue 3D, interface, exports HTML ; secours si un fichier manque."""

import os
import shutil
import sys
from pathlib import Path

import pytest
import vtk
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import viewer_config

REGULAR, BOLD = "BeVietnamPro-Regular.ttf", "BeVietnamPro-Bold.ttf"


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _fonts_dir(tmp_path, monkeypatch, *names):
    for name in names:
        (tmp_path / name).write_text("")
    monkeypatch.setattr(viewer_config, "_FONTS_DIR", str(tmp_path))


def test_regular_text_uses_the_regular_font_file(tmp_path, monkeypatch):
    _fonts_dir(tmp_path, monkeypatch, REGULAR, BOLD)
    prop = vtk.vtkTextProperty()
    viewer_config.apply_vtk_font(prop)
    assert prop.GetFontFile() == str(tmp_path / REGULAR)
    assert prop.GetFontFamily() == 4      # VTK_FONT_FILE


def test_bold_text_uses_the_bold_font_file(tmp_path, monkeypatch):
    _fonts_dir(tmp_path, monkeypatch, REGULAR, BOLD)
    prop = vtk.vtkTextProperty()
    prop.BoldOn()
    viewer_config.apply_vtk_font(prop)
    assert prop.GetFontFile() == str(tmp_path / BOLD)


def test_falls_back_to_arial_when_the_font_file_is_missing(tmp_path, monkeypatch):
    _fonts_dir(tmp_path, monkeypatch)
    prop = vtk.vtkTextProperty()
    viewer_config.apply_vtk_font(prop)
    assert prop.GetFontFamilyAsString() == "Arial" and not prop.GetFontFile()


def test_accented_font_dir_still_renders_the_font(tmp_path, monkeypatch):
    target = tmp_path / "éà dossier"
    target.mkdir()
    shutil.copy(viewer_config.resource_path("font/" + REGULAR), target)

    def box(prop):
        prop.SetFontSize(40)
        out = [0] * 4
        vtk.vtkTextRenderer.GetInstance().GetBoundingBox(prop, "Poutre 123 WWWW", out, 96)
        return out

    arial = box(vtk.vtkTextProperty())
    monkeypatch.setattr(viewer_config, "_FONTS_DIR", str(target))
    prop = vtk.vtkTextProperty()
    viewer_config.apply_vtk_font(prop)
    assert box(prop) != arial


def test_register_app_fonts_makes_the_family_available(qapp):
    viewer_config.register_app_fonts()
    assert viewer_config.FONT_FAMILY in QFontDatabase.families()


def test_register_app_fonts_substitutes_segoe_when_files_are_missing(qapp, tmp_path, monkeypatch):
    _fonts_dir(tmp_path, monkeypatch)
    viewer_config.register_app_fonts()
    try:
        assert "segoe ui" in [n.lower() for n in QFont.substitutes(viewer_config.FONT_FAMILY)]
    finally:
        QFont.removeSubstitutions(viewer_config.FONT_FAMILY)


def test_font_face_css_embeds_each_present_file(tmp_path, monkeypatch):
    (tmp_path / BOLD).write_bytes(b"abc")
    monkeypatch.setattr(viewer_config, "_FONTS_DIR", str(tmp_path))
    css = viewer_config.font_face_css()
    assert css.count("@font-face") == 1
    assert "font-weight:700" in css and "url(data:font/ttf;base64,YWJj)" in css


def test_font_face_css_is_empty_without_files(tmp_path, monkeypatch):
    _fonts_dir(tmp_path, monkeypatch)
    assert viewer_config.font_face_css() == ""


@pytest.mark.parametrize("name", ["main_window.py", "ribbon.qml"])
def test_interface_no_longer_names_segoe(name):
    source = Path(viewer_config.resource_path(name)).read_text(encoding="utf-8")
    assert "Segoe" not in source
