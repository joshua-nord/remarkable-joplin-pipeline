class RemarkableConfigurationError(ValueError):
    """Raised when reMarkable sync configuration is incomplete or invalid."""


class SSHCommandError(RuntimeError):
    """Raised when an SSH command fails."""


class SyncCommandError(RuntimeError):
    """Raised when xochitl sync fails."""


class ExportCommandError(RuntimeError):
    """Raised when local PDF export fails."""
