from pydantic import BaseModel, ConfigDict, Field
from typing import Optional

class UserBase(BaseModel):
    username: str = Field(..., min_length=1, max_length=128)
    full_name: Optional[str] = None
    region: Optional[str] = None

class UserCreate(UserBase):
    password: str = Field(..., min_length=1, max_length=256)

class User(UserBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    is_active: bool = True

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None

class SetupStatus(BaseModel):
    needs_setup: bool
    setup_completed: bool
    user_exists: bool
