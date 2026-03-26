from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
import logging

from ..database.neo4j_client import Neo4jClient

logger = logging.getLogger(__name__)


class QueryEngine:
    """Engine for executing graph queries and traversals"""
    
    def __init__(self, db_client: Neo4jClient = None):
        self.db = db_client or Neo4jClient()
    
    # ============== Basic Queries ==============
    
    def get_customer_orders(self, customer_id: str, status: str = None) -> List[Dict[str, Any]]:
        """Get all orders for a customer"""
        if status:
            query = """
            MATCH (c:Customer {id: $customer_id})<-[:PLACED_BY]-(o:Order {status: $status})
            RETURN o
            ORDER BY o.order_date DESC
            """
            params = {"customer_id": customer_id, "status": status}
        else:
            query = """
            MATCH (c:Customer {id: $customer_id})<-[:PLACED_BY]-(o:Order)
            RETURN o
            ORDER BY o.order_date DESC
            """
            params = {"customer_id": customer_id}
        
        result = self.db.execute_query(query, params)
        return [r["o"] for r in result]
    
    def get_order_details(self, order_id: str) -> Dict[str, Any]:
        """Get complete order details including customer, products, delivery, invoice"""
        query = """
        MATCH (o:Order {id: $order_id})
        OPTIONAL MATCH (o)-[:PLACED_BY]->(c:Customer)
        OPTIONAL MATCH (o)-[:CONTAINS]->(p:Product)
        OPTIONAL MATCH (o)-[:FULFILLED_BY]->(d:Delivery)
        OPTIONAL MATCH (o)-[:BILLED_IN]->(i:Invoice)
        OPTIONAL MATCH (i)-[:PAID_BY]->(pay:Payment)
        RETURN o, c, 
               collect(DISTINCT p) as products,
               d, i, 
               collect(DISTINCT pay) as payments
        """
        result = self.db.execute_query(query, {"order_id": order_id})
        if not result:
            return None
        
        data = result[0]
        return {
            "order": data["o"],
            "customer": data["c"],
            "products": data["products"],
            "delivery": data["d"],
            "invoice": data["i"],
            "payments": data["payments"]
        }
    
    def get_customer_financial_summary(self, customer_id: str) -> Dict[str, Any]:
        """Get financial summary for a customer"""
        query = """
        MATCH (c:Customer {id: $customer_id})
        OPTIONAL MATCH (c)<-[:PLACED_BY]-(o:Order)
        OPTIONAL MATCH (c)<-[:BELONGS_TO]-(i:Invoice)
        OPTIONAL MATCH (c)<-[:BELONGS_TO]-(p:Payment)
        RETURN 
            count(DISTINCT o) as total_orders,
            sum(DISTINCT o.total_amount) as total_order_value,
            count(DISTINCT i) as total_invoices,
            sum(DISTINCT i.total_amount) as total_invoiced,
            count(DISTINCT p) as total_payments,
            sum(DISTINCT p.amount) as total_paid
        """
        result = self.db.execute_query(query, {"customer_id": customer_id})
        return result[0] if result else {}
    
    # ============== Path Traversal Queries ==============
    
    def trace_order_lifecycle(self, order_id: str) -> Dict[str, Any]:
        """Trace the complete lifecycle of an order through delivery, invoice, payment"""
        query = """
        MATCH path = (o:Order {id: $order_id})-[:PLACED_BY]->(c:Customer)
        OPTIONAL MATCH delivery_path = (o)-[:FULFILLED_BY]->(d:Delivery)
        OPTIONAL MATCH invoice_path = (o)-[:BILLED_IN]->(i:Invoice)
        OPTIONAL MATCH payment_path = (i)-[:PAID_BY]->(p:Payment)
        RETURN o, c, d, i, p,
               [node in nodes(path) | {id: node.id, labels: labels(node)}] as customer_path,
               [node in nodes(delivery_path) | node] as delivery_nodes,
               [node in nodes(invoice_path) | node] as invoice_nodes,
               [node in nodes(payment_path) | node] as payment_nodes
        """
        result = self.db.execute_query(query, {"order_id": order_id})
        if not result:
            return None
        
        data = result[0]
        return {
            "order": data["o"],
            "customer": data["c"],
            "delivery": data["d"],
            "invoice": data["i"],
            "payment": data["p"],
            "lifecycle_stages": [
                {"stage": "order", "data": data["o"], "status": data["o"].get("status")},
                {"stage": "delivery", "data": data["d"], "status": data["d"].get("status") if data["d"] else None},
                {"stage": "invoice", "data": data["i"], "status": data["i"].get("status") if data["i"] else None},
                {"stage": "payment", "data": data["p"], "status": data["p"].get("status") if data["p"] else None}
            ]
        }
    
    def find_unpaid_invoices(self, days_overdue: int = 30) -> List[Dict[str, Any]]:
        """Find invoices that are overdue"""
        cutoff_date = (datetime.now() - timedelta(days=days_overdue)).isoformat()
        
        query = """
        MATCH (i:Invoice)
        WHERE i.status IN ['sent', 'overdue']
        AND i.due_date < $cutoff_date
        OPTIONAL MATCH (i)-[:BILLED_IN]-(o:Order)
        OPTIONAL MATCH (i)-[:BELONGS_TO]->(c:Customer)
        OPTIONAL MATCH (i)-[:PAID_BY]->(p:Payment)
        WITH i, o, c, sum(COALESCE(p.amount, 0)) as paid_amount
        WHERE i.total_amount > paid_amount
        RETURN i, o, c, (i.total_amount - paid_amount) as balance_due
        ORDER BY i.due_date ASC
        """
        result = self.db.execute_query(query, {"cutoff_date": cutoff_date})
        return [{
            "invoice": r["i"],
            "order": r["o"],
            "customer": r["c"],
            "balance_due": r["balance_due"]
        } for r in result]
    
    def find_orders_by_delivery_status(self, status: str) -> List[Dict[str, Any]]:
        """Find orders filtered by delivery status"""
        query = """
        MATCH (o:Order)-[:FULFILLED_BY]->(d:Delivery {status: $status})
        OPTIONAL MATCH (o)-[:PLACED_BY]->(c:Customer)
        RETURN o, d, c
        ORDER BY d.scheduled_date DESC
        """
        result = self.db.execute_query(query, {"status": status})
        return [{"order": r["o"], "delivery": r["d"], "customer": r["c"]} for r in result]
    
    def get_payment_history(self, customer_id: str = None, 
                           start_date: str = None, 
                           end_date: str = None) -> List[Dict[str, Any]]:
        """Get payment history with optional filters"""
        conditions = []
        params = {}
        
        if customer_id:
            conditions.append("(c:Customer {id: $customer_id})<-[:BELONGS_TO]-(p)")
            params["customer_id"] = customer_id
        else:
            conditions.append("(p:Payment)")
        
        if start_date:
            conditions.append("p.payment_date >= $start_date")
            params["start_date"] = start_date
        
        if end_date:
            conditions.append("p.payment_date <= $end_date")
            params["end_date"] = end_date
        
        where_clause = " AND ".join(conditions[1:]) if len(conditions) > 1 else ""
        
        if customer_id:
            match_clause = f"MATCH {conditions[0]}"
            if where_clause:
                match_clause += f" WHERE {where_clause}"
            match_clause += "\nOPTIONAL MATCH (p)-[:PAID_BY]-(i:Invoice)"
        else:
            match_clause = f"MATCH {conditions[0]}"
            if where_clause:
                match_clause += f" WHERE {where_clause}"
            match_clause += "\nOPTIONAL MATCH (p)-[:BELONGS_TO]->(c:Customer)"
            match_clause += "\nOPTIONAL MATCH (p)-[:PAID_BY]-(i:Invoice)"
        
        query = f"""
        {match_clause}
        RETURN p, c, i
        ORDER BY p.payment_date DESC
        """
        
        result = self.db.execute_query(query, params)
        return [{"payment": r["p"], "customer": r["c"], "invoice": r["i"]} for r in result]
    
    # ============== Analytics Queries ==============
    
    def get_revenue_by_period(self, period: str = "month") -> List[Dict[str, Any]]:
        """Get revenue aggregated by time period"""
        if period == "month":
            date_format = "{year: datetime(p.payment_date).year, month: datetime(p.payment_date).month}"
        elif period == "quarter":
            date_format = "{year: datetime(p.payment_date).year, quarter: ((datetime(p.payment_date).month-1)/3)+1}"
        elif period == "year":
            date_format = "{year: datetime(p.payment_date).year}"
        else:
            date_format = "{year: datetime(p.payment_date).year, month: datetime(p.payment_date).month}"
        
        query = f"""
        MATCH (p:Payment {{status: 'completed'}})
        WITH {date_format} as period, sum(p.amount) as revenue, count(p) as payment_count
        RETURN period, revenue, payment_count
        ORDER BY period.year DESC, period.month DESC
        """
        result = self.db.execute_query(query)
        return result
    
    def get_top_customers(self, limit: int = 10, metric: str = "revenue") -> List[Dict[str, Any]]:
        """Get top customers by revenue or order count"""
        if metric == "revenue":
            query = """
            MATCH (c:Customer)<-[:BELONGS_TO]-(p:Payment {status: 'completed'})
            WITH c, sum(p.amount) as total_revenue, count(p) as payment_count
            RETURN c, total_revenue, payment_count
            ORDER BY total_revenue DESC
            LIMIT $limit
            """
        else:  # order count
            query = """
            MATCH (c:Customer)<-[:PLACED_BY]-(o:Order)
            WITH c, count(o) as order_count, sum(o.total_amount) as total_order_value
            RETURN c, order_count, total_order_value
            ORDER BY order_count DESC
            LIMIT $limit
            """
        
        result = self.db.execute_query(query, {"limit": limit})
        return [{
            "customer": r["c"],
            "total_revenue" if metric == "revenue" else "order_count": r.get("total_revenue") or r.get("order_count"),
            "secondary_metric": r.get("payment_count") or r.get("total_order_value")
        } for r in result]
    
    def get_delivery_performance(self) -> Dict[str, Any]:
        """Analyze delivery performance metrics"""
        query = """
        MATCH (d:Delivery)
        WITH 
            count(d) as total_deliveries,
            sum(CASE WHEN d.status = 'delivered' THEN 1 ELSE 0 END) as delivered_count,
            sum(CASE WHEN d.status = 'failed' THEN 1 ELSE 0 END) as failed_count,
            sum(CASE WHEN d.status = 'in_transit' THEN 1 ELSE 0 END) as in_transit_count
        RETURN 
            total_deliveries,
            delivered_count,
            failed_count,
            in_transit_count,
            CASE WHEN total_deliveries > 0 
                 THEN (delivered_count * 100.0 / total_deliveries) 
                 ELSE 0 
            END as success_rate
        """
        result = self.db.execute_query(query)
        return result[0] if result else {}
    
    # ============== Search Queries ==============
    
    def search_across_entities(self, search_term: str) -> Dict[str, List[Dict[str, Any]]]:
        """Search across all entity types"""
        results = {}
        
        # Search customers
        customer_query = """
        MATCH (c:Customer)
        WHERE c.name CONTAINS $term OR c.email CONTAINS $term OR c.id CONTAINS $term
        RETURN c LIMIT 20
        """
        customer_result = self.db.execute_query(customer_query, {"term": search_term})
        results["customers"] = [r["c"] for r in customer_result]
        
        # Search orders
        order_query = """
        MATCH (o:Order)
        WHERE o.id CONTAINS $term OR o.notes CONTAINS $term
        RETURN o LIMIT 20
        """
        order_result = self.db.execute_query(order_query, {"term": search_term})
        results["orders"] = [r["o"] for r in order_result]
        
        # Search invoices
        invoice_query = """
        MATCH (i:Invoice)
        WHERE i.id CONTAINS $term OR i.invoice_number CONTAINS $term
        RETURN i LIMIT 20
        """
        invoice_result = self.db.execute_query(invoice_query, {"term": search_term})
        results["invoices"] = [r["i"] for r in invoice_result]
        
        return results
    
    # ============== Custom Cypher Execution ==============
    
    def execute_custom_query(self, cypher_query: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """Execute a custom Cypher query (for advanced users)"""
        try:
            return self.db.execute_query(cypher_query, parameters or {})
        except Exception as e:
            logger.error(f"Custom query execution failed: {e}")
            raise