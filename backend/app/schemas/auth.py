import re
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator


PASSWORD_PATTERN = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).+$")


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, email: object) -> str:
        return str(email).strip().lower()

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, password: str) -> str:
        if not PASSWORD_PATTERN.fullmatch(password):
            raise ValueError(
                "Password must contain uppercase and lowercase letters, a number, and a special character"
            )
        return password


class UserResponse(BaseModel):
    id: int
    email: EmailStr
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class RegisterResponse(BaseModel):
    message: str
    user: UserResponse


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, email: object) -> str:
        return str(email).strip().lower()


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
