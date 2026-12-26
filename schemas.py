from pydantic import BaseModel, EmailStr
from typing import Optional


class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    role: str

    class Config:
        from_attributes = True


class OrderCreate(BaseModel):
    delivery_address: str
    total_amount: float


class OrderResponse(BaseModel):
    id: int
    customer_id: int
    rider_id: Optional[int] = None
    status: str
    delivery_address: str
    total_amount: float

    class Config:
        from_attributes = True