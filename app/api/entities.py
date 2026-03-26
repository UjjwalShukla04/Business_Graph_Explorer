from fastapi import APIRouter, HTTPException, Query, status
from typing import List, Optional, Dict, Any
from pydantic import BaseModel

from ..models.entities import Customer, Order, Product, Delivery, Invoice, Payment, OrderItem
from ..services.data_ingestion import DataIngestionService
from ..database.neo4j_client import Neo4jClient

router = APIRouter(prefix="/entities", tags=["Entity Management"])

# Shared service instance
db_client = Neo4jClient()
ingestion_service = DataIngestionService(db_client)


# ============== Customer Endpoints ==============

@router.post("/customers", status_code=status.HTTP_201_CREATED)
async def create_customer(customer: Customer):
    """Create a new customer node"""
    try:
        result = ingestion_service.create_customer(customer)
        return {"message": "Customer created successfully", "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/customers/{customer_id}")
async def get_customer(customer_id: str):
    """Get customer by ID"""
    result = db_client.get_node("Customer", customer_id)
    if not result:
        raise HTTPException(status_code=404, detail="Customer not found")
    return result


@router.get("/customers")
async def list_customers(limit: int = Query(default=50, le=500)):
    """List all customers"""
    result = db_client.search_nodes("Customer", limit=limit)
    return {"customers": result, "count": len(result)}


@router.put("/customers/{customer_id}")
async def update_customer(customer_id: str, updates: Dict[str, Any]):
    """Update customer properties"""
    result = db_client.update_node("Customer", customer_id, updates)
    if not result:
        raise HTTPException(status_code=404, detail="Customer not found")
    return {"message": "Customer updated", "data": result}


@router.delete("/customers/{customer_id}")
async def delete_customer(customer_id: str):
    """Delete a customer and all related nodes"""
    deleted = db_client.delete_node("Customer", customer_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Customer not found")
    return {"message": f"Customer {customer_id} deleted"}


# ============== Product Endpoints ==============

@router.post("/products", status_code=status.HTTP_201_CREATED)
async def create_product(product: Product):
    """Create a new product node"""
    try:
        result = ingestion_service.create_product(product)
        return {"message": "Product created successfully", "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/products/{product_id}")
async def get_product(product_id: str):
    """Get product by ID"""
    result = db_client.get_node("Product", product_id)
    if not result:
        raise HTTPException(status_code=404, detail="Product not found")
    return result


@router.get("/products")
async def list_products(limit: int = Query(default=50, le=500)):
    """List all products"""
    result = db_client.search_nodes("Product", limit=limit)
    return {"products": result, "count": len(result)}


# ============== Order Endpoints ==============

@router.post("/orders", status_code=status.HTTP_201_CREATED)
async def create_order(order: Order):
    """Create a new order with relationships"""
    try:
        result = ingestion_service.create_order(order)
        return {"message": "Order created successfully", "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/orders/{order_id}")
async def get_order(order_id: str):
    """Get order by ID"""
    result = db_client.get_node("Order", order_id)
    if not result:
        raise HTTPException(status_code=404, detail="Order not found")
    return result


@router.get("/orders")
async def list_orders(
    status: Optional[str] = None,
    customer_id: Optional[str] = None,
    limit: int = Query(default=50, le=500)
):
    """List orders with optional filters"""
    filters = {}
    if status:
        filters["status"] = status
    if customer_id:
        filters["customer_id"] = customer_id
    result = db_client.search_nodes("Order", filters=filters if filters else None, limit=limit)
    return {"orders": result, "count": len(result)}


@router.put("/orders/{order_id}/status")
async def update_order_status(order_id: str, new_status: str):
    """Update order status"""
    result = db_client.update_node("Order", order_id, {"status": new_status})
    if not result:
        raise HTTPException(status_code=404, detail="Order not found")
    return {"message": "Order status updated", "data": result}


# ============== Delivery Endpoints ==============

@router.post("/deliveries", status_code=status.HTTP_201_CREATED)
async def create_delivery(delivery: Delivery):
    """Create a new delivery"""
    try:
        result = ingestion_service.create_delivery(delivery)
        return {"message": "Delivery created successfully", "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/deliveries/{delivery_id}")
async def get_delivery(delivery_id: str):
    """Get delivery by ID"""
    result = db_client.get_node("Delivery", delivery_id)
    if not result:
        raise HTTPException(status_code=404, detail="Delivery not found")
    return result


@router.get("/deliveries")
async def list_deliveries(
    status: Optional[str] = None,
    limit: int = Query(default=50, le=500)
):
    """List deliveries with optional status filter"""
    filters = {"status": status} if status else None
    result = db_client.search_nodes("Delivery", filters=filters, limit=limit)
    return {"deliveries": result, "count": len(result)}


@router.put("/deliveries/{delivery_id}/status")
async def update_delivery_status(delivery_id: str, new_status: str, tracking_number: Optional[str] = None):
    """Update delivery status"""
    updates = {"status": new_status}
    if tracking_number:
        updates["tracking_number"] = tracking_number
    result = db_client.update_node("Delivery", delivery_id, updates)
    if not result:
        raise HTTPException(status_code=404, detail="Delivery not found")
    return {"message": "Delivery status updated", "data": result}


# ============== Invoice Endpoints ==============

@router.post("/invoices", status_code=status.HTTP_201_CREATED)
async def create_invoice(invoice: Invoice):
    """Create a new invoice"""
    try:
        result = ingestion_service.create_invoice(invoice)
        return {"message": "Invoice created successfully", "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/invoices/{invoice_id}")
async def get_invoice(invoice_id: str):
    """Get invoice by ID"""
    result = db_client.get_node("Invoice", invoice_id)
    if not result:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return result


@router.get("/invoices")
async def list_invoices(
    status: Optional[str] = None,
    customer_id: Optional[str] = None,
    limit: int = Query(default=50, le=500)
):
    """List invoices with optional filters"""
    filters = {}
    if status:
        filters["status"] = status
    if customer_id:
        filters["customer_id"] = customer_id
    result = db_client.search_nodes("Invoice", filters=filters if filters else None, limit=limit)
    return {"invoices": result, "count": len(result)}


# ============== Payment Endpoints ==============

@router.post("/payments", status_code=status.HTTP_201_CREATED)
async def create_payment(payment: Payment):
    """Record a new payment"""
    try:
        result = ingestion_service.create_payment(payment)
        return {"message": "Payment created successfully", "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/payments/{payment_id}")
async def get_payment(payment_id: str):
    """Get payment by ID"""
    result = db_client.get_node("Payment", payment_id)
    if not result:
        raise HTTPException(status_code=404, detail="Payment not found")
    return result


@router.get("/payments")
async def list_payments(
    status: Optional[str] = None,
    customer_id: Optional[str] = None,
    limit: int = Query(default=50, le=500)
):
    """List payments with optional filters"""
    filters = {}
    if status:
        filters["status"] = status
    if customer_id:
        filters["customer_id"] = customer_id
    result = db_client.search_nodes("Payment", filters=filters if filters else None, limit=limit)
    return {"payments": result, "count": len(result)}


# ============== Bulk Import ==============

class BulkImportPayload(BaseModel):
    customers: Optional[List[Dict[str, Any]]] = None
    products: Optional[List[Dict[str, Any]]] = None
    orders: Optional[List[Dict[str, Any]]] = None
    deliveries: Optional[List[Dict[str, Any]]] = None
    invoices: Optional[List[Dict[str, Any]]] = None
    payments: Optional[List[Dict[str, Any]]] = None


@router.post("/import", status_code=status.HTTP_201_CREATED)
async def bulk_import(payload: BulkImportPayload):
    """Bulk import all entity types at once"""
    try:
        data = payload.model_dump(exclude_none=True)
        result = ingestion_service.import_from_dict(data)
        return {"message": "Bulk import completed", "summary": result["summary"]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))