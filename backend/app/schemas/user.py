from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Language = Literal["fr", "en", "darija"]


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(min_length=6, max_length=72)
    preferred_language: Language = "fr"


class UserLogin(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    preferred_language: Language


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
