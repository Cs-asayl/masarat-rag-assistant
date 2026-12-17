"""Safe, categorised service errors.

Every error maps to one category, one HTTP status and one caller-facing
message that states the next action without exposing internals.
"""


class ServiceError(Exception):
    category = "provider_error"
    status_code = 502
    message = "The model provider returned an unusable result. Trace the request ID."

    def __init__(self, detail: str = ""):
        super().__init__(detail)
        self.detail = detail  # internal only: logged as a category, never returned


class InvalidInput(ServiceError):
    category, status_code, message = "invalid_input", 400, "Check the request input."


class Unauthenticated(ServiceError):
    category, status_code, message = "unauthenticated", 401, "Sign in through the approved identity boundary."


class ConfigurationError(ServiceError):
    category, status_code, message = "configuration", 503, "The service is not configured. Check approved settings."


class ProviderTimeout(ServiceError):
    category, status_code, message = "provider_timeout", 504, "The model provider timed out. Retry once, then escalate with the request ID."


class ProviderError(ServiceError):
    pass
