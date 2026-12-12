from pathlib import Path

from src.video_pet import decode_webp_clip, resolve_data_dir
from src.work_timer import WorkTimerCard, _format_hms, reset_stale_daily_session


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_source_data_dir_is_repo_root() -> None:
    assert (
        resolve_data_dir(
            frozen=False,
            executable=r"C:\Python\python.exe",
            repo_root=r"D:\repo",
            environ={},
            portable_marker_exists=False,
        )
        == r"D:\repo"
    )


def test_portable_data_dir_stays_beside_executable() -> None:
    assert (
        resolve_data_dir(
            frozen=True,
            executable=r"C:\Portable\GogaPet.exe",
            repo_root=r"C:\Portable",
            environ={"LOCALAPPDATA": r"C:\Users\test\AppData\Local"},
            portable_marker_exists=True,
        )
        == r"C:\Portable"
    )


def test_installed_data_dir_uses_local_app_data() -> None:
    assert (
        resolve_data_dir(
            frozen=True,
            executable=r"C:\Program Files\GogaPet\GogaPet.exe",
            repo_root=r"C:\Program Files\GogaPet",
            environ={"LOCALAPPDATA": r"C:\Users\test\AppData\Local"},
            portable_marker_exists=False,
        )
        == r"C:\Users\test\AppData\Local\GogaPet"
    )


def test_data_dir_override_is_expanded(tmp_path: Path) -> None:
    result = resolve_data_dir(
        frozen=True,
        executable=r"C:\Program Files\GogaPet\GogaPet.exe",
        repo_root=r"C:\Program Files\GogaPet",
        environ={"GOGAPET_DATA_DIR": str(tmp_path)},
        portable_marker_exists=False,
    )
    assert Path(result) == tmp_path


def test_daily_session_resets_when_date_changes() -> None:
    settings = {
        "work_start_date": "2026-12-12",
        "work_start_ts": 100.0,
        "work_accum_sec": 3600.0,
        "work_paused": False,
    }
    assert reset_stale_daily_session(settings, "2026-12-13")
    assert settings["work_start_date"] == "2026-12-13"
    assert settings["work_start_ts"] is None
    assert settings["work_accum_sec"] == 0.0
    assert settings["work_paused"] is False


def test_timer_helpers_reject_invalid_values() -> None:
    assert _format_hms(-1) == "00:00:00"
    assert WorkTimerCard._parse_off_time("25:99") == (23, 59)
    assert WorkTimerCard._parse_off_time("invalid") == (18, 0)


def test_webp_decode_resizes_frames() -> None:
    images = decode_webp_clip(
        str(REPO_ROOT / "assets" / "skins" / "piggy" / "poster.webp"),
        target_size=220,
    )
    assert len(images) == 1
    assert max(images[0].width(), images[0].height()) == 220
