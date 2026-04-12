from enum import StrEnum, auto


class PaymentStatus(StrEnum):
    PENDING = auto()
    SUCCEEDED = auto()
    FAILED = auto()


class EventType(StrEnum):
    PAYMENT_CREATED   = auto()
    PAYMENT_SUCCEEDED = auto()
    PAYMENT_FAILED    = auto()


class CurrencyCode(StrEnum):
    USD = auto()
    EUR = auto()
    RUB = auto()
