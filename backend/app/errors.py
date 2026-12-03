class DomainError(Exception):
    status_code = 400
    title = "Request could not be completed"
    problem_type = "urn:ai-is-thick:domain-error"


class NotFoundError(DomainError):
    status_code = 404
    title = "Record not found"
    problem_type = "urn:ai-is-thick:not-found"


class ConflictError(DomainError):
    status_code = 409
    title = "Request conflicts with current state"
    problem_type = "urn:ai-is-thick:conflict"


class AIExecutionError(DomainError):
    status_code = 502
    title = "AI task failed"
    problem_type = "urn:ai-is-thick:ai-task-failed"
