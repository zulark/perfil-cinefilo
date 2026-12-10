from enum import StrEnum


class ErrorCode(StrEnum):
    EXPORT_INVALID = "export_invalid"
    EXPORT_TOO_LARGE = "export_too_large"
    EXPORT_CORRUPTED = "export_corrupted"
    USERNAME_INVALID = "username_invalid"
    PROFILE_NOT_FOUND = "profile_not_found"
    LETTERBOXD_UNAVAILABLE = "letterboxd_unavailable"
    FEED_INVALID = "feed_invalid"
    CATALOG_UNAVAILABLE = "catalog_unavailable"
    REFERENCE_UNAVAILABLE = "reference_unavailable"


class InputError(Exception):
    def __init__(self, code: ErrorCode, **details: object) -> None:
        super().__init__(code.value)
        self.code = code
        self.details = details
