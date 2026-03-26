from fastapi import APIRouter, HTTPException, Query, Body
from typing import Optional, Dict, Any, List
from pydantic import BaseModel

from ..services.query_engine import QueryEngine
from ..services.nlp_processor import NLPProcessor
from ..database.neo4j_client import Neo4jClient

router = APIRouter(prefix="/query", tags=["Query & Analytics"])

db_client = Neo4jClient()
query_engine = QueryEngine(db_client)
nlp_processor = NLPProcessor(db_client)


# ============== Natural Language Query ==============

class NLQueryRequest(BaseModel):
    question: str
    
    class Config:
        json_schema_extra = {
            "example": {"question": "Show me all unpaid invoices"}
        }


@router.post("/natural-language")
async def natural_language_query(request: NLQueryRequest):
    """
    Process a natural language query about business data.
    
    Examples:
    - "Show orders for customer CUST001"
    - "What is the status of order ORD123?"
    - "Find all unpaid invoices"
    - "Who are the top customers by revenue?"
    - "Show deliveries that are in transit"
    """
    result = nlp_processor.process_query(request.question)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result.get("error", "Query processing failed"))
    return result


@router.get("/suggestions")
async def get_query_suggestions():
    """Get example queries users can ask"""
    suggestions = nlp_processor.get_query_suggestions()
    return {"suggestions": suggestions}


# ============== Custom Cypher Execution ==============

class CypherRequest(BaseModel):
    query: str
    parameters: Optional[Dict[str, Any]] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "query": "MATCH (c:Customer)-[:PLACED_BY]-(o:Order) RETURN c.name, count(o) as order_count ORDER BY order_count DESC LIMIT 10",
                "parameters": {}
            }
        }


@router.post("/cypher")
async def execute_cypher(request: CypherRequest):
    """Execute a raw Cypher query (for advanced users)"""
    try:
        results = query_engine.execute_custom_query(request.query, request.parameters)
        return {
            "query": request.query,
            "results": results,
            "result_count": len(results)
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Query execution failed: {str(e)}")


# ============== Business Intelligence Queries ==============

@router.get("/order/{order_id}/lifecycle")
async def get_order_lifecycle(order_id: str):
    """
    Trace the complete lifecycle of an order.
    Shows: Order -> Customer, Delivery, Invoice, Payment
    """
    result = query_engine.trace_order_lifecycle(order_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"Order {order_id} not found")
    return result


@router.get("/order/{order_id}/details")
async def get_order_full_details(order_id: str):
    """Get comprehensive order details with all relationships"""
    result = query_engine.get_order_details(order_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"Order {order_id} not found")
    return result


@router.get("/customer/{customer_id}/orders")
async def get_customer_orders(
    customer_id: str,
    status: Optional[str] = None
):
    """Get all orders for a customer with optional status filter"""
    orders = query_engine.get_customer_orders(customer_id, status)
    return {"customer_id": customer_id, "orders": orders, "count": len(orders)}


@router.get("/customer/{customer_id}/financial-summary")
async def get_customer_financial_summary(customer_id: str):
    """Get a customer's complete financial summary"""
    result = query_engine.get_customer_financial_summary(customer_id)
    return {"customer_id": customer_id, "summary": result}


@router.get("/customer/{customer_id}/payment-history")
async def get_customer_payment_history(
    customer_id: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
):
    """Get payment history for a customer"""
    history = query_engine.get_payment_history(
        customer_id=customer_id,
        start_date=start_date,
        end_date=end_date
    )
    return {"customer_id": customer_id, "payments": history, "count": len(history)}


@router.get("/invoices/unpaid")
async def get_unpaid_invoices(days_overdue: int = Query(default=0)):
    """Get all unpaid/overdue invoices"""
    invoices = query_engine.find_unpaid_invoices(days_overdue)
    return {"invoices": invoices, "count": len(invoices)}


@router.get("/deliveries/by-status/{status}")
async def get_deliveries_by_status(status: str):
    """
    Get all orders/deliveries by delivery status.
    Status options: scheduled, in_transit, out_for_delivery, delivered, failed
    """
    results = query_engine.find_orders_by_delivery_status(status)
    return {"status": status, "deliveries": results, "count": len(results)}


# ============== Analytics Endpoints ==============

@router.get("/analytics/revenue")
async def get_revenue_analytics(period: str = Query(default="month", enum=["month", "quarter", "year"])):
    """Get revenue aggregated by time period"""
    revenue = query_engine.get_revenue_by_period(period)
    return {"period": period, "revenue_data": revenue}


@router.get("/analytics/top-customers")
async def get_top_customers(
    limit: int = Query(default=10, le=100),
    metric: str = Query(default="revenue", enum=["revenue", "order_count"])
):
    """Get top customers by revenue or order count"""
    customers = query_engine.get_top_customers(limit, metric)
    return {"metric": metric, "top_customers": customers}


@router.get("/analytics/delivery-performance")
async def get_delivery_performance():
    """Get delivery performance metrics"""
    performance = query_engine.get_delivery_performance()
    return {"performance": performance}


@router.get("/analytics/payment-summary")
async def get_payment_summary(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
):
    """Get payment history with optional date range"""
    payments = query_engine.get_payment_history(start_date=start_date, end_date=end_date)
    return {"payments": payments, "count": len(payments)}


# ============== Search ==============

@router.get("/search")
async def search(
    q: str = Query(..., min_length=1, description="Search term"),
    entity_type: Optional[str] = Query(default=None, enum=["Customer", "Order", "Invoice", "Product"])
):
    """
    Search across all entity types or a specific type.
    Returns matching entities and their connections.
    """
    if entity_type:
        nodes = db_client.search_nodes(entity_type, limit=50)
        filtered = [n for n in nodes if any(
            q.lower() in str(v).lower() for v in n.values()
        )]
        return {"query": q, "entity_type": entity_type, "results": filtered}
    else:
        results = query_engine.search_across_entities(q)
        return {"query": q, "results": results}


# ============== Graph Statistics ==============

@router.get("/graph/stats")
async def get_graph_stats():
    """Get statistics about the entire graph"""
    stats = db_client.get_graph_stats()
    return {"statistics": stats}