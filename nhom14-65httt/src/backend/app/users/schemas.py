"""Quy tắc chung cho thông tin đăng ký và chỉnh sửa hồ sơ."""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=3,
        max_length=254,
        pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$",
    ),
]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: FullName | None = None
    email: Email | None = None
    current_password: str | None = Field(default=None, min_length=1, max_length=128, repr=False)

    @model_validator(mode="after")
    def check_changes(self) -> Self:
        fields = self.model_fields_set & {"full_name", "email"}
        if not fields or any(getattr(self, field) is None for field in fields):
            raise ValueError("Cần cung cấp họ tên hoặc email hợp lệ.")
        return self
