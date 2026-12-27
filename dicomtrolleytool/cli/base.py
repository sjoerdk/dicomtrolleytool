"""Shared objects for CLI and basic CLI commands"""
import logging
from pathlib import Path
from typing import Optional

import click
from dicomtrolley.trolley import Trolley

from dicomtrolleytool.logs import get_module_logger, install_colouredlogs
from dicomtrolleytool.persistence import (
    DEFAULT_SETTINGS_PATH,
    KeyRingStorage,
    SettingsFile,
    SettingsFromFile,
    TrolleyToolSettings,
)

logger = get_module_logger("trolleytool")


def configure_logging(verbose):
    loglevel = logging.INFO
    if verbose == 0:
        loglevel = logging.INFO
    if verbose >= 1:
        loglevel = logging.DEBUG

    logging.info(f"Set loglevel to {loglevel}")
    logging.basicConfig(level=loglevel)
    install_colouredlogs(level=loglevel)


class TrolleyToolContext:
    """Shared context for CLI commands with lazy loading of settings and trolley"""

    def __init__(
        self,
        settings: Optional[TrolleyToolSettings] = None,
        trolley: Optional[Trolley] = None,
        settings_path: Optional[Path] = None,
    ):
        self._settings = settings
        self._trolley = trolley
        self._settings_path = settings_path

    @property
    def settings_path(self) -> Path:
        if self._settings_path is not None:
            return self._settings_path
        if isinstance(self._settings, SettingsFromFile):
            return self._settings.path
        return DEFAULT_SETTINGS_PATH

    @property
    def settings(self) -> TrolleyToolSettings:
        if self._settings is None:
            self._settings = SettingsFile(path=self.settings_path).load_settings()
        return self._settings

    @settings.setter
    def settings(self, value: Optional[TrolleyToolSettings]) -> None:
        self._settings = value

    @property
    def trolley(self) -> Trolley:
        if self._trolley is None:
            self._trolley = trolley_from_settings(self.settings)
        return self._trolley

    @trolley.setter
    def trolley(self, value: Optional[Trolley]) -> None:
        self._trolley = value


def get_context(settings_path: Optional[Path] = None) -> TrolleyToolContext:
    """Collect objects used by trolleytool functions

    Returns
    -------
    TrolleyToolContext
    """
    return TrolleyToolContext(settings_path=settings_path)


def trolley_from_settings(settings: TrolleyToolSettings) -> Trolley:
    storage = KeyRingStorage()
    trolley = Trolley(
        searcher=storage.load_channel(settings.searcher_name).init_searcher(),
        downloader=storage.load_channel(settings.downloader_name).init_downloader(),
    )
    if settings.query_missing:
        trolley.query_missing = settings.query_missing

    return trolley


@click.command(short_help="show tool status")
@click.pass_obj
def status(context: TrolleyToolContext):
    """Get general status of this tool, show currently active server etc."""
    print("Status")
    print(f"Settings file at '{context.settings_path}'")
    print(f"trolley: {context.trolley}")


@click.group
def settings():
    """Trolley tool settings"""
    pass


@click.command(short_help="Edit settings")
@click.pass_obj
def edit(context: Optional[TrolleyToolContext]):
    """Open settings file for editing, creating a default file if needed"""
    settings_path = (
        context.settings_path if context is not None else DEFAULT_SETTINGS_PATH
    )
    SettingsFile(path=settings_path).assert_settings()
    click.launch(str(settings_path))
