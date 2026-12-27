"""Painel Neon: o letreiro com os nomes do Top gifters e do Top curtidas passando."""
from datetime import datetime

import httpx
import pytest
from PySide6.QtGui import QColor, QGuiApplication

from models.events import SessionStats
from services.config_store import Config, ConfigStore
from services.likes import GiftBoard, LikeBoard
from services.neon_page import FONTS
from services.overlay import ART, NEON_SHOW, VIEWS, build_state, example_state, neon_state, piece_size
from services.overlay_page import PAGE
from services.paths import resource_path
from test_overlay import Listener, window  # noqa: F401


def boards(gifters=12, likes=3):
    gifts, hearts, now = GiftBoard(), LikeBoard(), datetime.now().astimezone()
    for board, people in ((gifts, gifters), (hearts, likes)):
        for i in range(people):
            board.add_count(f"p{i}", f"Pessoa {i}", 1000 - i, now)
    return gifts, hearts


def test_state_has_both_lists_with_their_own_size():
    c = Config()
    c.overlay_top_count = 2                                 # o Top presenteadores tem a quantidade dele
    state = build_state(c, SessionStats(), *boards())["neon"]
    assert len(state["gifters"]) == 10 and len(state["likes"]) == 3
    assert state["gifters"][0] == {"name": "Pessoa 0", "coins": 1000}          # sem foto: é só o letreiro
    assert (state["show"], state["font"], state["size"], state["caps"]) == ("duas", "Tilt Neon", 1, True)
    c.overlay_neon_count = 20
    assert len(neon_state(c, *boards(30))["gifters"]) == 20
    assert neon_state(c, None, None)["gifters"] == []
    assert all(len(example_state(c)["neon"][k]) == 10 for k in ("gifters", "likes"))


def test_size_follows_the_number_of_panels():
    c = Config()
    for show in NEON_SHOW:
        c.overlay_neon_show = show
        assert piece_size("neon", c) == (1000, 300 if show == "duas" else 150)
        assert piece_size("neon-gifters", c) == piece_size("neon-curtidas", c) == (1000, 150)
        assert neon_state(c, *boards())["show"] == show and f"{show}: [[" in PAGE
    c.overlay_neon_show = "???"
    assert neon_state(c, *boards())["show"] == "duas" and piece_size("neon", c) == (1000, 300)


def test_fonts_come_with_the_program():
    assert "neon" in VIEWS
    for name, (_label, file, _size, _caps) in FONTS.items():
        assert resource_path(ART[f"{file}.woff2"]).read_bytes()[:4] == b"wOF2" and f'font-family: "{name}"' in PAGE
    assert "SIL Open Font License" in resource_path("assets/overlay/neon/LICENSES.txt").read_text(encoding="utf-8")
    c = Config()
    c.overlay_neon_font, c.overlay_neon_names = "Fonte do meu PC", "vermelho"
    state = neon_state(c, *boards())
    assert (state["font"], state["size"]) == ("Fonte do meu PC", 1) and state["names"].startswith("#")


def test_bad_settings_are_fixed(tmp_path):
    (tmp_path / "c.json").write_text('{"overlay_neon_count": 900, "overlay_neon_speed": 0, "overlay_neon_back": -5}', encoding="utf-8")
    c = ConfigStore(tmp_path / "c.json").config
    assert 1 <= c.overlay_neon_count <= 20 and 30 <= c.overlay_neon_speed <= 300 and 0 <= c.overlay_neon_back <= 100


def test_each_list_has_its_own_link(window, wait):  # noqa: F811
    window.open_overlay_page()
    page = window.overlay_page
    page.enabled.setChecked(True)
    page.piece_buttons["neon"].click()
    links = []
    for view, size, format_on in (("neon", "1000 × 300 px", True), ("neon-gifters", "1000 × 150 px", False), ("neon-curtidas", "1000 × 150 px", False)):
        page.neon_panel.setCurrentIndex(page.neon_panel.findData(view))
        assert page.size_text() == size and page.neon_show.isEnabled() == format_on and page.preview.view == view
        page.copy_obs.click()
        links.append(QGuiApplication.clipboard().text())
        assert links[-1].endswith("/" + view) and f'"{view}"' in PAGE
        assert httpx.get(links[-1].replace("localhost", "127.0.0.1")).status_code == 200
    assert len(set(links)) == 3
    page.piece_buttons["top"].click()                       # as outras peças continuam com o link delas
    page.copy_obs.click()
    assert QGuiApplication.clipboard().text().endswith("/top")


def test_options_on_the_page(window, wait, monkeypatch):  # noqa: F811
    window.open_overlay_page()
    page, c = window.overlay_page, window.config
    page.piece_buttons["neon"].click()
    assert page._sections["neon"].isVisibleTo(page) and not page._sections["layout"].isVisibleTo(page)
    assert page.size_text() == "1000 × 300 px" and page.link("neon").endswith("/neon")
    preview = Listener(page.preview.server.port)
    assert wait(lambda: preview.last("estado") is not None)
    fonts = [page.neon_font.itemData(i) for i in range(page.neon_font.count())]
    assert fonts[:7] == [*FONTS, "Fredoka", "Grandstander"]
    page.neon_font.setCurrentIndex(fonts.index("Pacifico"))
    page.neon_show.setCurrentIndex(page.neon_show.findData("reveza"))
    page.neon_speed.setValue(150)
    page.neon_values.setChecked(False)
    monkeypatch.setattr("ui.overlay_page.QColorDialog.getColor", lambda *_a: QColor("#ffcc00"))
    page.neon_buttons["gifters"].click()
    assert (c.overlay_neon_font, c.overlay_neon_show, c.overlay_neon_speed, c.overlay_neon_values) == ("Pacifico", "reveza", 150, False)
    assert c.overlay_neon_gifters == "#ffcc00" and page.size_text() == "1000 × 150 px"
    assert wait(lambda: preview.last("estado")["neon"]["colors"]["gifters"] == "#ffcc00")
    page.neon_reset.click()
    assert c.overlay_neon_gifters == Config.overlay_neon_gifters
    page.piece_buttons["top"].click()
    assert not page._sections["neon"].isVisibleTo(page)
    assert ConfigStore(window.store.path).config.overlay_neon_font == "Pacifico"


@pytest.mark.parametrize("bit", ["neon(s.neon);", '<div id="neon" hidden></div>', "function esteira("])
def test_page_has_the_panel(bit):
    assert PAGE.count(bit) == 1
