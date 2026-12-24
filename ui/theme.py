"""Cores e folha de estilo dos temas escuro e claro."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    background: str
    card: str
    field: str
    border: str
    border_strong: str
    text: str
    muted: str
    accent: str
    accent_hover: str
    on_accent: str
    hover: str
    selection: str
    diamond: str
    ok: str
    warn: str
    error: str


DARK = Palette(
    background="#060C18", card="#0D1626", field="#091120", border="#1A2840", border_strong="#2A3D5E",
    text="#E7EEF8", muted="#8A9BB8", accent="#22D3EE", accent_hover="#67E3F5", on_accent="#04212A",
    hover="#15223A", selection="#155E75", diamond="#F6C453", ok="#34D399", warn="#FBBF24", error="#F87171",
)
LIGHT = Palette(
    background="#EDF1F7", card="#FFFFFF", field="#F7F9FC", border="#D6DFEB", border_strong="#B4C2D6",
    text="#13203A", muted="#586984", accent="#0E7490", accent_hover="#155E75", on_accent="#FFFFFF",
    hover="#E4EAF3", selection="#A5E3EF", diamond="#9A5B00", ok="#047857", warn="#B45309", error="#C02626",
)


def palette(name: str) -> Palette:
    return LIGHT if name == "light" else DARK


def stylesheet(p: Palette, check_image: str = "", arrow_image: str = "") -> str:
    return f"""
* {{ font-family: "Segoe UI", "Noto Sans", sans-serif; font-size: 10pt; color: {p.text}; }}
QMainWindow, QDialog, QWidget#root {{ background: {p.background}; }}
QLabel, QCheckBox {{ background: transparent; }}
QFrame#card {{ background: {p.card}; border: 1px solid {p.border}; border-radius: 12px; }}
QLabel#appTitle {{ font-size: 13pt; font-weight: 600; }}
QLabel#panelTitle {{ font-size: 11pt; font-weight: 600; }}
QLabel#muted, QLabel#statLabel {{ color: {p.muted}; }}
QLabel#statValue {{ font-size: 20pt; font-weight: 600; }}
QLabel#statusText {{ font-weight: 600; }}

QLineEdit {{ background: {p.field}; border: 1px solid {p.border_strong}; border-radius: 8px;
    padding: 7px 10px; selection-background-color: {p.selection}; selection-color: {p.text}; }}
QLineEdit:focus {{ border-color: {p.accent}; }}
QSpinBox, QTimeEdit {{ background: {p.field}; border: 1px solid {p.border_strong}; border-radius: 8px; padding: 6px 8px; }}
QSpinBox:focus, QTimeEdit:focus {{ border-color: {p.accent}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 18px; border: none; background: transparent; }}
QComboBox {{ background: {p.field}; border: 1px solid {p.border_strong}; border-radius: 8px; padding: 6px 10px; }}
QComboBox::drop-down {{ border: none; background: transparent; width: 26px; }}
QComboBox::down-arrow {{ image: url("{arrow_image}"); width: 16px; height: 16px; }}
QComboBox:focus {{ border-color: {p.accent}; }}
QComboBox QAbstractItemView {{ background: {p.card}; border: 1px solid {p.border_strong}; outline: none;
    selection-background-color: {p.selection}; selection-color: {p.text}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {p.border_strong}; border-radius: 4px;
    background: {p.field}; }}
QCheckBox::indicator:checked {{ background: {p.accent}; border-color: {p.accent}; image: url("{check_image}"); }}
QCheckBox::indicator:focus {{ border-color: {p.accent}; }}
QLineEdit:read-only {{ color: {p.muted}; border-color: {p.border}; }}

QPushButton, QToolButton {{ background: {p.card}; border: 1px solid {p.border_strong}; border-radius: 8px;
    padding: 7px 14px; }}
QToolButton {{ padding: 7px; }}
QPushButton:hover, QToolButton:hover {{ background: {p.hover}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {p.accent}; }}
QPushButton:disabled {{ color: {p.muted}; border-color: {p.border}; }}
QToolButton::menu-indicator {{ image: none; }}
QPushButton#toggle {{ padding: 7px 10px; font-weight: 600; }}
QPushButton#toggle:checked {{ background: {p.card}; }}
QPushButton#toggle[current="true"] {{ border-color: {p.accent}; background: {p.hover}; }}
QPushButton#toggle:focus {{ border-style: dashed; }}
QPushButton#segment {{ padding: 6px 14px; font-weight: 600; }}
QPushButton#segment:checked {{ background: {p.accent}; border-color: {p.accent}; color: {p.on_accent}; }}
QPushButton#chip {{ padding: 4px 12px; border-radius: 12px; background: transparent;
                    border-color: {p.border_strong}; color: {p.muted}; }}
QPushButton#chip:focus {{ border-color: {p.border_strong}; border-style: dashed; }}
QPushButton#chip:hover {{ background: {p.hover}; color: {p.text}; }}
QPushButton#chip:checked {{ background: {p.hover}; border-color: {p.accent}; border-style: solid; color: {p.text}; }}
QPushButton#chip:checked:focus {{ border-style: dashed; }}
QPushButton#primary {{ background: {p.accent}; border-color: {p.accent}; color: {p.on_accent}; font-weight: 600; }}
QPushButton#primary:hover {{ background: {p.accent_hover}; border-color: {p.accent_hover}; }}
QPushButton#primary:focus {{ border-color: {p.text}; }}
QPushButton#primary:disabled {{ background: {p.hover}; border-color: {p.border}; color: {p.muted}; }}
QProgressBar {{ background: {p.hover}; border: 1px solid {p.border}; border-radius: 6px; color: {p.text};
                text-align: center; min-height: 14px; max-height: 16px; }}
QProgressBar::chunk {{ background: {p.accent}; border-radius: 5px; }}
QPushButton#stop {{ border-color: {p.error}; color: {p.error}; font-weight: 600; }}
QPushButton#stop:disabled {{ border-color: {p.border}; color: {p.muted}; }}
QPushButton#jump {{ background: {p.accent}; border: none; color: {p.on_accent}; font-weight: 600;
    border-radius: 13px; padding: 4px 12px; }}
QToolButton#flat, QPushButton#flat {{ background: transparent; border: 1px solid transparent; padding: 3px 6px; }}
QToolButton#flat:hover, QPushButton#flat:hover {{ background: {p.hover}; }}
QToolButton#flat:focus, QPushButton#flat:focus {{ border-color: {p.accent}; }}

QPlainTextEdit {{ background: {p.field}; border: 1px solid {p.border}; border-radius: 8px; padding: 4px;
    selection-background-color: {p.selection}; selection-color: {p.text}; }}
QPlainTextEdit#log {{ font-family: "Cascadia Mono", "Consolas", "Noto Sans Mono", monospace; font-size: 9pt; }}

QListWidget {{ background: {p.field}; border: 1px solid {p.border}; border-radius: 8px; outline: none; padding: 4px; }}
QListWidget::item {{ padding: 6px 8px; border-radius: 6px; }}
QListWidget::item:hover {{ background: {p.hover}; }}
QListWidget::item:selected {{ background: {p.selection}; color: {p.text}; }}
QSlider::groove:horizontal {{ height: 4px; background: {p.border_strong}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {p.accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {p.text}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}
QSlider::handle:horizontal:focus {{ background: {p.accent}; }}
QTableWidget {{ background: {p.field}; alternate-background-color: {p.field}; border: 1px solid {p.border};
    border-radius: 8px; outline: none; }}
QTableWidget::item {{ padding: 0 8px; border-bottom: 1px solid {p.border}; }}
QTableWidget::item:selected {{ background: {p.hover}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {p.field}; color: {p.muted}; border: none;
    border-bottom: 1px solid {p.border_strong}; padding: 8px; }}
QTableCornerButton::section {{ background: {p.field}; border: none; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p.border_strong}; border-radius: 4px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {p.muted}; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p.border_strong}; border-radius: 4px; min-width: 32px; }}
QScrollBar::handle:horizontal:hover {{ background: {p.muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QMenu {{ background: {p.card}; border: 1px solid {p.border_strong}; border-radius: 8px; padding: 6px; }}
QMenu::item {{ padding: 7px 26px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p.hover}; }}
QMenu::item:disabled {{ color: {p.muted}; }}
QMenu::separator {{ height: 1px; background: {p.border}; margin: 6px 4px; }}
QMenu::indicator {{ width: 14px; height: 14px; margin-left: 8px; border: 1px solid {p.border_strong}; border-radius: 4px; }}
QMenu::indicator:checked {{ background: {p.accent}; border-color: {p.accent}; image: url("{check_image}"); }}
QToolTip {{ background: {p.card}; color: {p.text}; border: 1px solid {p.border_strong}; padding: 5px; }}
"""
