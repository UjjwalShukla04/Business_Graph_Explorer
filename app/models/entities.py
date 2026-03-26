from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class OrderStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class DeliveryStatus(str, Enum):
    SCHEDULED = "scheduled"
    IN_TRANSIT = "in_transit"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    FAILED = "failed"


class InvoiceStatus(str, Enum):
    DRAFT = "draft"
    SENT = "sent"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


class PaymentStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"


class PaymentMethod(str, Enum):
    CREDIT_CARD = "credit_card"
    DEBIT_CARD = "debit_card"
    BANK_TRANSFER = "bank_transfer"
    CASH = "cash"
    CHECK = "check"
    DIGITAL_WALLET = "digital_wallet"


class Address(BaseModel):
    id: str = Field(..., description="Unique address identifier")
    street: str
    city: str
    state: Optional[str] = None
    postal_code: Optional[str] = None
    country: str = "USA"
    address_type: str = "shipping"  # shipping, billing, plant

    class Config:
        json_schema_extra = {
            "example": {
                "id": "ADDR001",
                "street": "123 Industrial Blvd",
                "city": "Chicago",
                "state": "IL",
                "postal_code": "60601",
                "country": "USA",
                "address_type": "shipping"
            }
        }


class Customer(BaseModel):
    id: str = Field(..., description="Unique customer identifier")
    name: str
    email: str
    phone: Optional[str] = None
    address_id: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    customer_group: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)

    class Config:
        json_schema_extra = {
            "example": {
                "id": "CUST001",
                "name": "Acme Corporation",
                "email": "orders@acme.com",
                "phone": "+1-555-0123",
                "city": "New York",
                "country": "USA",
                "customer_group": "Enterprise"
            }
        }


class Product(BaseModel):
    id: str = Field(..., description="Unique product / material identifier")
    name: str
    sku: str
    description: Optional[str] = None
    category: Optional[str] = None
    material_type: Optional[str] = None   # RAW, FINISHED, SEMI-FINISHED
    plant_id: Optional[str] = None        # supplying plant
    unit_price: float
    currency: str = "USD"

    class Config:
        json_schema_extra = {
            "example": {
                "id": "PROD001",
                "name": "Industrial Bearing",
                "sku": "IB-001",
                "category": "Mechanical Parts",
                "material_type": "FINISHED",
                "unit_price": 49.99,
                "currency": "USD"
            }
        }


class Plant(BaseModel):
    id: str
    name: str
    address_id: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    plant_type: Optional[str] = None  # manufacturing, warehouse, distribution


class OrderItem(BaseModel):
    product_id: str
    quantity: int
    unit_price: float
    total_price: float


class Order(BaseModel):
    id: str = Field(..., description="Unique order / sales order identifier")
    customer_id: str
    order_date: datetime = Field(default_factory=datetime.now)
    status: OrderStatus = OrderStatus.PENDING
    total_amount: float
    currency: str = "USD"
    items: List[OrderItem]
    shipping_address_id: Optional[str] = None
    billing_address_id: Optional[str] = None
    notes: Optional[str] = None
    plant_id: Optional[str] = None

    class Config:
        json_schema_extra = {
            "example": {
                "id": "ORD001",
                "customer_id": "CUST001",
                "order_date": "2024-01-15T10:30:00",
                "status": "confirmed",
                "total_amount": 299.95,
                "currency": "USD",
                "items": [
                    {"product_id": "PROD001", "quantity": 2, "unit_price": 29.99, "total_price": 59.98}
                ]
            }
        }


class Delivery(BaseModel):
    id: str = Field(..., description="Unique delivery identifier")
    order_id: str
    customer_id: str
    tracking_number: Optional[str] = None
    carrier: Optional[str] = None
    status: DeliveryStatus = DeliveryStatus.SCHEDULED
    scheduled_date: Optional[datetime] = None
    actual_delivery_date: Optional[datetime] = None
    delivery_address_id: Optional[str] = None
    plant_id: Optional[str] = None         # dispatched from plant
    recipient_name: str
    recipient_phone: Optional[str] = None

    class Config:
        json_schema_extra = {
            "example": {
                "id": "DEL001",
                "order_id": "ORD001",
                "customer_id": "CUST001",
                "tracking_number": "TRK123456789",
                "carrier": "FedEx",
                "status": "in_transit",
                "recipient_name": "John Doe"
            }
        }


class Invoice(BaseModel):
    id: str = Field(..., description="Unique invoice / billing document identifier")
    order_id: str
    customer_id: str
    delivery_id: Optional[str] = None      # invoice tied to delivery
    invoice_number: str
    issue_date: datetime = Field(default_factory=datetime.now)
    due_date: datetime
    status: InvoiceStatus = InvoiceStatus.DRAFT
    subtotal: float
    tax_amount: float
    total_amount: float
    currency: str = "USD"
    billing_address_id: Optional[str] = None

    class Config:
        json_schema_extra = {
            "example": {
                "id": "INV001",
                "order_id": "ORD001",
                "customer_id": "CUST001",
                "invoice_number": "INV-2024-001",
                "issue_date": "2024-01-15T10:30:00",
                "due_date": "2024-02-15T10:30:00",
                "status": "sent",
                "subtotal": 299.95,
                "tax_amount": 24.99,
                "total_amount": 324.94,
                "currency": "USD"
            }
        }


class Payment(BaseModel):
    id: str = Field(..., description="Unique payment / journal entry identifier")
    invoice_id: str
    customer_id: str
    amount: float
    currency: str = "USD"
    payment_date: datetime = Field(default_factory=datetime.now)
    payment_method: PaymentMethod
    status: PaymentStatus = PaymentStatus.PENDING
    transaction_id: Optional[str] = None
    reference_number: Optional[str] = None
    journal_entry_id: Optional[str] = None  # accounting journal entry

    class Config:
        json_schema_extra = {
            "example": {
                "id": "PAY001",
                "invoice_id": "INV001",
                "customer_id": "CUST001",
                "amount": 324.94,
                "currency": "USD",
                "payment_date": "2024-01-20T14:30:00",
                "payment_method": "bank_transfer",
                "status": "completed",
                "transaction_id": "TXN123456789"
            }
        }


class GraphEntity(BaseModel):
    """Generic wrapper for any entity in the graph"""
    labels: List[str]
    properties: Dict[str, Any]
    relationships: Optional[List[Dict[str, Any]]] = None


class OrderStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class DeliveryStatus(str, Enum):
    SCHEDULED = "scheduled"
    IN_TRANSIT = "in_transit"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    FAILED = "failed"


class InvoiceStatus(str, Enum):
    DRAFT = "draft"
    SENT = "sent"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


class PaymentStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"


class PaymentMethod(str, Enum):
    CREDIT_CARD = "credit_card"
    DEBIT_CARD = "debit_card"
    BANK_TRANSFER = "bank_transfer"
    CASH = "cash"
    CHECK = "check"
    DIGITAL_WALLET = "digital_wallet"


class Customer(BaseModel):
    id: str = Field(..., description="Unique customer identifier")
    name: str
    email: str
    phone: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "CUST001",
                "name": "Acme Corporation",
                "email": "orders@acme.com",
                "phone": "+1-555-0123",
                "address": "123 Business Ave",
                "city": "New York",
                "country": "USA"
            }
        }


class Product(BaseModel):
    id: str = Field(..., description="Unique product identifier")
    name: str
    sku: str
    description: Optional[str] = None
    category: Optional[str] = None
    unit_price: float
    currency: str = "USD"
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "PROD001",
                "name": "Wireless Mouse",
                "sku": "WM-001-BLK",
                "description": "Ergonomic wireless mouse",
                "category": "Electronics",
                "unit_price": 29.99,
                "currency": "USD"
            }
        }


class OrderItem(BaseModel):
    product_id: str
    quantity: int
    unit_price: float
    total_price: float


class Order(BaseModel):
    id: str = Field(..., description="Unique order identifier")
    customer_id: str
    order_date: datetime = Field(default_factory=datetime.now)
    status: OrderStatus = OrderStatus.PENDING
    total_amount: float
    currency: str = "USD"
    items: List[OrderItem]
    shipping_address: Optional[str] = None
    notes: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "ORD001",
                "customer_id": "CUST001",
                "order_date": "2024-01-15T10:30:00",
                "status": "confirmed",
                "total_amount": 299.95,
                "currency": "USD",
                "items": [
                    {"product_id": "PROD001", "quantity": 2, "unit_price": 29.99, "total_price": 59.98}
                ]
            }
        }


class Delivery(BaseModel):
    id: str = Field(..., description="Unique delivery identifier")
    order_id: str
    tracking_number: Optional[str] = None
    carrier: Optional[str] = None
    status: DeliveryStatus = DeliveryStatus.SCHEDULED
    scheduled_date: Optional[datetime] = None
    actual_delivery_date: Optional[datetime] = None
    delivery_address: str
    recipient_name: str
    recipient_phone: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "DEL001",
                "order_id": "ORD001",
                "tracking_number": "TRK123456789",
                "carrier": "FedEx",
                "status": "in_transit",
                "scheduled_date": "2024-01-18T09:00:00",
                "delivery_address": "123 Business Ave, New York, NY 10001",
                "recipient_name": "John Doe"
            }
        }


class Invoice(BaseModel):
    id: str = Field(..., description="Unique invoice identifier")
    order_id: str
    customer_id: str
    invoice_number: str
    issue_date: datetime = Field(default_factory=datetime.now)
    due_date: datetime
    status: InvoiceStatus = InvoiceStatus.DRAFT
    subtotal: float
    tax_amount: float
    total_amount: float
    currency: str = "USD"
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "INV001",
                "order_id": "ORD001",
                "customer_id": "CUST001",
                "invoice_number": "INV-2024-001",
                "issue_date": "2024-01-15T10:30:00",
                "due_date": "2024-02-15T10:30:00",
                "status": "sent",
                "subtotal": 299.95,
                "tax_amount": 24.99,
                "total_amount": 324.94,
                "currency": "USD"
            }
        }


class Payment(BaseModel):
    id: str = Field(..., description="Unique payment identifier")
    invoice_id: str
    customer_id: str
    amount: float
    currency: str = "USD"
    payment_date: datetime = Field(default_factory=datetime.now)
    payment_method: PaymentMethod
    status: PaymentStatus = PaymentStatus.PENDING
    transaction_id: Optional[str] = None
    reference_number: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "PAY001",
                "invoice_id": "INV001",
                "customer_id": "CUST001",
                "amount": 324.94,
                "currency": "USD",
                "payment_date": "2024-01-20T14:30:00",
                "payment_method": "credit_card",
                "status": "completed",
                "transaction_id": "TXN123456789"
            }
        }


class GraphEntity(BaseModel):
    """Generic wrapper for any entity in the graph"""
    labels: List[str]
    properties: Dict[str, Any]
    relationships: Optional[List[Dict[str, Any]]] = None