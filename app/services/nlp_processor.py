"""
NLP Processor with guardrails.
Translates natural-language questions into Cypher queries, executes them,
and returns natural-language answers backed by real data.
Unrelated prompts are rejected with a helpful message.
"""
import os, re, json, logging
from typing import Dict, Any, List, Tuple, Optional

from ..database.neo4j_client import Neo4jClient

log = logging.getLogger(__name__)

# ── Domain keywords that indicate a valid business query ──────────────────
DOMAIN_KEYWORDS = {
    "order", "orders", "sales order", "purchase order", "so", "po",
    "delivery", "deliveries", "shipment", "shipments", "dispatch",
    "invoice", "invoices", "billing", "bill", "billing document",
    "payment", "payments", "journal", "journal entry",
    "customer", "customers", "client", "clients",
    "product", "products", "material", "materials", "sku",
    "plant", "plants", "warehouse",
    "address", "addresses",
    "flow", "lifecycle", "trace", "track",
    "unpaid", "overdue", "outstanding", "pending",
    "revenue", "amount", "total", "sum", "count",
    "status", "delivered", "shipped", "confirmed", "cancelled",
    "broken", "incomplete", "missing",
    "top", "highest", "most", "least", "best",
    "history", "summary", "report",
}

REJECTION_PHRASES = [
    "write a poem", "tell me a joke", "what is the capital",
    "who is the president", "weather", "recipe", "translate",
    "write code", "explain quantum", "what is love",
    "news", "sports", "stock price",
]

SYSTEM_CONTEXT = """You are a data analyst for a business graph database.
The graph contains these node labels:
  Customer, Order, OrderItem, Product, Plant, Address, Delivery, Invoice, Payment

Key relationships (direction →):
  (Order)-[:PLACED_BY]->(Customer)
  (Order)-[:HAS_ITEM]->(OrderItem)-[:REFERS_TO_MATERIAL]->(Product)
  (Order)-[:FULFILLED_BY_PLANT]->(Plant)
  (Order)-[:SHIPS_TO]->(Address)
  (Order)-[:BILLED_TO]->(Address)
  (Order)-[:HAS_DELIVERY]->(Delivery)
  (Order)-[:BILLED_IN]->(Invoice)
  (Delivery)-[:DELIVERS_TO]->(Customer)
  (Delivery)-[:DISPATCHED_FROM]->(Plant)
  (Delivery)-[:DELIVERY_ADDRESS]->(Address)
  (Invoice)-[:INVOICED_TO]->(Customer)
  (Invoice)-[:BASED_ON_DELIVERY]->(Delivery)
  (Invoice)-[:SETTLED_BY]->(Payment)
  (Invoice)-[:BILLING_ADDRESS]->(Address)
  (Payment)-[:PAID_BY_CUSTOMER]->(Customer)
  (Customer)-[:HAS_ADDRESS]->(Address)
  (Product)-[:PRODUCED_AT]->(Plant)
  (Plant)-[:LOCATED_AT]->(Address)

Important data notes:
- ORD002 was delivered (DEL002) but has NO invoice → "delivered but not billed"
- ORD004 has an invoice (INV003) but NO delivery → "billed without delivery"
- INV006 is overdue and has no payment
- INV003, INV008 are sent but unpaid

You ONLY answer questions about this business dataset.
For unrelated questions respond: {"reject": true, "message": "This system is designed to answer questions related to the provided business dataset only."}

When answering, return JSON:
{
  "cypher": "<cypher query>",
  "params": {},
  "answer_template": "<template using {result_count} and {results_summary}>"
}
Do NOT include markdown fences. Return raw JSON only."""


class NLPProcessor:
    def __init__(self, db_client: Neo4jClient = None):
        self.db = db_client or Neo4jClient()
        self.openai_key = os.getenv("OPENAI_API_KEY", "")
        self._patterns = self._build_patterns()

    # ── Guardrail ─────────────────────────────────────────────────────────

    def _is_domain_query(self, text: str) -> bool:
        low = text.lower()
        for phrase in REJECTION_PHRASES:
            if phrase in low:
                return False
        words = re.findall(r"\w+", low)
        return any(w in DOMAIN_KEYWORDS for w in words)

    # ── Pattern-based fast path ───────────────────────────────────────────

    def _build_patterns(self):
        return [
            # (a) products with most billing documents
            {
                "patterns": [
                    r"(?:which|what)\s+(?:products?|materials?)\s+(?:are\s+)?associated\s+with\s+(?:the\s+)?(?:highest|most)\s+(?:number\s+of\s+)?billing",
                    r"(?:products?|materials?)\s+(?:with\s+)?(?:most|highest)\s+(?:billing|invoices?)",
                    r"(?:top|most)\s+billed\s+(?:products?|materials?)",
                ],
                "cypher": """
                    MATCH (p:Product)<-[:REFERS_TO_MATERIAL]-(oi:OrderItem)<-[:HAS_ITEM]-(o:Order)-[:BILLED_IN]->(i:Invoice)
                    WITH p, count(DISTINCT i) AS billing_count
                    RETURN p.id AS product_id, p.name AS product_name, p.sku AS sku, billing_count
                    ORDER BY billing_count DESC
                    LIMIT 10
                """,
                "params": {},
                "answer_key": "products_billing",
            },
            # (b) trace full flow of a billing document / invoice
            {
                "patterns": [
                    r"trace\s+(?:the\s+)?(?:full\s+)?flow\s+(?:of\s+)?(?:billing\s+document|invoice|billing)\s+([\w-]+)",
                    r"(?:full\s+)?flow\s+(?:for|of)\s+(?:invoice|billing)\s+([\w-]+)",
                    r"(?:show|get|trace)\s+(?:invoice|billing)\s+([\w-]+)\s+(?:flow|lifecycle|journey)",
                ],
                "cypher_template": """
                    MATCH (i:Invoice {{id: $inv_id}})
                    OPTIONAL MATCH (o:Order)-[:BILLED_IN]->(i)
                    OPTIONAL MATCH (o)-[:PLACED_BY]->(c:Customer)
                    OPTIONAL MATCH (i)-[:BASED_ON_DELIVERY]->(d:Delivery)
                    OPTIONAL MATCH (i)-[:SETTLED_BY]->(p:Payment)
                    OPTIONAL MATCH (o)-[:HAS_ITEM]->(oi:OrderItem)-[:REFERS_TO_MATERIAL]->(prod:Product)
                    RETURN i, o, c, d, p,
                           collect(DISTINCT {{name: prod.name, qty: oi.quantity, price: oi.unit_price}}) AS line_items
                """,
                "group": "invoice_trace",
            },
            # (c) broken / incomplete flows
            {
                "patterns": [
                    r"(?:broken|incomplete|missing)\s+(?:flows?|orders?)",
                    r"(?:orders?\s+)?(?:delivered|delivery)\s+(?:but\s+)?not\s+billed",
                    r"(?:orders?\s+)?billed\s+(?:without|but\s+no)\s+(?:delivery|delivered)",
                    r"(?:sales\s+orders?\s+)?(?:that\s+have\s+)?(?:broken|incomplete|missing)\s+(?:flows?|billing|delivery)",
                ],
                "cypher": """
                    // Delivered but not billed
                    MATCH (o:Order)-[:HAS_DELIVERY]->(d:Delivery)
                    WHERE NOT (o)-[:BILLED_IN]->(:Invoice)
                    WITH o, d, 'delivered_not_billed' AS issue_type, 'Delivered but not billed' AS issue_label
                    RETURN o.id AS order_id, o.status AS order_status, o.total_amount AS amount,
                           d.id AS delivery_id, d.status AS delivery_status,
                           null AS invoice_id, issue_type, issue_label
                    UNION ALL
                    // Billed but no delivery
                    MATCH (o:Order)-[:BILLED_IN]->(i:Invoice)
                    WHERE NOT (o)-[:HAS_DELIVERY]->(:Delivery)
                    RETURN o.id AS order_id, o.status AS order_status, o.total_amount AS amount,
                           null AS delivery_id, null AS delivery_status,
                           i.id AS invoice_id, 'billed_no_delivery' AS issue_type, 'Billed without delivery' AS issue_label
                """,
                "params": {},
                "answer_key": "broken_flows",
            },
            # Customer orders
            {
                "patterns": [
                    r"(?:orders?|purchases?)\s+(?:for|by|from|of)\s+(?:customer\s+)?(cust\w+|\w+\s+\w+)",
                    r"(cust\w+)(?:'s)?\s+orders?",
                    r"(?:show|list|get)\s+(?:all\s+)?orders?\s+(?:for\s+)?customer\s+(cust\w+|\w+)",
                ],
                "cypher_template": """
                    MATCH (c:Customer)-[:HAS_ADDRESS]-(a:Address)
                    WHERE c.id = $cust_ref OR toLower(c.name) CONTAINS toLower($cust_ref)
                    WITH c LIMIT 1
                    MATCH (o:Order)-[:PLACED_BY]->(c)
                    OPTIONAL MATCH (o)-[:HAS_DELIVERY]->(d:Delivery)
                    OPTIONAL MATCH (o)-[:BILLED_IN]->(i:Invoice)
                    OPTIONAL MATCH (i)-[:SETTLED_BY]->(p:Payment)
                    RETURN o.id AS order_id, o.status AS status, o.order_date AS order_date,
                           o.total_amount AS amount, c.name AS customer_name,
                           d.status AS delivery_status, i.invoice_number AS invoice_number,
                           p.status AS payment_status
                    ORDER BY o.order_date DESC
                """,
                "group": "customer_orders",
            },
            # Order lifecycle
            {
                "patterns": [
                    r"(?:trace|track|show|get)\s+(?:lifecycle|flow|journey|status)\s+(?:of\s+|for\s+)?(?:order\s+)?(ord\w+)",
                    r"(ord\w+)(?:'s)?\s+(?:lifecycle|flow|journey|full\s+status)",
                    r"(?:what\s+(?:is|happened)|tell\s+me\s+about)\s+(?:order\s+)?(ord\w+)",
                ],
                "cypher_template": """
                    MATCH (o:Order {{id: $order_id}})
                    OPTIONAL MATCH (o)-[:PLACED_BY]->(c:Customer)
                    OPTIONAL MATCH (o)-[:HAS_DELIVERY]->(d:Delivery)
                    OPTIONAL MATCH (o)-[:BILLED_IN]->(i:Invoice)
                    OPTIONAL MATCH (i)-[:SETTLED_BY]->(p:Payment)
                    RETURN o, c, d, i, p
                """,
                "group": "order_lifecycle",
            },
            # Unpaid / overdue invoices
            {
                "patterns": [
                    r"(?:unpaid|outstanding|overdue)\s+(?:invoices?|bills?)",
                    r"(?:invoices?|bills?)\s+(?:that\s+are\s+)?(?:unpaid|outstanding|overdue|not\s+paid)",
                    r"(?:who|which\s+customers?)\s+(?:owe|owes|has\s+unpaid)",
                ],
                "cypher": """
                    MATCH (i:Invoice)
                    WHERE i.status IN ['sent','overdue']
                    AND NOT (i)-[:SETTLED_BY]->(:Payment {status:'completed'})
                    OPTIONAL MATCH (i)<-[:BILLED_IN]-(o:Order)
                    OPTIONAL MATCH (i)-[:INVOICED_TO]->(c:Customer)
                    RETURN i.id AS invoice_id, i.invoice_number AS invoice_number,
                           i.status AS status, i.due_date AS due_date,
                           i.total_amount AS total_amount, c.name AS customer_name, o.id AS order_id
                    ORDER BY i.due_date ASC
                """,
                "params": {},
                "answer_key": "unpaid_invoices",
            },
            # Revenue / payment totals
            {
                "patterns": [
                    r"(?:total\s+)?revenue|total\s+(?:payments?|sales)",
                    r"how\s+much\s+(?:money|revenue|sales)",
                    r"(?:payment\s+)?summary|financial\s+summary",
                ],
                "cypher": """
                    MATCH (p:Payment {status:'completed'})
                    WITH sum(p.amount) AS total_revenue, count(p) AS payment_count,
                         avg(p.amount) AS avg_payment
                    RETURN total_revenue, payment_count, avg_payment
                """,
                "params": {},
                "answer_key": "revenue_summary",
            },
            # Top customers
            {
                "patterns": [
                    r"(?:top|best|biggest)\s+(?:customers?|clients?|buyers?)",
                    r"(?:customers?\s+)?(?:who\s+)?(?:spent|bought|ordered)\s+(?:the\s+)?most",
                ],
                "cypher": """
                    MATCH (c:Customer)<-[:PAID_BY_CUSTOMER]-(p:Payment {status:'completed'})
                    WITH c, sum(p.amount) AS total_paid, count(p) AS payment_count
                    RETURN c.id AS customer_id, c.name AS customer_name,
                           total_paid, payment_count
                    ORDER BY total_paid DESC
                    LIMIT 10
                """,
                "params": {},
                "answer_key": "top_customers",
            },
            # Delivery status
            {
                "patterns": [
                    r"(?:deliveries?|shipments?)\s+(?:that\s+are\s+|in\s+)(in_transit|in\s+transit|out\s+for\s+delivery|scheduled|delivered|failed)",
                    r"(?:show|list|get)\s+(?:all\s+)?(?:deliveries?|shipments?)\s+(in_transit|in\s+transit|delivered|scheduled|failed)",
                ],
                "cypher_template": """
                    MATCH (d:Delivery)
                    WHERE d.status = $status OR d.status CONTAINS $status
                    OPTIONAL MATCH (o:Order)-[:HAS_DELIVERY]->(d)
                    OPTIONAL MATCH (c:Customer)<-[:DELIVERS_TO]-(d)
                    RETURN d.id AS delivery_id, d.tracking_number AS tracking,
                           d.carrier AS carrier, d.status AS status,
                           d.scheduled_date AS scheduled,
                           o.id AS order_id, c.name AS customer_name
                    ORDER BY d.scheduled_date DESC
                """,
                "group": "delivery_status",
            },
            # Graph statistics
            {
                "patterns": [
                    r"(?:graph\s+)?(?:statistics?|stats?|overview|summary\s+of\s+data)",
                    r"how\s+many\s+(?:nodes?|entities|records?)",
                ],
                "cypher": """
                    MATCH (n) WITH labels(n)[0] AS label, count(*) AS cnt
                    RETURN label, cnt ORDER BY cnt DESC
                """,
                "params": {},
                "answer_key": "graph_stats",
            },
        ]

    # ── Public API ────────────────────────────────────────────────────────

    def process_query(self, question: str) -> Dict[str, Any]:
        """Main entry point: NL question → data-backed answer."""
        if not self._is_domain_query(question):
            return {
                "success": False,
                "rejected": True,
                "answer": "This system is designed to answer questions related to the provided business dataset only.",
                "question": question,
            }

        # 1. Try pattern matching (fast, no LLM cost)
        result = self._match_pattern(question)
        if result:
            return result

        # 2. Fall back to OpenAI if key present
        if self.openai_key and self.openai_key not in ("", "your_openai_api_key_here"):
            return self._openai_query(question)

        # 3. Return graceful fallback
        return {
            "success": False,
            "rejected": False,
            "answer": "I couldn't interpret that query. Try asking about orders, deliveries, invoices, payments, customers, or products.",
            "question": question,
            "suggestions": self.get_suggestions(),
        }

    # ── Pattern matching ──────────────────────────────────────────────────

    def _match_pattern(self, question: str) -> Optional[Dict[str, Any]]:
        low = question.lower().strip()
        for pat_def in self._patterns:
            for pat in pat_def["patterns"]:
                m = re.search(pat, low)
                if m:
                    return self._execute_pattern(pat_def, m, question)
        return None

    def _execute_pattern(self, pat_def, match, question) -> Dict[str, Any]:
        group = pat_def.get("group")
        cypher = pat_def.get("cypher", "")
        params = dict(pat_def.get("params", {}))

        # Patterns that need a captured group to fill template
        if group == "invoice_trace":
            inv_id = (match.group(1) if match.lastindex else "").upper()
            if not inv_id.startswith("INV"):
                inv_id = f"INV{inv_id}"
            cypher = pat_def["cypher_template"].replace("{{id: $inv_id}}", "{id: $inv_id}")
            params = {"inv_id": inv_id}

        elif group == "customer_orders":
            raw = match.group(1).strip() if match.lastindex else ""
            cust_ref = raw.upper() if raw.upper().startswith("CUST") else raw
            cypher = pat_def["cypher_template"]
            params = {"cust_ref": cust_ref}

        elif group == "order_lifecycle":
            raw = match.group(1).strip() if match.lastindex else ""
            order_id = raw.upper() if raw.upper().startswith("ORD") else f"ORD{raw}"
            cypher = pat_def["cypher_template"].replace("{{id: $order_id}}", "{id: $order_id}")
            params = {"order_id": order_id}

        elif group == "delivery_status":
            raw = (match.group(1) if match.lastindex else "in_transit").replace(" ", "_")
            cypher = pat_def["cypher_template"]
            params = {"status": raw}

        try:
            results = self.db.execute_query(cypher, params)
            answer = self._format_answer(pat_def.get("answer_key", group or "generic"), results, question)
            return {
                "success": True,
                "question": question,
                "cypher_query": cypher.strip(),
                "parameters": params,
                "results": results,
                "result_count": len(results),
                "answer": answer,
            }
        except Exception as e:
            log.error(f"Query error: {e}")
            return {"success": False, "question": question, "error": str(e)}

    # ── Natural-language answer builder ──────────────────────────────────

    def _format_answer(self, key: str, results: List[Dict], question: str) -> str:
        if not results:
            return "No matching records were found in the dataset."

        n = len(results)

        if key == "products_billing":
            top = results[0]
            lines = [f"• {r['product_name']} ({r['sku']}): {r['billing_count']} billing document(s)" for r in results[:5]]
            return (f"The product associated with the highest number of billing documents is "
                    f"**{top['product_name']}** ({top['billing_count']} billing docs).\n\n"
                    f"Top {min(n,5)} products:\n" + "\n".join(lines))

        if key == "broken_flows":
            not_billed = [r for r in results if r.get("issue_type") == "delivered_not_billed"]
            no_del = [r for r in results if r.get("issue_type") == "billed_no_delivery"]
            parts = []
            if not_billed:
                parts.append(f"**Delivered but NOT billed ({len(not_billed)}):** " +
                              ", ".join(r["order_id"] for r in not_billed))
            if no_del:
                parts.append(f"**Billed but NO delivery ({len(no_del)}):** " +
                              ", ".join(r["order_id"] for r in no_del))
            return (f"Found {n} orders with broken or incomplete flows.\n\n" + "\n\n".join(parts)) if parts else \
                   f"Found {n} records with incomplete flows."

        if key == "unpaid_invoices":
            lines = [f"• {r['invoice_number']} — {r['customer_name']} — ${r['total_amount']:,.2f} ({r['status']}, due {r['due_date'][:10]})"
                     for r in results]
            return f"There are {n} unpaid/overdue invoice(s):\n" + "\n".join(lines)

        if key == "revenue_summary":
            r = results[0]
            return (f"Total revenue from completed payments: **${r['total_revenue']:,.2f}** "
                    f"across {r['payment_count']} payment(s). "
                    f"Average payment: ${r['avg_payment']:,.2f}.")

        if key == "top_customers":
            lines = [f"{i+1}. {r['customer_name']} — ${r['total_paid']:,.2f} ({r['payment_count']} payment(s))"
                     for i, r in enumerate(results)]
            return f"Top customers by total spend:\n" + "\n".join(lines)

        if key == "graph_stats":
            lines = [f"• {r['label']}: {r['cnt']}" for r in results]
            return "Graph node counts:\n" + "\n".join(lines)

        if key == "order_lifecycle":
            r = results[0]
            o = r.get("o") or {}
            c = r.get("c") or {}
            d = r.get("d") or {}
            i = r.get("i") or {}
            p = r.get("p") or {}
            stages = []
            stages.append(f"**Order {o.get('id')}** — status: {o.get('status')}, amount: ${o.get('total_amount',0):,.2f}")
            if c:
                stages.append(f"→ Customer: {c.get('name')}")
            if d:
                stages.append(f"→ Delivery {d.get('id')}: {d.get('status')} (carrier: {d.get('carrier')})")
            else:
                stages.append("→ Delivery: **None**")
            if i:
                stages.append(f"→ Invoice {i.get('id')}: {i.get('status')}, total ${i.get('total_amount',0):,.2f}")
            else:
                stages.append("→ Invoice: **None**")
            if p:
                stages.append(f"→ Payment {p.get('id')}: {p.get('status')}, ${p.get('amount',0):,.2f}")
            else:
                stages.append("→ Payment: **None**")
            return "\n".join(stages)

        if key == "invoice_trace":
            if not results:
                return "Invoice not found."
            r = results[0]
            i = r.get("i") or {}
            o = r.get("o") or {}
            c = r.get("c") or {}
            d = r.get("d") or {}
            p = r.get("p") or {}
            stages = [
                f"**Invoice {i.get('id')} ({i.get('invoice_number')})** — {i.get('status')} — ${i.get('total_amount',0):,.2f}",
                f"← Sales Order: {o.get('id')} ({o.get('status')})" if o else "← Sales Order: None",
                f"← Customer: {c.get('name')}" if c else "← Customer: None",
                f"← Delivery: {d.get('id')} ({d.get('status')})" if d else "← Delivery: None (billed without delivery)",
                f"→ Payment: {p.get('id')} ({p.get('status')}, ${p.get('amount',0):,.2f})" if p else "→ Payment: None (unpaid)",
            ]
            line_items = r.get("line_items", [])
            if line_items:
                stages.append("\nLine items: " + ", ".join(f"{li['name']} x{li['qty']}" for li in line_items if li.get("name")))
            return "\n".join(stages)

        if key == "customer_orders":
            if not results:
                return "No orders found for that customer."
            cname = results[0].get("customer_name", "Customer")
            lines = [f"• {r['order_id']}: {r['status']} — ${r['amount']:,.2f} | Delivery: {r.get('delivery_status','N/A')} | Invoice: {r.get('invoice_number','N/A')} | Payment: {r.get('payment_status','N/A')}"
                     for r in results]
            return f"{cname} has {n} order(s):\n" + "\n".join(lines)

        if key == "delivery_status":
            lines = [f"• {r['delivery_id']} ({r['carrier']}) — Order {r['order_id']} — Customer: {r.get('customer_name','N/A')}" for r in results]
            return f"Found {n} deliveries:\n" + "\n".join(lines)

        # Generic fallback
        return f"Found {n} result(s) for your query."

    # ── OpenAI fallback ───────────────────────────────────────────────────

    def _openai_query(self, question: str) -> Dict[str, Any]:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=self.openai_key)
            resp = client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": SYSTEM_CONTEXT},
                    {"role": "user", "content": question},
                ],
                temperature=0.0,
            )
            content = resp.choices[0].message.content.strip()
            data = json.loads(content)

            if data.get("reject"):
                return {
                    "success": False, "rejected": True,
                    "answer": data.get("message", "Out of scope."),
                    "question": question,
                }

            cypher = data.get("cypher", "")
            params = data.get("params", {})
            results = self.db.execute_query(cypher, params)

            template = data.get("answer_template", "Found {result_count} result(s).")
            summary = "; ".join(str(r) for r in results[:3])
            answer = template.replace("{result_count}", str(len(results))).replace("{results_summary}", summary)

            return {
                "success": True, "question": question,
                "cypher_query": cypher, "parameters": params,
                "results": results, "result_count": len(results),
                "answer": answer,
            }
        except Exception as e:
            log.error(f"OpenAI error: {e}")
            return {"success": False, "question": question, "error": str(e)}

    def get_suggestions(self) -> List[Dict[str, str]]:
        return [
            {"query": "Which products are associated with the highest number of billing documents?", "category": "Analytics"},
            {"query": "Trace the full flow of billing document INV001", "category": "Lifecycle"},
            {"query": "Show broken or incomplete order flows", "category": "Data Quality"},
            {"query": "Show orders for customer CUST001", "category": "Customer"},
            {"query": "What is the lifecycle of order ORD003?", "category": "Lifecycle"},
            {"query": "Find all unpaid invoices", "category": "Finance"},
            {"query": "What is the total revenue?", "category": "Analytics"},
            {"query": "Who are the top customers?", "category": "Analytics"},
            {"query": "Show deliveries in transit", "category": "Delivery"},
            {"query": "Show graph statistics", "category": "System"},
        ]
