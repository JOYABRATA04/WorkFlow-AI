class BusinessError(Exception):
    """A business operation was rejected for a reason safe to show to the caller."""


class InvalidRequest(BusinessError):
    pass


class RequestConflict(BusinessError):
    pass


class AuthenticationRequired(BusinessError):
    pass


class DemoLoginDisabled(BusinessError):
    pass


class Forbidden(BusinessError):
    pass


class NotFound(BusinessError):
    pass


class ServiceUnavailable(BusinessError):
    pass
