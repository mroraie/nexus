"""Custom exceptions for the Nexus project.

Every error derives from ``NexusError`` so the CLI entry point can show a
friendly message instead of a traceback.
"""


class NexusError(Exception):
    """Base error for the project; the message is safe to show to the user."""


class ConfigError(NexusError):
    """Configuration (for example the .env file) is missing or invalid."""


class InputError(NexusError):
    """Reading the input or prompt file failed."""


class ExtractionError(NexusError):
    """Calling the model API failed."""


class ValidationError(NexusError):
    """The model response is not valid JSON or does not match the schema."""


class OutputError(NexusError):
    """Writing the output file failed."""
