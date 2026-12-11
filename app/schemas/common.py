from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=4)


class AdminUserOut(BaseModel):
    id: int
    fullName: str
    email: EmailStr
    role: str
    designation: str


class AdminLoginResponse(BaseModel):
    accessToken: str
    tokenType: str = "bearer"
    admin: AdminUserOut


class AdminCreateRequest(BaseModel):
    fullName: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=6)
    role: str = "trip_manager"
    designation: str = "HQ Operations Desk"


class PaginationMeta(BaseModel):
    page: int
    limit: int
    total: int
    totalPages: int


class MessageResponse(BaseModel):
    message: str
    details: Optional[dict] = None


class ReferenceOption(BaseModel):
    id: int | str
    label: str
    meta: Optional[dict] = None
