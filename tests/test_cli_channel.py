from pathlib import Path

import keyring
import pytest
from keyring.backend import KeyringBackend

from dicomtrolleytool.channels import DICOMWebChannel
from dicomtrolleytool.cli.channel import cli_list, set_searcher
from dicomtrolleytool.cli.entrypoint import main
from dicomtrolleytool.persistence import KeyRingStorage, SettingsFile
from tests.factories import SettingsFromFileFactory, TrolleyToolSettingsFactory


class InMemoryKeyring(KeyringBackend):
    """Keyring backend that keeps passwords in a dict. For testing only."""

    priority = 1

    def __init__(self):
        super().__init__()
        self.passwords = {}

    def get_password(self, service, username):
        return self.passwords.get((service, username))

    def set_password(self, service, username, password):
        self.passwords[(service, username)] = password

    def delete_password(self, service, username):
        self.passwords.pop((service, username), None)


@pytest.fixture
def keyring_with_vna_dicom_web():
    """Swap in an in-memory keyring backend containing a 'VNA_DICOM_WEB' channel.

    The original keyring backend is restored afterwards, so the user's real
    keyring is never read or written.
    """
    original_backend = keyring.get_keyring()
    keyring.set_keyring(InMemoryKeyring())
    KeyRingStorage().save_channel(
        "VNA_DICOM_WEB",
        DICOMWebChannel(
            key="VNA_DICOM_WEB",
            dicom_web_url="https://test.example.com/dicomweb",
            user="test_user",
            password="test_password",
        ),
    )
    yield keyring.get_keyring()
    keyring.set_keyring(original_backend)


def test_cli_channel(context_runner, keyring_with_vna_dicom_web):
    """Just invoking root cli command should not crash"""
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

    assert SettingsFile(settings_path).load_settings().searcher_name == "VNA_MINT"
    result = context_runner.invoke(
        set_searcher, args=["searcher2"], catch_exceptions=False
    )
    assert result.exit_code == 0
    assert SettingsFile(settings_path).load_settings().searcher_name == "searcher2"
