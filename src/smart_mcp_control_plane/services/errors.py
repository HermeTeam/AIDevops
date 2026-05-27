from fastapi import HTTPException, status


class ServiceError(Exception):
    def __init__(self, reason_code: str, message: str, status_code: int) -> None:
        super().__init__(message)
        self.reason_code = reason_code
        self.message = message
        self.status_code = status_code

    def to_http_exception(self) -> HTTPException:
        return HTTPException(
            status_code=self.status_code,
            detail={"reasonCode": self.reason_code, "message": self.message},
        )


def forbidden(reason_code: str, message: str) -> ServiceError:
    return ServiceError(reason_code, message, status.HTTP_403_FORBIDDEN)


def not_found(reason_code: str, message: str) -> ServiceError:
    return ServiceError(reason_code, message, status.HTTP_404_NOT_FOUND)


def bad_request(reason_code: str, message: str) -> ServiceError:
    return ServiceError(reason_code, message, status.HTTP_400_BAD_REQUEST)
