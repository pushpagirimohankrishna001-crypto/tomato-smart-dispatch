# Tomato Smart Dispatch API

## Project Description
Tomato Smart Dispatch is a smart food delivery dispatch system developed using Python, FastAPI and MySQL.

## Technologies Used
- Python
- FastAPI
- MySQL
- SQLAlchemy
- JWT Authentication
- Git and GitHub

## Features
- User Registration and Login
- JWT Authentication
- Order Management
- Rider Management
- Nearest Rider Assignment
- Live Rider Location Updates
- Order Tracking
- Estimated Delivery Time Calculation
- Order Status Updates
- Payment Webhook Integration
- Customer Support API

## Installation

Install dependencies:

pip install -r requirements.txt

## Run the Project

uvicorn main:app --reload

## API Documentation

http://127.0.0.1:8000/docs

## Developer
Mohan Krishna

## Project Architecture

The system follows a backend API architecture.

Customer/Admin/Rider
        |
        v
   FastAPI Backend
        |
        v
   Business Logic
        |
        v
    MySQL Database

## System Modules

1. User Authentication
2. Order Management
3. Rider Management
4. Rider Assignment
5. Order Tracking
6. ETA Calculation
7. Payment Integration
8. Customer Support