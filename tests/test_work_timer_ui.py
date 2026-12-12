import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QAbstractSpinBox, QApplication

from src.work_timer import WorkTimerCard


def test_time_picker_uses_explicit_step_buttons() -> None:
    app = QApplication.instance() or QApplication([])
    settings = {
        "timer_mode": "countdown",
        "work_start_date": "2026-12-13",
        "off_work_time": "18:00",
    }
    card = WorkTimerCard(settings)
    card.set_mode("countdown", save=False)
    card.picker_bar.setVisible(True)
    app.processEvents()

    assert card.time_edit.buttonSymbols() == QAbstractSpinBox.ButtonSymbols.NoButtons
    assert not card.time_up_btn.icon().isNull()
    assert not card.time_down_btn.icon().isNull()

    card._step_off_time(1)
    assert card.time_edit.time().toString("HH:mm") == "18:01"

    card.close()
