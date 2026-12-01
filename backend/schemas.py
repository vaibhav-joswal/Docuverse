import re

from pydantic import BaseModel, Field, field_validator

from .agent import Mode


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        value = value.strip().casefold()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value) or value.endswith("@demo.documind.invalid"):
            raise ValueError("Enter a valid email address.")
        return value


class Title(BaseModel):
    title: str = Field(min_length=1, max_length=100)

    @field_validator("title")
    @classmethod
    def trim(cls, value):
        if not value.strip():
            raise ValueError("Enter a title.")
        return value.strip()


class ChatInput(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    mode: Mode = "auto"
    document_ids: list[str] = Field(default_factory=list, max_length=20)
    regenerate: bool = False

    @field_validator("question")
    @classmethod
    def trim(cls, value):
        if not value.strip():
            raise ValueError("Enter a question.")
        return value.strip()
