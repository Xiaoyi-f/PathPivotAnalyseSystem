from pydantic import BaseModel, Field


class LoginRequest(BaseModel):

    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=64)


class LoginVO(BaseModel):

    access_token: str
    username: str
    nickname: str
    role: str


class UserInfoVO(BaseModel):

    username: str
    nickname: str
    role: str
    buttons: dict
