import uuid

from pydantic import EmailStr, Field

from app.core.api import Schema

Password = Field(min_length=10, max_length=128)


class RegisterIn(Schema):
    model_config = {"str_strip_whitespace": False}
    email: EmailStr
    password: str = Password
    full_name: str = Field(min_length=1, max_length=120)


class LoginIn(Schema):
    model_config = {"str_strip_whitespace": False}
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ForgotIn(Schema):
    email: EmailStr


class TokenPasswordIn(Schema):
    model_config = {"str_strip_whitespace": False}
    token: str = Field(min_length=10, max_length=200)
    password: str = Password


class ChangePasswordIn(Schema):
    model_config = {"str_strip_whitespace": False}
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Password


class ProfileIn(Schema):
    full_name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(None, max_length=32)


class UserOut(Schema):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None


class MembershipOut(Schema):
    organization_id: uuid.UUID
    organization_name: str
    role: str
    role_name: str
    permissions: list[str]


class MeOut(UserOut):
    memberships: list[MembershipOut]


class SessionOut(Schema):
    access_token: str
    user: UserOut


class MessageOut(Schema):
    message: str
