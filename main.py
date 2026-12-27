import os
from dotenv import load_dotenv
from fastapi.responses import FileResponse
import math
import hmac
import hashlib
import json

from datetime import datetime, timedelta

from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from pydantic import BaseModel
from sqlalchemy.orm import Session
from jose import jwt, JWTError

import models
import schemas

from database import engine, SessionLocal, Base
from auth import hash_password, verify_password


# DATABASE
Base.metadata.create_all(bind=engine)


# FASTAPI APP
app = FastAPI(title="Tomato Smart Dispatch API")
from fastapi.staticfiles import StaticFiles

app.mount("/static", StaticFiles(directory="static"), name="static")
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# SETTINGS
load_dotenv()
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = "HS256"
PAYMENT_WEBHOOK_SECRET = os.getenv("PAYMENT_WEBHOOK_SECRET")

security = HTTPBearer()


# PAYMENT REQUEST MODEL
class PaymentWebhook(BaseModel):
    order_id: int
    payment_status: str


# DATABASE SESSION
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# CREATE JWT TOKEN
def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=60)
    to_encode.update({"exp": expire})

    return jwt.encode(
        to_encode,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


# CURRENT USER
def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")

        if user_id is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )

    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Token expired or invalid"
        )

    user = db.query(models.User).filter(
        models.User.id == int(user_id)
    ).first()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    return user


# DISTANCE CALCULATION
def calculate_distance(lat1, lon1, lat2, lon2):
    R = 6371

    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R * c


# HOME
@app.get("/")
def home():
    return FileResponse("static/index.html")
    }


# HEALTH
@app.get("/health")
def health():
    return {"status": "healthy"}


# REGISTER
@app.post("/register")
def register(
    user: schemas.UserCreate,
    db: Session = Depends(get_db)
):
    existing_user = db.query(models.User).filter(
        models.User.email == user.email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    new_user = models.User(
        name=user.name,
        email=user.email,
        password=hash_password(user.password),
        role="customer"
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "message": "User registered successfully",
        "user_id": new_user.id
    }


# LOGIN
@app.post("/login")
def login(
    user: schemas.UserLogin,
    db: Session = Depends(get_db)
):
    existing_user = db.query(models.User).filter(
        models.User.email == user.email
    ).first()

    if not existing_user:
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password"
        )

    if not verify_password(
        user.password,
        existing_user.password
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password"
        )

    token = create_access_token({
        "sub": str(existing_user.id)
    })

    return {
        "access_token": token,
        "token_type": "bearer"
    }


# PROFILE
@app.get("/profile")
def profile(
    current_user: models.User = Depends(get_current_user)
):
    return {
        "id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "role": current_user.role
    }


# CREATE ORDER
@app.post("/orders")
def create_order(
    order: schemas.OrderCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    new_order = models.Order(
        customer_id=current_user.id,
        delivery_address=order.delivery_address,
        total_amount=order.total_amount,
        status="pending"
    )

    db.add(new_order)
    db.commit()
    db.refresh(new_order)

    return {
        "message": "Order created successfully",
        "order_id": new_order.id,
        "status": new_order.status
    }


# GET ALL ORDERS
@app.get("/orders")
def get_orders(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    query = db.query(models.Order)

    if current_user.role != "admin":
        query = query.filter(
            models.Order.customer_id == current_user.id
        )

    return query.all()


# GET SINGLE ORDER
@app.get("/orders/{order_id}")
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    order = db.query(models.Order).filter(
        models.Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if (
        current_user.role != "admin"
        and order.customer_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="Not authorized"
        )

    return order


# CANCEL ORDER
@app.patch("/orders/{order_id}/cancel")
def cancel_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    order = db.query(models.Order).filter(
        models.Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if (
        current_user.role != "admin"
        and order.customer_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="Not authorized"
        )

    if order.status != "pending":
        raise HTTPException(
            status_code=400,
            detail="Only pending orders can be cancelled"
        )

    order.status = "cancelled"
    db.commit()

    return {"message": "Order cancelled successfully"}


# CREATE RIDER
@app.post("/riders")
def create_rider(
    name: str,
    db: Session = Depends(get_db)
):
    rider = models.Rider(
        name=name,
        latitude=0,
        longitude=0,
        is_available=1
    )

    db.add(rider)
    db.commit()
    db.refresh(rider)

    return {
        "message": "Rider created successfully",
        "rider_id": rider.id
    }


# GET RIDERS
@app.get("/riders")
def get_riders(db: Session = Depends(get_db)):
    return db.query(models.Rider).all()


# UPDATE RIDER LOCATION
@app.patch("/riders/{rider_id}/location")
def update_rider_location(
    rider_id: int,
    latitude: float,
    longitude: float,
    db: Session = Depends(get_db)
):
    rider = db.query(models.Rider).filter(
        models.Rider.id == rider_id
    ).first()

    if not rider:
        raise HTTPException(
            status_code=404,
            detail="Rider not found"
        )

    rider.latitude = latitude
    rider.longitude = longitude

    db.commit()

    return {"message": "Rider location updated successfully"}


# AUTOMATIC RIDER MOVEMENT SIMULATION
import threading
import time

def simulate_rider_movement():
    while True:
        db = SessionLocal()
        riders = db.query(models.Rider).all()

        for rider in riders:
            rider.latitude += 0.0001
            rider.longitude += 0.0001

        db.commit()
        db.close()
        time.sleep(5)

threading.Thread(
    target=simulate_rider_movement,
    daemon=True
).start()


# ASSIGN NEAREST RIDER
@app.post("/orders/{order_id}/assign-rider")
def assign_rider(
    order_id: int,
    latitude: float,
    longitude: float,
    db: Session = Depends(get_db)
):
    order = db.query(models.Order).filter(
        models.Order.id == order_id
    ).with_for_update().first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order.status != "pending":
        raise HTTPException(
            status_code=400,
            detail="Order is not available for assignment"
        )

    riders = db.query(models.Rider).filter(
        models.Rider.is_available == 1
    ).with_for_update().all()

    available_riders = [
        rider for rider in riders
        if rider.latitude is not None
        and rider.longitude is not None
        and (rider.latitude != 0 or rider.longitude != 0)
    ]

    if not available_riders:
        raise HTTPException(
            status_code=404,
            detail="No available riders"
        )

    nearest_rider = min(
        available_riders,
        key=lambda rider: calculate_distance(
            latitude,
            longitude,
            rider.latitude,
            rider.longitude
        )
    )

    nearest_rider.is_available = 0
    order.rider_id = nearest_rider.id
    order.status = "assigned"

    db.commit()
    db.refresh(order)

    return {
        "message": "Rider assigned successfully",
        "rider_id": nearest_rider.id,
        "rider_name": nearest_rider.name,
        "status": order.status
    }


# TRACK ORDER
@app.get("/orders/{order_id}/track")
def track_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    order = db.query(models.Order).filter(
        models.Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if (
        current_user.role != "admin"
        and order.customer_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="Not authorized"
        )

    if not order.rider_id:
        raise HTTPException(
            status_code=404,
            detail="Rider not assigned"
        )

    rider = db.query(models.Rider).filter(
        models.Rider.id == order.rider_id
    ).first()

    return {
        "order_id": order.id,
        "rider_id":rider.id,
        "rider_name": rider.name,
        "latitude": rider.latitude,
        "longitude": rider.longitude
    }


# ETA
@app.get("/orders/{order_id}/eta")
def calculate_eta(
    order_id: int,
    destination_latitude: float,
    destination_longitude: float,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    order = db.query(models.Order).filter(
        models.Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if (
        current_user.role != "admin"
        and order.customer_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="Not authorized"
        )

    if not order.rider_id:
        raise HTTPException(
            status_code=400,
            detail="Rider not assigned"
        )

    rider = db.query(models.Rider).filter(
        models.Rider.id == order.rider_id
    ).first()

    distance = calculate_distance(
        rider.latitude,
        rider.longitude,
        destination_latitude,
        destination_longitude
    )

    distance = distance * 1.3
    eta_minutes = (distance / 25) * 60

    return {
        "message": "Estimated delivery time calculated",
        "distance_km": round(distance, 2),
        "estimated_minutes": round(eta_minutes, 2)
    }


# UPDATE ORDER STATUS
@app.patch("/orders/{order_id}/status")
def update_order_status(
    order_id: int,
    new_status: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    allowed_statuses = {
        "assigned": ["picked_up"],
        "picked_up": ["delivered"]
    }

    order = db.query(models.Order).filter(
        models.Order.id == order_id
    ).with_for_update().first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if current_user.role not in ["admin", "rider"]:
        raise HTTPException(
            status_code=403,
            detail="Only admin or rider can update order status"
        )

    if new_status not in allowed_statuses.get(order.status, []):
        raise HTTPException(
            status_code=400,
            detail="Invalid order status transition"
        )

    order.status = new_status
    db.commit()
    db.refresh(order)

    return {
        "message": "Order status updated successfully",
        "order_id": order.id,
        "status": order.status
    }


# PAYMENT WEBHOOK
@app.post("/payments/webhook")
def payment_webhook(
    payment: PaymentWebhook,
    x_payment_signature: str = Header(None),
    db: Session = Depends(get_db)
):
    if not x_payment_signature:
        raise HTTPException(
            status_code=401,
            detail="Payment signature missing"
        )

    body = json.dumps(
        payment.model_dump(),
        separators=(",", ":")
    ).encode()

    expected_signature = hmac.new(
        PAYMENT_WEBHOOK_SECRET.encode(),
        body,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(
        expected_signature,
        x_payment_signature
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid payment signature"
        )

    if payment.payment_status not in ["paid", "failed"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid payment status"
        )

    order = db.query(models.Order).filter(
        models.Order.id == payment.order_id
    ).with_for_update().first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    order.payment_status = payment.payment_status
    db.commit()
    db.refresh(order)

    return {
        "message": "Payment webhook verified successfully",
        "order_id": order.id,
        "payment_status": order.payment_status
    }


# AI CUSTOMER SUPPORT
@app.get("/support")
def customer_support(
    question: str,
    current_user: models.User = Depends(get_current_user)
):
    q = question.lower()

    if "order" in q and ("track" in q or "where" in q):
        answer = "Please use the order tracking API to check your order location."

    elif "payment" in q:
        answer = "Please check your payment status using the order details API."

    elif "delivery" in q or "eta" in q:
        answer = "Please use the ETA API to check your estimated delivery time."

    elif "cancel" in q:
        answer = "Only pending orders can be cancelled."

    elif "rider" in q:
        answer = "You can check your assigned rider using the tracking API."

    elif "hello" in q or "hi" in q:
        answer = "Hello! Welcome to Tomato Smart Dispatch Support. How can I help you?"

    else:
        answer = "Thank you for contacting Tomato Support. Please provide more details about your issue."

    return {
        "message": "Customer support response generated",
        "customer": current_user.name,
        "question": question,
        "answer": answer
    }