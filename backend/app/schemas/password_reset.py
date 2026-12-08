import re

from pydantic import BaseModel, EmailStr, Field, field_validator


PASSWORD_PATTERN = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).+$")


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, email: object) -> str:
        return str(email).strip().lower()


class PasswordResetRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_password_strength(cls, password: str) -> str:
        if not PASSWORD_PATTERN.fullmatch(password):
            raise ValueError(
                "Password must contain uppercase and lowercase letters, a number, and a special character"
            )
        return password


class PasswordResetResponse(BaseModel):
    message: str
