"""Domain exceptions carrying messages that are safe to show to users."""


class DomainError(Exception):
    """Base class for expected business-rule failures."""

    def __init__(self, message, field_errors=None):
        super().__init__(message)
        self.message = message
        self.field_errors = field_errors or {}


class ValidationError(DomainError):
    """Raised when submitted data is incomplete or invalid."""


class ConflictError(DomainError):
    """Raised when a reservation overlaps an existing reservation."""


class PaymentError(DomainError):
    """Raised when a simulated payment or refund cannot be processed."""


class NotFoundError(DomainError):
    """Raised when a requested record does not exist."""
