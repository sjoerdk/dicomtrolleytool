from unittest.mock import Mock

import pytest
from click.testing import CliRunner

from dicomtrolleytool.cli import base
from dicomtrolleytool.cli.base import status
from dicomtrolleytool.cli.entrypoint import main
from dicomtrolleytool.persistence import SettingsFile


def test_cli_base(context_runner):
    """Just invoking root cli command should not crash"""
    assert context_runner.invoke(cli=main, catch_errors=False).exit_code == 2


def test_cli_status(context_runner):
    """Just invoking root cli command should not crash"""
    result = context_runner.invoke(status, catch_exceptions=False)
    assert "Settings file" in result.output


@pytest.mark.parametrize(
    "contents",
    [None, '{"searcher_name": "unknown", "downloader_name": "DEFAULT"}', "{"],
)
def test_settings_edit(tmp_path, monkeypatch, contents):
    """Editing must work before setup and when the current settings are broken."""
    path = tmp_path / "settings.yml"
    if contents is not None:
        path.write_text(contents)
    monkeypatch.setattr(base, "DEFAULT_SETTINGS_PATH", path)
    launch = Mock()
    monkeypatch.setattr(base.click, "launch", launch)

    result = CliRunner().invoke(main, ["settings", "edit"], catch_exceptions=False)

    assert result.exit_code == 0
    launch.assert_called_once_with(str(path))
    if contents is None:
        defaults = SettingsFile.get_default_settings()
        assert path.read_text() == defaults.model_dump_json(indent=2)
    else:
        assert path.read_text() == contents
