from datetime import datetime
import re

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    """Student registration: phone login; id_card matches roster (no student_no)."""

    password: str = Field(min_length=8, max_length=128)
    real_name: str = Field(min_length=2, max_length=50)
    phone: str = Field(min_length=11, max_length=20)
    id_card: str = Field(min_length=18, max_length=18)
    class_id: int = Field(gt=0)

    @field_validator("real_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("姓名不能为空")
        return trimmed

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        phone = value.strip()
        if not re.fullmatch(r"1\d{10}", phone):
            raise ValueError("手机号须为 11 位中国大陆号码")
        return phone

    @field_validator("id_card")
    @classmethod
    def validate_id_card(cls, value: str) -> str:
        card = value.strip().upper()
        if not re.fullmatch(r"\d{17}[\dX]", card):
            raise ValueError("身份证号格式不正确")
        return card



class AdminRegisterRequest(BaseModel):
    """Profile fields required; department chosen from departments table."""

    account: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(min_length=8, max_length=128)
    real_name: str = Field(min_length=2, max_length=50)
    phone: str = Field(min_length=11, max_length=20)
    id_card: str = Field(min_length=18, max_length=18)
    department_id: int = Field(gt=0)

    @field_validator("real_name")
    @classmethod
    def strip_required(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("不能为空")
        return trimmed

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        phone = value.strip()
        if not re.fullmatch(r"1\d{10}", phone):
            raise ValueError("手机号须为 11 位中国大陆号码")
        return phone

    @field_validator("id_card")
    @classmethod
    def validate_id_card(cls, value: str) -> str:
        card = value.strip().upper()
        if not re.fullmatch(r"\d{17}[\dX]", card):
            raise ValueError("身份证号格式不正确")
        return card


class LoginRequest(BaseModel):
    username: str
    password: str


class DepartmentOut(BaseModel):
    id: int
    code: str
    name: str
    is_supervisory: bool
    is_system: bool
    is_active: bool
    sort_order: int
    model_config = ConfigDict(from_attributes=True)


class DepartmentCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Z][A-Z0-9_]*$")
    name: str = Field(min_length=2, max_length=100)
    sort_order: int = Field(default=100, ge=0, le=9999)
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("部门名称不能为空")
        return trimmed


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    sort_order: int | None = Field(default=None, ge=0, le=9999)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("部门名称不能为空")
        return trimmed


class AdminOut(BaseModel):
    id: int
    account: str
    real_name: str
    phone: str
    id_card: str
    department_id: int
    department_name: str
    department_is_supervisory: bool = False
    user_id: int
    status: str
    is_active: bool = True
    reject_reason: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime | None = None
    model_config = ConfigDict(from_attributes=True)


class AdminRejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class AdminCreateRequest(BaseModel):
    """Supervisory admin creates a non-supervisory admin account directly."""

    account: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(min_length=8, max_length=128)
    real_name: str = Field(min_length=2, max_length=50)
    phone: str = Field(min_length=11, max_length=20)
    id_card: str = Field(min_length=18, max_length=18)
    department_id: int = Field(gt=0)

    @field_validator("real_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("不能为空")
        return trimmed

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        phone = value.strip()
        if not re.fullmatch(r"1\d{10}", phone):
            raise ValueError("手机号须为 11 位中国大陆号码")
        return phone

    @field_validator("id_card")
    @classmethod
    def validate_id_card(cls, value: str) -> str:
        card = value.strip().upper()
        if not re.fullmatch(r"\d{17}[\dX]", card):
            raise ValueError("身份证号格式不正确")
        return card


class AdminPrivilegeUpdate(BaseModel):
    is_active: bool


class UserOut(BaseModel):
    id: int
    username: str
    email: EmailStr
    role: str
    org_id: int = 1
    is_active: bool
    is_supervisory: bool = False
    department_name: str | None = None
    model_config = ConfigDict(from_attributes=True)


class StudentRegisterOut(BaseModel):
    """Student self-register result (auto-approve syncs to users/students)."""

    id: int
    username: str
    email: str
    role: str = "student"
    org_id: int = 1
    is_active: bool
    signup_id: int
    status: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
