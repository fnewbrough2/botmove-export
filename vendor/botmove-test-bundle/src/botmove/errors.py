"""Errors a person can act on. Messages must never include a secret value."""


class BotmoveError(Exception):
    """A stopped run. The message is safe to print."""
