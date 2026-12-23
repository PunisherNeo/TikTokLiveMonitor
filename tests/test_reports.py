"""Aba Relatórios: períodos, comparação, gráficos, presenteadores e arquivos salvos."""
import json
from datetime import date, datetime, timedelta

import pytest
from test_social import connect, disconnect, window  # noqa: F401
import fake_tiktok as fake

from models.events import SessionStats
from services.reports import (GiftHistory, Span, build_report, change_text, custom_span, hours_text, period, previous, shift,
                              span_text)
from services.summary import LiveSummary, save_summary
from ui.charts import nice_ceiling, short


def live(when, minutes=60, name="live_exemplo", wins=0, **stats):
    start = datetime.fromisoformat(when).astimezone()
    return LiveSummary(name, start, start + timedelta(minutes=minutes), False, SessionStats(**stats), wins=wins)


def test_periods():
    day = date(2026, 12, 23)                                     # quarta-feira
    assert period("week", day) == Span(date(2026, 12, 21), date(2026, 12, 28))
    assert period("month", day) == Span(date(2026, 12, 1), date(2027, 1, 1))
    assert period("quarter", day) == Span(date(2026, 10, 1), date(2027, 1, 1))
    assert period("year", day) == Span(date(2026, 1, 1), date(2027, 1, 1))
    # em andamento: só o mesmo trecho do anterior
    assert previous("week", period("week", day), day) == Span(date(2026, 12, 14), date(2026, 12, 17))
    assert previous("month", period("month", day), day) == Span(date(2026, 11, 1), date(2026, 11, 24))
    assert previous("month", period("month", date(2026, 3, 5)), date(2026, 3, 31)).end == date(2026, 3, 1)
    # já terminou: o anterior inteiro
    assert previous("week", period("week", date(2026, 12, 16)), day) == Span(date(2026, 12, 7), date(2026, 12, 14))
    assert shift("month", date(2026, 1, 31), -1) == date(2025, 12, 31) and shift("month", day, 1) == date(2027, 1, 1)
    assert span_text("week", period("week", day)) == "21/12 a 27/12 de 2026"
    assert span_text("month", period("month", day)) == "dezembro de 2026"
    assert span_text("quarter", period("quarter", day)) == "out a dez de 2026"


def test_report_numbers():
    today = date(2026, 12, 23)
    lives = [live("2026-12-22T20:00", 120, diamonds=300, follows=6, peak_viewers=40, wins=1),
             live("2026-12-21T20:00", 60, diamonds=100, follows=2, peak_viewers=70),
             live("2026-12-15T23:30", 60, diamonds=200, follows=16),      # passa da meia-noite: conta no dia 15
             live("2026-12-18T20:00", diamonds=999),                      # fora do mesmo trecho
             live("2026-12-22T10:00", name="outra", diamonds=5000)]
    report = build_report(lives, "week", today, today, "LIVE_exemplo")
    assert [report.total(k) for k in ("diamonds", "follows", "peak", "lives", "hours")] == [400, 8, 70, 2, 3]
    assert report.total_before("diamonds") == 200 and report.per_hour("diamonds") == pytest.approx(400 / 3)
    assert [b.value for b in report.bars("diamonds")] == [100, 300, 0, 0, 0, 0, 0]
    assert [b.before for b in report.bars("diamonds")] == [0, 200, 0, 0, 0, 0, 0]
    assert report.best("diamonds") is lives[0] and report.battles() == (1, 0, 0)
    everything = build_report(lives, "all", today, today)
    assert everything.total("diamonds") == 6599 and everything.before is None
    assert everything.weekdays("diamonds")[1].value == pytest.approx((300 + 200 + 5000) / 3)
    assert [b.label for b in build_report(lives, "year", today, today).bars("lives")][-1] == "dez"
    assert sum(b.value for b in build_report(lives, "quarter", today, today).bars("lives")) == 5
    assert change_text(150, 100) == ("50%", 1) and change_text(50, 100) == ("50%", -1)
    assert change_text(5, 0) == ("sem dados antes", 0) and change_text(5, None) == ("", 0)
    assert hours_text(1.99) == "1 h 59 min" and hours_text(.5) == "30 min"
    assert not build_report([], "all", today, today).lives


def test_axis_numbers():
    assert nice_ceiling(3518) == (4000, 2000) and nice_ceiling(3) == (3, 1) and nice_ceiling(0) == (1, 1)
    assert short(4000) == "4.000" and short(25000) == "25 mil" and short(1_500_000) == "1,5 mi"


def test_gift_history(tmp_path):
    def write(day, *gifts):
        folder = tmp_path / day
        folder.mkdir(exist_ok=True)
        with open(folder / "presentes.jsonl", "a", encoding="utf-8") as file:
            for who, coins, name in gifts:
                file.write(json.dumps({"live_username": name, "username": who, "nickname": who.title(),
                                       "diamond_total": coins}) + "\n")
            file.write('{"cort')
            file.write("\n")
    write("2026-12-01", ("ana", 50, "eu"))
    write("2026-12-22", ("ana", 10, "eu"), ("bia", 30, "eu"), ("caio", 900, "outra"))
    write("2026-12-23", ("ana", 25, "eu"))
    history = GiftHistory(tmp_path)
    history.refresh()
    week = period("week", date(2026, 12, 23))
    assert [(g.username, g.coins, g.days, g.new) for g in history.givers(week, "EU")] == [
        ("ana", 35, 2, False), ("bia", 30, 1, True)]
    assert history.givers(week)[0].username == "caio"
    write("2026-12-23", ("bia", 100, "eu"))                       # o arquivo de hoje cresceu
    history.refresh()
    assert history.givers(week, "eu")[0].coins == 130


def test_reports_page(window, server, wait, tmp_path):          # noqa: F811
    page = window.reports_page
    window.reports_button.click()
    assert window.pages.currentWidget() is page and page.empty.isVisible()
    now = datetime.now().astimezone()
    for days, diamonds in ((0, 100), (7, 50), (400, 7)):
        start = now - timedelta(days=days, minutes=30)
        save_summary(window.history_root, LiveSummary("live_exemplo", start, start + timedelta(minutes=20), False,
                                                      SessionStats(diamonds=diamonds, follows=2)))
    connect(window, wait)
    server.send(fake.gift("ana", "Ana", gift_type=2, price=40, name="Rosa"))
    assert wait(lambda: window.monitor.stats.diamonds == 40)
    window.monitor.storage.flush()
    window.reports_button.click()
    window.reports_button.click()
    assert not page.empty.isVisible() and wait(lambda: page.givers.rowCount() == 1)
    page.set_kind("all")
    assert page.cards["diamonds"].value.text() == "197" and page.table.rowCount() == 4      # com a live de agora
    assert "(agora)" in page.table.item(0, 1).text() and not page.earlier.isVisible()
    page.set_kind("week")
    assert page.earlier.isVisible() and not page.later.isEnabled()
    page.earlier.click()
    assert page.cards["diamonds"].value.text() == "50" and page.later.isEnabled()
    page.later.click()
    assert int(page.cards["diamonds"].value.text()) >= 40
    page.measure.setCurrentIndex(page.measure.findData("lives"))
    assert sum(bar.value for bar in page.chart.bars) >= 1
    assert page.chart._tip(page.chart.bars[0])
    page.set_kind("all")
    assert page.save_table(tmp_path / "r.csv") and page.save_image(tmp_path / "r")
    text = (tmp_path / "r.csv").read_text("utf-8-sig").splitlines()
    assert len(text) == 5 and text[0].startswith("Live;Início") and text[1].split(";")[4] == "7"
    assert (tmp_path / "r.png").stat().st_size > 5000
    page.table.cellDoubleClicked.emit(1, 0)
    assert window.summary_dialog.summary.stats.diamonds == 100
    window.summary_dialog.close()
    disconnect(window, wait)
    assert wait(lambda: "(agora)" not in page.table.item(0, 1).text())       # terminou: atualiza sozinho
    window._toggle_theme() if hasattr(window, "_toggle_theme") else None
    page.back.click()
    assert window.pages.currentWidget() is window.body


def test_custom_range_numbers():
    today = date(2026, 12, 23)
    lives = [live("2026-12-20T20:00", diamonds=300), live("2026-12-18T20:00", diamonds=100),
             live("2026-12-15T20:00", diamonds=50), live("2026-08-02T20:00", diamonds=7)]
    span = custom_span(date(2026, 12, 20), date(2026, 12, 18))            # em qualquer ordem, pontas incluídas
    report = build_report(lives, "custom", today, today, "", span)
    assert report.total("diamonds") == 400 and report.before == Span(date(2026, 12, 15), date(2026, 12, 18))
    assert [(b.label, b.value, b.before) for b in report.bars("diamonds")] == [
        ("18/12", 100, 50), ("19/12", 0, 0), ("20/12", 300, 0)]
    assert span_text("custom", span) == "18/12/2026 a 20/12/2026"
    assert span_text("custom", custom_span(today, today)) == "23/12/2026"
    weeks = build_report(lives, "custom", today, today, "", custom_span(date(2026, 11, 1), today))
    assert len(weeks.bars("diamonds")) == 8 and sum(b.value for b in weeks.bars("diamonds")) == 450
    months = build_report(lives, "custom", today, today, "", custom_span(date(2026, 7, 20), today))
    assert not months.paired and [b.label for b in months.bars("diamonds")][0] == "jul/26"
    assert sum(b.value for b in months.bars("diamonds")) == 457


def test_range_picker(window, wait):                            # noqa: F811
    from PySide6.QtCore import QDate, Qt
    from PySide6.QtTest import QTest
    now = datetime.now().astimezone()
    for days in (3, 10, 60):
        start = now - timedelta(days=days)
        save_summary(window.history_root, LiveSummary("live_exemplo", start, start + timedelta(minutes=20), False,
                                                      SessionStats(diamonds=days)))
    window.reports_button.click()
    page, picker, today = window.reports_page, window.reports_page.picker, date.today()
    QTest.mouseClick(page.calendar, Qt.LeftButton)
    assert picker.isVisible() and (now - timedelta(days=3)).date() in picker.calendar.marked
    picker.pick(today - timedelta(days=2))                       # fim antes do começo: arruma sozinho
    assert "último dia" in picker.hint.text()
    picker.pick(today - timedelta(days=12))
    assert picker.first_edit.date().toPython() == today - timedelta(days=12)
    picker.apply.click()
    assert not picker.isVisible() and page.kind == "custom" and page.table.rowCount() == 2
    assert page.cards["diamonds"].value.text() == "13" and "11 dias anteriores" in page.compare.text()
    assert not any(button.isChecked() for button in page.kind_buttons.values())
    page.earlier.click()
    assert page.table.rowCount() == 0 and page.report.span.end == today - timedelta(days=12)
    page.later.click()
    assert page.table.rowCount() == 2
    page._open_picker()
    picker.quick_buttons[90].click()
    assert page.table.rowCount() == 3
    page._open_picker()
    picker.first_edit.setDate(QDate(today - timedelta(days=5)))  # digitando
    picker.apply.click()
    assert page.table.rowCount() == 1 and "relatorio-live_exemplo-" in page._file_name()
    page.kind_buttons["all"].click()
    assert page.kind_buttons["all"].isChecked() and page.table.rowCount() == 3
