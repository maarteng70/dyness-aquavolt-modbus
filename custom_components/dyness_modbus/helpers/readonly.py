"""Read-only interlock for every Modbus write in this integration.

Deliberately dependency-free (no Home Assistant imports) so the behaviour can
be unit tested in an environment where Home Assistant is not installed.

The guard is *per config entry* and is owned by the coordinator. It is toggled
by the ``read_only_mode`` switch, which is a **local** entity: switching it off
does not perform a Modbus write, so it can always be used to unlock the
integration again - even while read-only mode is active.
"""

from __future__ import annotations

import logging

_LOGGER = logging.getLogger(__name__)

_MESSAGE = (
    "Read-only mode is on: the Dyness integration refuses all writes ({action}). "
    "Turn off the read-only mode switch to allow this action."
)


class ReadOnlyGuard:
    """Refuse every Modbus write while enabled. Defaults to disabled."""

    def __init__(self, enabled: bool = False) -> None:
        self._enabled = bool(enabled)

    @property
    def enabled(self) -> bool:
        """True while writes are refused."""
        return self._enabled

    def set(self, value: bool) -> None:
        """Enable or disable write blocking (idempotent)."""
        value = bool(value)
        if value == self._enabled:
            return
        self._enabled = value
        if value:
            _LOGGER.info("Read-only mode enabled - all Modbus writes are blocked")
        else:
            _LOGGER.info("Read-only mode disabled - Modbus writes allowed again")

    def refuse(self, action: str) -> str | None:
        """Return the error message for ``action`` when blocked, else None.

        Callers raise ``HomeAssistantError(message)`` when a message is
        returned, so the user sees *why* the write was refused.
        """
        if not self._enabled:
            return None
        return _MESSAGE.format(action=action)