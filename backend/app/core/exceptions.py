from fastapi import HTTPException, status


class ParkFlowException(HTTPException):
    def __init__(self, status_code: int, detail: str, code: str = "ERROR"):
        super().__init__(status_code=status_code, detail={"message": detail, "code": code})


class NotFoundException(ParkFlowException):
    def __init__(self, detail: str = "Resource not found", code: str = "NOT_FOUND"):
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail, code=code)


class ForbiddenException(ParkFlowException):
    def __init__(self, detail: str = "Permission denied", code: str = "FORBIDDEN"):
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=detail, code=code)


class UnauthorizedException(ParkFlowException):
    def __init__(self, detail: str = "Authentication required", code: str = "UNAUTHORIZED"):
        super().__init__(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail, code=code)


class ConflictException(ParkFlowException):
    def __init__(self, detail: str = "Resource conflict", code: str = "CONFLICT"):
        super().__init__(status_code=status.HTTP_409_CONFLICT, detail=detail, code=code)


class BadRequestException(ParkFlowException):
    def __init__(self, detail: str = "Invalid request", code: str = "BAD_REQUEST"):
        super().__init__(status_code=status.HTTP_400_BAD_REQUEST, detail=detail, code=code)


class RateLimitException(ParkFlowException):
    def __init__(self, detail: str = "Too many requests", code: str = "RATE_LIMITED"):
        super().__init__(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail, code=code)
