class PipelineConfigurationError(ValueError):
    """Raised when required runtime configuration is invalid."""


class JoplinApiError(RuntimeError):
    """Raised when a Joplin API request fails after sanitizing secrets."""
