from unittest.mock import patch

import pytest
from click.testing import CliRunner
from dicomtrolley.trolley import Trolley
from pydantic import ValidationError

from dicomtrolleytool.channels import DICOMWebChannel, Rad69Channel
from dicomtrolleytool.cli import base
from dicomtrolleytool.cli.base import TrolleyToolContext, edit, get_context, status
from dicomtrolleytool.cli.entrypoint import main
from dicomtrolleytool.persistence import (
    KeyRingStorage,
    PersistenceError,
    SettingsFile,
    SettingsFromFile,
)


def test_cli_base(context_runner):
    """Just invoking root cli command should not crash"""
    assert context_runner.invoke(cli=main, catch_errors=False).exit_code == 2


def test_cli_status(context_runner):
    """Just invoking root cli command should not crash"""
    result = context_runner.invoke(status, catch_exceptions=False)
    assert "Settings file" in result.output


def test_settings_edit_with_downloader_only_searcher(tmp_path, monkeypatch):
    """Issue #1: searcher pointing to a downloader-only channel must not block edit"""
    settings_path = tmp_path / "settings.yml"
    KeyRingStorage().save_channel(
        "rad69_only",
        Rad69Channel(
            login_url="https://login.example.com",
            rad69_url="https://rad69.example.com",
            user="user",
            password="secret",
            realm="realm",
        ),
    )
    SettingsFromFile(
        path=settings_path,
        searcher_name="rad69_only",
        downloader_name="rad69_only",
        channels=["rad69_only"],
    ).save()
    original_content = settings_path.read_text(encoding="utf-8")
    monkeypatch.setattr(base, "DEFAULT_SETTINGS_PATH", settings_path)

    runner = CliRunner()
    with patch("click.launch") as mock_launch:
        result = runner.invoke(main, ["settings", "edit"], catch_exceptions=False)

    assert result.exit_code == 0
    mock_launch.assert_called_once_with(str(settings_path))
    assert settings_path.read_text(encoding="utf-8") == original_content

    # Commands that actually need a Trolley instance should still fail on invalid config
    with pytest.raises(AttributeError):
        runner.invoke(main, ["status"], catch_exceptions=False)


def test_settings_edit_with_nonexistent_channel(tmp_path, monkeypatch):
    """Missing searcher/downloader channels in keyring must not block edit"""
    settings_path = tmp_path / "settings.yml"
    SettingsFromFile(
        path=settings_path,
        searcher_name="MISSING_SEARCHER",
        downloader_name="MISSING_DOWNLOADER",
    ).save()
    monkeypatch.setattr(base, "DEFAULT_SETTINGS_PATH", settings_path)

    runner = CliRunner()
    with patch("click.launch") as mock_launch:
        result = runner.invoke(main, ["settings", "edit"], catch_exceptions=False)

    assert result.exit_code == 0
    mock_launch.assert_called_once_with(str(settings_path))

    with pytest.raises(PersistenceError):
        runner.invoke(main, ["status"], catch_exceptions=False)


@pytest.mark.parametrize(
    "broken_content",
    [
        "{not valid json",
        '{"searcher_name": 123, "extra": true}',
    ],
)
def test_settings_edit_with_corrupted_settings_file(
    tmp_path, monkeypatch, broken_content
):
    """Malformed JSON or invalid fields in settings file must not block edit"""
    settings_path = tmp_path / "settings.yml"
    settings_path.write_text(broken_content, encoding="utf-8")
    monkeypatch.setattr(base, "DEFAULT_SETTINGS_PATH", settings_path)

    runner = CliRunner()
    with patch("click.launch") as mock_launch:
        result = runner.invoke(main, ["settings", "edit"], catch_exceptions=False)

    assert result.exit_code == 0
    mock_launch.assert_called_once_with(str(settings_path))
    assert settings_path.read_text(encoding="utf-8") == broken_content

    with pytest.raises(ValidationError):
        runner.invoke(main, ["status"], catch_exceptions=False)


def test_settings_edit_creates_default_file_if_missing(tmp_path, monkeypatch):
    """Running settings edit before a settings file exists should create defaults"""
    settings_path = tmp_path / "nested" / "settings.yml"
    monkeypatch.setattr(base, "DEFAULT_SETTINGS_PATH", settings_path)

    runner = CliRunner()
    with patch("click.launch") as mock_launch:
        result = runner.invoke(main, ["settings", "edit"], catch_exceptions=False)

    assert result.exit_code == 0
    assert settings_path.exists()
    mock_launch.assert_called_once_with(str(settings_path))
    loaded = SettingsFile(settings_path).load_settings()
    assert loaded.searcher_name == "DEFAULT"
    assert loaded.downloader_name == "DEFAULT"


def test_settings_edit_direct_invocation_without_context(tmp_path, monkeypatch):
    """Invoking edit directly without parent context still works"""
    settings_path = tmp_path / "settings.yml"
    monkeypatch.setattr(base, "DEFAULT_SETTINGS_PATH", settings_path)

    runner = CliRunner()
    with patch("click.launch") as mock_launch:
        result = runner.invoke(edit, catch_exceptions=False)

    assert result.exit_code == 0
    assert settings_path.exists()
    mock_launch.assert_called_once_with(str(settings_path))


def test_context_settings_path_from_settings_file(tmp_path):
    """Context derives settings_path from SettingsFromFile when not set explicitly"""
    settings_path = tmp_path / "custom_settings.yml"
    settings_obj = SettingsFromFile(
        path=settings_path, searcher_name="s", downloader_name="d"
    )
    context = TrolleyToolContext(settings=settings_obj)
    assert context.settings_path == settings_path


def test_context_lazy_loads_and_caches_settings_and_trolley(tmp_path):
    """Context should lazily load and cache settings and trolley only when accessed"""
    settings_path = tmp_path / "settings.yml"
    KeyRingStorage().save_channel(
        "dicomweb_channel",
        DICOMWebChannel(
            dicom_web_url="https://dicomweb.example.com",
            user="user",
            password="secret",
        ),
    )
    SettingsFromFile(
        path=settings_path,
        searcher_name="dicomweb_channel",
        downloader_name="dicomweb_channel",
        query_missing=True,
    ).save()

    context = get_context(settings_path=settings_path)
    assert context.settings_path == settings_path
    assert context._settings is None
    assert context._trolley is None

    loaded_settings = context.settings
    assert loaded_settings.searcher_name == "dicomweb_channel"
    assert context._trolley is None  # accessing settings must not instantiate trolley

    trolley = context.trolley
    assert isinstance(trolley, Trolley)
    assert trolley.query_missing is True
    assert context.trolley is trolley  # cached on subsequent access

    context.trolley = None
    assert context._trolley is None
