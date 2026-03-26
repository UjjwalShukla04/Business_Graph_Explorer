from typing import List, Dict, Any, Union
from datetime import datetime
import logging

from ..database.neo4j_client import Neo4jClient
from ..models.entities import Order, Delivery, Invoice, Payment, Customer, Product, OrderItem
from ..models.relationships import RelationshipType

logger = logging.getLogger(__name__)


class DataIngestionService:
    """Service for ingesting business data into the graph database"""
    
    def __init__(self, db_client: Neo4jClient = None):
        self.db = db_client or Neo4jClient()
    
    # ============== Individual Entity Creation ==============
    
    def create_customer(self, customer: Customer) -> Dict[str, Any]:
        """Create a Customer node"""
        properties = customer.model_dump()
        result = self.db.create_node("Customer", properties)
        logger.info(f"Created customer: {customer.id}")
        return result
    
    def create_product(self, product: Product) -> Dict[str, Any]:
        """Create a Product node"""
        properties = product.model_dump()
        result = self.db.create_node("Product", properties)
        logger.info(f"Created product: {product.id}")
        return result
    
    def create_order(self, order: Order) -> Dict[str, Any]:
        """Create an Order node with relationships to Customer and Products"""
        # Create order node
        order_props = order.model_dump()
        order_props.pop('items', None)  # Remove items from order properties
        result = self.db.create_node("Order", order_props)
        
        # Create relationship to customer
        self.db.create_relationship(
            "Order", order.id,
            "Customer", order.customer_id,
            RelationshipType.PLACED_BY,
            {"order_date": order.order_date.isoformat()}
        )
        
        # Create relationships to products (order items)
        for item in order.items:
            self.db.create_relationship(
                "Order", order.id,
                "Product", item.product_id,
                RelationshipType.CONTAINS,
                {
                    "quantity": item.quantity,
                    "unit_price": item.unit_price,
                    "total_price": item.total_price
                }
            )
        
        logger.info(f"Created order: {order.id} with {len(order.items)} items")
        return result
    
    def create_delivery(self, delivery: Delivery) -> Dict[str, Any]:
        """Create a Delivery node with relationships to Order and Customer"""
        properties = delivery.model_dump()
        result = self.db.create_node("Delivery", properties)
        
        # Link to order
        self.db.create_relationship(
            "Order", delivery.order_id,
            "Delivery", delivery.id,
            RelationshipType.FULFILLED_BY,
            {"assigned_date": datetime.now().isoformat()}
        )
        
        # Get customer from order and link delivery to customer
        order = self.db.get_node("Order", delivery.order_id)
        if order:
            self.db.create_relationship(
                "Delivery", delivery.id,
                "Customer", order.get("customer_id"),
                RelationshipType.DELIVERS_TO,
                {"delivery_address": delivery.delivery_address}
            )
        
        logger.info(f"Created delivery: {delivery.id}")
        return result
    
    def create_invoice(self, invoice: Invoice) -> Dict[str, Any]:
        """Create an Invoice node with relationships to Order and Customer"""
        properties = invoice.model_dump()
        result = self.db.create_node("Invoice", properties)
        
        # Link to order
        self.db.create_relationship(
            "Order", invoice.order_id,
            "Invoice", invoice.id,
            RelationshipType.BILLED_IN,
            {"billing_date": invoice.issue_date.isoformat(), "amount": invoice.total_amount}
        )
        
        # Link to customer
        self.db.create_relationship(
            "Invoice", invoice.id,
            "Customer", invoice.customer_id,
            RelationshipType.BELONGS_TO,
            {"created_date": invoice.issue_date.isoformat()}
        )
        
        logger.info(f"Created invoice: {invoice.id}")
        return result
    
    def create_payment(self, payment: Payment) -> Dict[str, Any]:
        """Create a Payment node with relationships to Invoice and Customer"""
        properties = payment.model_dump()
        result = self.db.create_node("Payment", properties)
        
        # Link to invoice
        self.db.create_relationship(
            "Invoice", payment.invoice_id,
            "Payment", payment.id,
            RelationshipType.PAID_BY,
            {
                "payment_date": payment.payment_date.isoformat(),
                "amount": payment.amount,
                "method": payment.payment_method
            }
        )
        
        # Link to customer
        self.db.create_relationship(
            "Payment", payment.id,
            "Customer", payment.customer_id,
            RelationshipType.BELONGS_TO,
            {"created_date": payment.payment_date.isoformat()}
        )
        
        # Update invoice status if payment is completed
        if payment.status.value == "completed":
            self.db.update_node("Invoice", payment.invoice_id, {"status": "paid"})
        
        logger.info(f"Created payment: {payment.id}")
        return result
    
    # ============== Bulk Operations ==============
    
    def bulk_create_customers(self, customers: List[Customer]) -> List[Dict[str, Any]]:
        """Create multiple customers"""
        results = []
        for customer in customers:
            try:
                result = self.create_customer(customer)
                results.append({"success": True, "data": result, "id": customer.id})
            except Exception as e:
                logger.error(f"Failed to create customer {customer.id}: {e}")
                results.append({"success": False, "error": str(e), "id": customer.id})
        return results
    
    def bulk_create_products(self, products: List[Product]) -> List[Dict[str, Any]]:
        """Create multiple products"""
        results = []
        for product in products:
            try:
                result = self.create_product(product)
                results.append({"success": True, "data": result, "id": product.id})
            except Exception as e:
                logger.error(f"Failed to create product {product.id}: {e}")
                results.append({"success": False, "error": str(e), "id": product.id})
        return results
    
    def bulk_create_orders(self, orders: List[Order]) -> List[Dict[str, Any]]:
        """Create multiple orders with their relationships"""
        results = []
        for order in orders:
            try:
                result = self.create_order(order)
                results.append({"success": True, "data": result, "id": order.id})
            except Exception as e:
                logger.error(f"Failed to create order {order.id}: {e}")
                results.append({"success": False, "error": str(e), "id": order.id})
        return results
    
    def bulk_create_deliveries(self, deliveries: List[Delivery]) -> List[Dict[str, Any]]:
        """Create multiple deliveries"""
        results = []
        for delivery in deliveries:
            try:
                result = self.create_delivery(delivery)
                results.append({"success": True, "data": result, "id": delivery.id})
            except Exception as e:
                logger.error(f"Failed to create delivery {delivery.id}: {e}")
                results.append({"success": False, "error": str(e), "id": delivery.id})
        return results
    
    def bulk_create_invoices(self, invoices: List[Invoice]) -> List[Dict[str, Any]]:
        """Create multiple invoices"""
        results = []
        for invoice in invoices:
            try:
                result = self.create_invoice(invoice)
                results.append({"success": True, "data": result, "id": invoice.id})
            except Exception as e:
                logger.error(f"Failed to create invoice {invoice.id}: {e}")
                results.append({"success": False, "error": str(e), "id": invoice.id})
        return results
    
    def bulk_create_payments(self, payments: List[Payment]) -> List[Dict[str, Any]]:
        """Create multiple payments"""
        results = []
        for payment in payments:
            try:
                result = self.create_payment(payment)
                results.append({"success": True, "data": result, "id": payment.id})
            except Exception as e:
                logger.error(f"Failed to create payment {payment.id}: {e}")
                results.append({"success": False, "error": str(e), "id": payment.id})
        return results
    
    # ============== Data Import from Dict ==============
    
    def import_from_dict(self, data: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
        """Import data from dictionary format"""
        results = {
            "customers": [],
            "products": [],
            "orders": [],
            "deliveries": [],
            "invoices": [],
            "payments": []
        }
        
        # Import in dependency order: customers, products -> orders -> deliveries, invoices -> payments
        if "customers" in data:
            customers = [Customer(**c) for c in data["customers"]]
            results["customers"] = self.bulk_create_customers(customers)
        
        if "products" in data:
            products = [Product(**p) for p in data["products"]]
            results["products"] = self.bulk_create_products(products)
        
        if "orders" in data:
            orders = []
            for o in data["orders"]:
                items = [OrderItem(**item) for item in o.pop("items", [])]
                orders.append(Order(**o, items=items))
            results["orders"] = self.bulk_create_orders(orders)
        
        if "deliveries" in data:
            deliveries = [Delivery(**d) for d in data["deliveries"]]
            results["deliveries"] = self.bulk_create_deliveries(deliveries)
        
        if "invoices" in data:
            invoices = [Invoice(**i) for i in data["invoices"]]
            results["invoices"] = self.bulk_create_invoices(invoices)
        
        if "payments" in data:
            payments = [Payment(**p) for p in data["payments"]]
            results["payments"] = self.bulk_create_payments(payments)
        
        # Calculate summary
        summary = {}
        for entity_type, entity_results in results.items():
            successful = sum(1 for r in entity_results if r.get("success"))
            failed = len(entity_results) - successful
            summary[entity_type] = {"successful": successful, "failed": failed}
        
        return {"results": results, "summary": summary}