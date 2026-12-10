"""
KadaiMate - Pydantic Request & Response Validators
Ensures strict type validation, precision for monetary fields, and clean API contracts.
"""

from typing import Optional, List, Dict, Any, Literal
from decimal import Decimal
from datetime import datetime, date
from pydantic import BaseModel, Field, field_validator


# =====================================================================
# Auth & User Models
# =====================================================================
class UserRegisterRequest(BaseModel):
    owner_name: str = Field(..., min_length=2, max_length=120, description="Full name of shop owner")
    email: Optional[str] = Field(default=None, max_length=191, description="Registered email address")
    password: str = Field(..., min_length=6, max_length=128)
    confirm_password: Optional[str] = Field(default=None, min_length=6, max_length=128)
    username: Optional[str] = Field(default=None, min_length=3, max_length=80)
    shop_name: Optional[str] = Field(default="My Kirana Store", max_length=150)
    phone: Optional[str] = Field(default=None, max_length=20)
    preferred_language: Literal["en", "ta", "hi", "te", "ml", "kn"] = "en"


class UserLoginRequest(BaseModel):
    username: str = Field(..., description="Email address, username, or registered phone number")
    password: str


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=191)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=6, max_length=128)
    confirm_password: str = Field(..., min_length=6, max_length=128)


class UserUpdateRequest(BaseModel):
    shop_name: Optional[str] = None
    owner_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    preferred_language: Optional[Literal["en", "ta", "hi", "te", "ml", "kn"]] = None


class UserResponse(BaseModel):
    id: int
    username: str
    shop_name: str
    owner_name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    preferred_language: str = "en"
    created_at: Optional[datetime] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class MessageResponse(BaseModel):
    success: bool
    message: str
    reset_link: Optional[str] = None


# =====================================================================
# Product & Inventory Models
# =====================================================================
class ProductCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    name_secondary: Optional[str] = Field(default=None, max_length=150)
    barcode: Optional[str] = Field(default=None, max_length=64)
    category: str = Field(default="General", max_length=80)
    unit: str = Field(default="pcs", max_length=20)
    cost_price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    selling_price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    current_stock: Decimal = Field(default=Decimal("0.000"), ge=Decimal("0.000"))
    min_stock_level: Decimal = Field(default=Decimal("5.000"), ge=Decimal("0.000"))


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    name_secondary: Optional[str] = None
    barcode: Optional[str] = None
    category: Optional[str] = None
    unit: Optional[str] = None
    cost_price: Optional[Decimal] = None
    selling_price: Optional[Decimal] = None
    current_stock: Optional[Decimal] = None
    min_stock_level: Optional[Decimal] = None
    is_active: Optional[bool] = None


class StockAdjustment(BaseModel):
    quantity_change: Decimal
    change_type: Literal["PURCHASE", "SALE", "RETURN", "DAMAGE", "ADJUSTMENT"] = "ADJUSTMENT"
    notes: Optional[str] = None


class ProductResponse(BaseModel):
    id: int
    name: str
    name_secondary: Optional[str] = None
    barcode: Optional[str] = None
    category: str
    unit: str
    cost_price: Decimal
    selling_price: Decimal
    current_stock: Decimal
    min_stock_level: Decimal
    is_active: bool
    is_low_stock: Optional[bool] = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# =====================================================================
# Sale & Bill Models
# =====================================================================
class SaleItemCreate(BaseModel):
    product_id: Optional[int] = None
    product_name: str
    quantity: Decimal = Field(..., gt=Decimal("0.000"))
    unit: str = "pcs"
    unit_price: Decimal = Field(..., ge=Decimal("0.00"))
    subtotal: Optional[Decimal] = None


class SaleCreate(BaseModel):
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    items: List[SaleItemCreate] = Field(..., min_length=1)
    discount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    tax: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    payment_method: Literal["CASH", "UPI", "CARD", "UDHAR", "SPLIT"] = "CASH"
    payment_status: Literal["PAID", "PENDING", "PARTIAL"] = "PAID"
    notes: Optional[str] = None


class SaleItemResponse(BaseModel):
    id: int
    sale_id: int
    product_id: Optional[int] = None
    product_name: str
    quantity: Decimal
    unit: str
    unit_price: Decimal
    subtotal: Decimal


class SaleResponse(BaseModel):
    id: int
    invoice_no: str
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total_amount: Decimal
    payment_method: str
    payment_status: str
    notes: Optional[str] = None
    created_at: Optional[datetime] = None
    items: Optional[List[SaleItemResponse]] = []


# =====================================================================
# Expense Models
# =====================================================================
class ExpenseCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=150)
    category: str = Field(default="General", max_length=80)
    amount: Decimal = Field(..., gt=Decimal("0.00"))
    payment_method: Literal["CASH", "UPI", "BANK_TRANSFER", "OTHER"] = "CASH"
    expense_date: Optional[date] = None
    notes: Optional[str] = None


class ExpenseUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    amount: Optional[Decimal] = None
    payment_method: Optional[Literal["CASH", "UPI", "BANK_TRANSFER", "OTHER"]] = None
    expense_date: Optional[date] = None
    notes: Optional[str] = None


class ExpenseResponse(BaseModel):
    id: int
    title: str
    category: str
    amount: Decimal
    payment_method: str
    expense_date: date
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


# =====================================================================
# Customer & Khata Models
# =====================================================================
class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=20)
    email: Optional[str] = None
    address: Optional[str] = None
    credit_limit: Decimal = Field(default=Decimal("5000.00"), ge=Decimal("0.00"))


class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    credit_limit: Optional[Decimal] = None
    is_active: Optional[bool] = None


class CustomerTransactionCreate(BaseModel):
    customer_id: int
    type: Literal["CREDIT", "PAYMENT", "ADJUSTMENT"]
    amount: Decimal = Field(..., gt=Decimal("0.00"))
    payment_mode: str = "CASH"
    description: Optional[str] = None


class CustomerTransactionResponse(BaseModel):
    id: int
    customer_id: int
    sale_id: Optional[int] = None
    type: str
    amount: Decimal
    payment_mode: Optional[str] = "CASH"
    description: Optional[str] = None
    balance_after: Decimal
    created_at: Optional[datetime] = None


class CustomerResponse(BaseModel):
    id: int
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    credit_limit: Decimal
    current_balance: Decimal
    is_active: bool
    created_at: Optional[datetime] = None


# =====================================================================
# AI Voice Assistant Models
# =====================================================================
class VoiceCommandRequest(BaseModel):
    text: str = Field(..., min_length=1)
    language: Literal["en", "ta", "hi", "te", "ml", "kn"] = "en"
    context: Optional[Dict[str, Any]] = None


class VoiceCommandResponse(BaseModel):
    success: bool
    language: str
    original_text: str
    detected_action: str
    parsed_entities: Dict[str, Any]
    speech_reply: str
    tts_text: Optional[str] = None
    execution_result: Optional[Dict[str, Any]] = None
    requires_confirmation: bool = False
    confirmation_payload: Optional[Dict[str, Any]] = None
