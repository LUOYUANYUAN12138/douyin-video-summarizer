class DouyinError(Exception):
    """Base application error."""


class InvalidInputError(DouyinError):
    """Raised when the input text cannot be parsed into a supported URL."""


class CookieInvalidError(DouyinError):
    """Raised when Douyin rejects the configured cookie."""


class ParseError(DouyinError):
    """Raised when Douyin payloads cannot be parsed."""


class DownloadError(DouyinError):
    """Raised when a media file cannot be downloaded."""


class CancelledError(DouyinError):
    """Raised when the current task is cancelled."""

