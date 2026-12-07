"""Wake exceptions shared by native and portable clients."""


class WakeError(ValueError):
    """Raised for invalid wake input."""


class InventoryError(WakeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
