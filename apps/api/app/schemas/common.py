from typing import Any, Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class ApiErrorDetail(BaseModel):
    code: str
    message: str


class ApiSuccess(BaseModel, Generic[T]):
    ok: bool = True
    data: T


class ApiError(BaseModel):
    ok: bool = False
    error: ApiErrorDetail


def ok_response(data: Any) -> dict[str, Any]:
    return {"ok": True, "data": data}


def error_response(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message}}
