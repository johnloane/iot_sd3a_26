from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, EmailStr


class UserBase(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    email: EmailStr = Field(max_length=255)
    
class UserCreate(UserBase):
    pass 

class UserResponse(UserBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    image_file: str | None
    image_path: str
    
    
class UserUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=1, max_length=50)
    email: EmailStr | None = Field(default=None, max_length=255)
    image_file: str | None = Field(default=None, min_length=1, max_length=200)

class ReadingBase(BaseModel):
    name : str = Field(min_length=1, max_length=20)
    value : float
    
    
class ReadingCreate(ReadingBase):
    user_id: int 


class ReadingResponse(ReadingBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    user_id: int
    datetimestamp: datetime
    author: UserResponse
    

class ReadingUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=20)
    value: float | None = Field(default=-999.0)
    
    
    
    
    
    
