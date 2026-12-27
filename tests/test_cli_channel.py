from pathlib import Path

from click.testing import CliRunner

from dicomtrolleytool.channels import Rad69Channel
from dicomtrolleytool.cli import base
from dicomtrolleytool.cli.channel import cli_list, set_searcher
from dicomtrolleytool.cli.entrypoint import main
from dicomtrolleytool.persistence import KeyRingStorage, SettingsFile, SettingsFromFile
from tests.factories import SettingsFromFileFactory, TrolleyToolSettingsFactory


def test_cli_channel(context_runner):
    """Just invoking root cli command should not crash"""
    context_runner.mock_context.settings = TrolleyToolSettingsFactory()
    result = context_runner.invoke(
        main, args=["channel", "list"], catch_exceptions=False
    )
    assert result.exit_code == 0


def test_cli_channel_list(context_runner):
    """List should show a list of channels"""
    context_runner.mock_context.settings = TrolleyToolSettingsFactory(
        channels=["test_searcher", "test_downloader"]
    )
    result = context_runner.invoke(cli_list, catch_exceptions=False)
    assert "test_searcher" in result.output


def test_cli_set_searcher_list(context_runner, tmp_path):
    """Setting searcher should persist to settings file"""
    settings_path = Path(tmp_path) / "temp_settings.yml"
    context_runner.mock_context.settings = SettingsFromFileFactory(
        path=settings_path, channels=["searcher1", "downloader", "searcher2"]
    )

    assert SettingsFile(settings_path).load_settings().searcher_name == "DEFAULT"
    result = context_runner.invoke(
        set_searcher, args=["searcher2"], catch_exceptions=False
    )
    assert result.exit_code == 0
    assert SettingsFile(settings_path).load_settings().searcher_name == "searcher2"


def test_cli_channel_commands_work_when_trolley_cannot_init(tmp_path, monkeypatch):
    """Channel list and set-searcher only need settings, not a working trolley"""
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
        downloader_name="missing_downloader",
        channels=["rad69_only", "valid_searcher"],
    ).save()
    monkeypatch.setattr(base, "DEFAULT_SETTINGS_PATH", settings_path)

    runner = CliRunner()
    list_result = runner.invoke(main, ["channel", "list"], catch_exceptions=False)
    assert list_result.exit_code == 0
    assert "valid_searcher" in list_result.output

    set_result = runner.invoke(
        main, ["channel", "set-searcher", "valid_searcher"], catch_exceptions=False
    )
    assert set_result.exit_code == 0
    assert SettingsFile(settings_path).load_settings().searcher_name == "valid_searcher"
