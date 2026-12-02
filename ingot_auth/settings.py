"""
The settings of the addon: its configs, named ``AUTH_*``, and the settings
unit of the defaults with them.
"""

__all__ = ("AuthConfigs", "AuthRegionConfig", "AuthSettingsUnit")

import logging
import re
import typing as t

from ingot_mail.settings import MailSettingsUnit
from ingot_mail.settings.configs import MailConfigs
from ingots.defaults.settings.configs import (
    BoolConfig,
    FloatConfig,
    IntConfig,
    LogLevelConfig,
    StrConfig,
)
from ingots.puer import Slot


class AuthRegionConfig(StrConfig):
    """
    A region: a word of lower letters and digits, joined by ``-``, as it
    goes between the dots of a token, checked as the settings apply.
    """

    PATTERN: t.ClassVar = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")

    @t.override
    def validate(self, value: object) -> None:
        super().validate(value)
        if not self.PATTERN.fullmatch(t.cast(str, value)):
            raise ValueError(f"{self.name}: {value!r} is not a region")


class AuthConfigs(MailConfigs):
    """The configs of the defaults and of the mail with those of the addon."""

    AUTH_LOGGING_LEVEL = LogLevelConfig(logging.INFO)
    # the region of the process, in the tokens it gives: one of a deployment
    AUTH_REGION = AuthRegionConfig("0")
    AUTH_ATTEMPT_TTL = IntConfig(600)  # seconds an attempt waits for an answer
    AUTH_ATTEMPT_MAX_FAILURES = IntConfig(5)  # answers refused before it is over
    AUTH_SESSION_TTL = IntConfig(30 * 86400)  # seconds a fixed lifetime lasts
    AUTH_SESSION_IDLE_TTL = IntConfig(3600)  # seconds a sliding one idles
    AUTH_SESSION_TOUCH_INTERVAL = IntConfig(300)  # seconds between its writes
    AUTH_SESSION_CACHE_TTL = IntConfig(300)  # seconds a session, a caller is cached
    AUTH_SESSIONS_MAX = IntConfig(10)  # open sessions of a profile, at least 1
    AUTH_STEP_UP_SIGN_IN_SECONDS = IntConfig(300)  # a sign-in fresh for a setup
    AUTH_STEP_UP_PIN_MAX_FAILURES = IntConfig(5)  # wrong PINs before it locks
    AUTH_SIGN_UP_ENABLED = BoolConfig(True)  # the sign-up by every method open
    AUTH_SIGN_IN_MIN_DURATION = FloatConfig(0.3)  # seconds of the floor timing


class AuthSettingsUnit(MailSettingsUnit):
    """The settings unit of the mail, with the addon's :class:`AuthConfigs`."""

    configs = Slot(AuthConfigs)
