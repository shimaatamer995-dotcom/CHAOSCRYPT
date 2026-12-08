"""Shared exception types for CHAOSCRYPT."""


class ChaosCryptError(Exception):
    """Base class for all CHAOSCRYPT errors."""


class ImageError(ChaosCryptError):
    """Raised when an image file/array is empty, unreadable or unsupported."""


class KeyFormatError(ChaosCryptError):
    """Raised when a key string/file is malformed or out of range."""


class WrongKeyError(ChaosCryptError):
    """Raised when the supplied key does not match the encrypted data."""


class ContainerError(ChaosCryptError):
    """Raised when an encrypted container is truncated or malformed."""


class AuthenticationError(ChaosCryptError):
    """Raised when AES-GCM authentication fails (wrong key or tampering)."""
