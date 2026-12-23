"""Exceptions that the command line turns into short, readable messages."""


class SrcFoldError(Exception):
    """An expected failure, such as a missing directory or an unwritable output file."""


class ConfigError(SrcFoldError):
    """A configuration file or option value is invalid."""


class BudgetError(SrcFoldError):
    """The context budget is too small for even an empty document."""
