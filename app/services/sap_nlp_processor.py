"""
SAP O2C NLP Processor with guardrails.
Translates natural-language questions into Cypher queries for SAP Order-to-Cash data.
"""
import os, re, json, logging
from typing import Dict, Any, List, Optional

from ..database.neo4j_client import Neo4jClient

log = logging.getLogger(__name__)

# ── Domain keywords for SAP O2C ───────────────────────────────────────────────
DOMAIN_KEYWORDS = {
    "sales order", "sales orders", "so", "order", "orders",
    "delivery", "deliveries", "outbound delivery", "shipment",
    "billing", "billing document", "invoice", "bill", "f2", "s1",
    "journal entry", "accounting document", "gl account", "posting",
    "payment", "clearing", "accounts receivable", "ar",
    "customer", "business partner", "sold to party",
    "product", "material", "sku", "item",
    "plant", "warehouse", "shipping point",
    "schedule line", "delivery item", "billing item",
    "cancellation", "cancelled", "reversal",
    "flow", "lifecycle", "trace", "track", "journey",
    "unpaid", "outstanding", "overdue", "open items",
    "revenue", "amount", "total", "sum", "net amount",
    "status", "delivery status", "billing status", "order status",
    "broken", "incomplete", "missing", "orphan",
    "top", "highest", "most", "least", "best", "biggest",
    "graph", "node", "nodes", "relationship", "relationships", "edge", "edges",
    "find", "show", "list", "get", "what", "which", "who", "how many",
}

REJECTION_PHRASES = [
    "write a poem", "tell me a joke", "what is the capital",
    "who is the president", "weather", "recipe", "translate",
    "write code", "explain quantum", "what is love",
    "news", "sports", "stock price", "bitcoin", "crypto",
    "movie", "song", "music", "game", "play",
]

SYSTEM_CONTEXT = """You are a data analyst for an SAP Order-to-Cash (O2C) graph database.

The graph contains these node labels:
  BusinessPartner, Address, Plant, Product,
  SalesOrder, SalesOrderItem, ScheduleLine,
  Delivery, DeliveryItem,
  BillingDocument, BillingItem, BillingCancellation,
  JournalEntry, Payment

Key relationships (direction →):
  (SalesOrder)-[:PLACED_BY]->(BusinessPartner)
  (SalesOrder)-[:HAS_ITEM]->(SalesOrderItem)
  (SalesOrderItem)-[:REFERS_TO_PRODUCT]->(Product)
  (SalesOrderItem)-[:PRODUCED_AT]->(Plant)
  (SalesOrderItem)-[:HAS_SCHEDULE_LINE]->(ScheduleLine)
  (SalesOrder)-[:FULFILLED_BY]->(Delivery)
  (Delivery)-[:HAS_ITEM]->(DeliveryItem)
  (DeliveryItem)-[:REFERS_TO_PRODUCT]->(Product)
  (DeliveryItem)-[:AT_PLANT]->(Plant)
  (Delivery)-[:BILLED_IN]->(BillingDocument)
  (BillingDocument)-[:HAS_ITEM]->(BillingItem)
  (BillingItem)-[:REFERS_TO_PRODUCT]->(Product)
  (BillingItem)-[:REFERENCES_DELIVERY]->(Delivery)
  (BillingDocument)-[:SOLD_TO]->(BusinessPartner)
  (BillingDocument)-[:HAS_JOURNAL_ENTRY]->(JournalEntry)
  (JournalEntry)-[:SETTLED_BY]->(Payment)
  (BusinessPartner)-[:HAS_ADDRESS]->(Address)
  (Product)-[:AVAILABLE_AT]->(Plant)

Important data notes:
- SalesOrder overallDeliveryStatus: A=Not delivered, B=Partially delivered, C=Completely delivered
- SalesOrder overallOrdReltdBillgStatus: A=Not billed, B=Partially billed, C=Completely billed
- Delivery overallGoodsMovementStatus: A=Not goods movement, B=Partially, C=Completely
- BillingDocument billingDocumentIsCancelled: true/false
- JournalEntry linked to BillingDocument via accountingDocument
- Payment linked to JournalEntry via clearingAccountingDocument

You ONLY answer questions about this SAP O2C dataset.
For unrelated questions respond: {"reject": true, "message": "This system is designed to answer questions related to the provided SAP O2C dataset only."}

When answering, return JSON:
{
  "cypher": "<cypher query>",
  "params": {},
  "answer_template": "<template using {result_count} and {results_summary}>"
}
Do NOT include markdown fences. Return raw JSON only."""


class SAPNLPProcessor:
    """Natural language processor for SAP O2C queries."""

    def __init__(self, db_client: Neo4jClient = None):
        self.db = db_client or Neo4jClient()
        self.openai_key = os.getenv("OPENAI_API_KEY", "")
        self._patterns = self._build_patterns()

    def _is_domain_query(self, text: str) -> bool:
        low = text.lower()
        for phrase in REJECTION_PHRASES:
            if phrase in low:
                return False
        words = set(re.findall(r"\w+", low))
        return any(w in DOMAIN_KEYWORDS for w in words)

    def _build_patterns(self):
        return [
            # (0) Sample nodes / relationships (for quick inspection & performance checks)
            {
                "patterns": [
                    r"(?:show|list|get)\s+(\d+)\s+(?:random\s+)?nodes?",
                    r"(?:show|list|get)\s+(?:a\s+)?sample\s+of\s+(\d+)\s+nodes?",
                ],
                "cypher": """
                    MATCH (n)
                    RETURN labels(n)[0] AS label,
                           coalesce(n.id, elementId(n)) AS id
                    LIMIT $limit
                """,
                "params": {},
                "answer_key": "sample_nodes",
            },
            {
                "patterns": [
                    r"(?:show|list|get)\s+(?:all\s+)?relationship\s+types",
                    r"(?:show|list|get)\s+(?:all\s+)?edge\s+types",
                    r"(?:relationship|edge)\s+type\s+counts?",
                ],
                "cypher": """
                    MATCH ()-[r]->()
                    RETURN type(r) AS rel_type, count(*) AS cnt
                    ORDER BY cnt DESC
                """,
                "params": {},
                "answer_key": "rel_type_counts",
            },
            # (a) Products with most billing documents
            {
                "patterns": [
                    r"(?:which|what)\s+(?:products?|materials?)\s+(?:are\s+)?associated\s+with\s+(?:the\s+)?(?:highest|most)\s+(?:number\s+of\s+)?billing",
                    r"(?:products?|materials?)\s+(?:with\s+)?(?:most|highest)\s+(?:billing|invoices?)",
                    r"(?:top|most)\s+billed\s+(?:products?|materials?)",
                ],
                "cypher": """
                    MATCH (p:Product)<-[:REFERS_TO_PRODUCT]-(bi:BillingItem)<-[:HAS_ITEM]-(bd:BillingDocument)
                    WHERE bd.billingDocumentIsCancelled <> true
                    WITH p, count(DISTINCT bd) AS billing_count
                    RETURN p.id AS product_id, p.productDescription AS product_name, billing_count
                    ORDER BY billing_count DESC
                    LIMIT 10
                """,
                "params": {},
                "answer_key": "products_billing",
            },
            # (b) Trace full flow of billing document
            {
                "patterns": [
                    r"trace\s+(?:the\s+)?(?:full\s+)?flow\s+(?:of\s+)?(?:billing\s+document|invoice|billing)\s+([\w\d]+)",
                    r"(?:full\s+)?flow\s+(?:for|of)\s+(?:invoice|billing)\s+([\w\d]+)",
                    r"(?:show|get|trace)\s+(?:billing|invoice)\s+([\w\d]+)\s+(?:flow|lifecycle|journey)",
                ],
                "group": "billing_trace",
            },
            # (c) Broken / incomplete flows
            {
                "patterns": [
                    r"(?:broken|incomplete|missing)\s+(?:flows?|orders?|deliveries?)",
                    r"(?:orders?\s+)?(?:delivered|delivery)\s+(?:but\s+)?not\s+billed",
                    r"(?:orders?\s+)?billed\s+(?:without|but\s+no)\s+(?:delivery|delivered)",
                    r"(?:sales\s+orders?\s+)?(?:that\s+have\s+)?(?:broken|incomplete|missing)\s+(?:flows?|billing|delivery)",
                    r"(?:show\s+)?(?:orders?|deliveries?)\s+(?:with\s+)?(?:no\s+)?(?:billing|invoice|payment)",
                ],
                "cypher": """
                    // Delivered but not billed
                    MATCH (so:SalesOrder)-[:FULFILLED_BY]->(d:Delivery)
                    WHERE so.overallOrdReltdBillgStatus IN ['A', 'B'] OR NOT (so)-[:FULFILLED_BY]->(:Delivery)-[:BILLED_IN]->(:BillingDocument)
                    WITH so, d, 'delivered_not_billed' AS issue_type
                    RETURN so.id AS sales_order, so.overallDeliveryStatus AS delivery_status,
                           so.totalNetAmount AS amount, d.id AS delivery_id,
                           null AS billing_document, issue_type, 'Delivered but not billed' AS issue_label
                    UNION ALL
                    // Billed but no delivery
                    MATCH (bd:BillingDocument)<-[:BILLED_IN]-(d:Delivery)
                    WHERE NOT (d)<-[:FULFILLED_BY]-(:SalesOrder)
                    WITH bd, d, 'billed_no_delivery' AS issue_type
                    RETURN null AS sales_order, null AS delivery_status,
                           bd.totalNetAmount AS amount, d.id AS delivery_id,
                           bd.id AS billing_document, issue_type, 'Billed without delivery' AS issue_label
                """,
                "params": {},
                "answer_key": "broken_flows",
            },
            # Customer orders
            {
                "patterns": [
                    r"(?:sales\s+)?orders?\s+(?:for|by|from)\s+(?:customer\s+)?(\d+)",
                    r"(\d+)(?:'s)?\s+(?:sales\s+)?orders?",
                    r"(?:show|list|get)\s+(?:all\s+)?(?:sales\s+)?orders?\s+(?:for\s+)?customer\s+(\d+)",
                ],
                "group": "customer_orders",
            },
            # Order lifecycle
            {
                "patterns": [
                    r"(?:trace|track|show|get)\s+(?:lifecycle|flow|journey|status)\s+(?:of\s+|for\s+)?(?:sales\s+order\s+)?(\d+)",
                    r"(\d+)(?:'s)?\s+(?:lifecycle|flow|journey|full\s+status)",
                    r"(?:what\s+(?:is|happened)|tell\s+me\s+about)\s+(?:sales\s+order\s+)?(\d+)",
                ],
                "group": "order_lifecycle",
            },
            # Unpaid / open items
            {
                "patterns": [
                    r"(?:unpaid|outstanding|open)\s+(?:items?|invoices?|billing)",
                    r"(?:invoices?|billing)\s+(?:that\s+are\s+)?(?:unpaid|outstanding|not\s+paid)",
                    r"(?:who|which\s+customers?)\s+(?:owe|has\s+unpaid|has\s+outstanding)",
                ],
                "cypher": """
                    MATCH (je:JournalEntry)
                    WHERE je.clearingDate IS NULL OR je.clearingAccountingDocument IS NULL
                    OPTIONAL MATCH (bd:BillingDocument)-[:HAS_JOURNAL_ENTRY]->(je)
                    OPTIONAL MATCH (bd)-[:SOLD_TO]->(bp:BusinessPartner)
                    RETURN je.id AS journal_entry, je.accountingDocument AS accounting_doc,
                           je.amountInTransactionCurrency AS amount, je.transactionCurrency AS currency,
                           je.postingDate AS posting_date, bp.businessPartnerName AS customer_name,
                           bd.id AS billing_document
                    ORDER BY je.postingDate ASC
                """,
                "params": {},
                "answer_key": "unpaid_items",
            },
            # Revenue totals
            {
                "patterns": [
                    r"(?:total\s+)?revenue|total\s+(?:net\s+)?amount",
                    r"how\s+much\s+(?:revenue|sales)",
                    r"(?:billing|sales)\s+summary",
                ],
                "cypher": """
                    MATCH (bd:BillingDocument)
                    WHERE bd.billingDocumentIsCancelled <> true
                    WITH sum(toFloat(bd.totalNetAmount)) AS total_revenue,
                         count(bd) AS billing_count,
                         avg(toFloat(bd.totalNetAmount)) AS avg_amount
                    RETURN total_revenue, billing_count, avg_amount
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
                    MATCH (bp:BusinessPartner)<-[:SOLD_TO]-(bd:BillingDocument)
                    WHERE bd.billingDocumentIsCancelled <> true
                    WITH bp, sum(toFloat(bd.totalNetAmount)) AS total_billed, count(bd) AS billing_count
                    RETURN bp.id AS customer_id, bp.businessPartnerName AS customer_name,
                           total_billed, billing_count
                    ORDER BY total_billed DESC
                    LIMIT 10
                """,
                "params": {},
                "answer_key": "top_customers",
            },
            # Delivery status
            {
                "patterns": [
                    r"(?:deliveries?|shipments?)\s+(?:that\s+are\s+|in\s+)?(not\s+delivered|partially\s+delivered|completely\s+delivered|cancelled)",
                    r"(?:show|list|get)\s+(?:all\s+)?(?:deliveries?|shipments?)",
                ],
                "group": "delivery_status",
            },
            # Find journal entry for billing document
            {
                "patterns": [
                    r"(\d+)\s*-\s*find\s+(?:the\s+)?(?:journal\s+entry|accounting\s+document)\s+(?:number\s+)?(?:linked\s+to|associated\s+with)\s+this\??",
                    r"(?:find|get|show)\s+(?:journal\s+entry|accounting\s+document)\s+(?:for|linked\s+to|of)\s+(?:billing\s+document|invoice)\s+([\w\d]+)",
                    r"([\w\d]+)\s+(?:journal\s+entry|accounting\s+document)",
                ],
                "group": "journal_for_billing",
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

    def process_query(self, question: str) -> Dict[str, Any]:
        if not self._is_domain_query(question):
            return {
                "success": False,
                "rejected": True,
                "answer": "This system is designed to answer questions related to the provided SAP O2C dataset only.",
                "question": question,
            }

        result = self._match_pattern(question)
        if result:
            return result

        if self.openai_key and self.openai_key not in ("", "your_openai_api_key_here"):
            return self._openai_query(question)

        return {
            "success": False,
            "rejected": False,
            "answer": "I couldn't interpret that query. Try asking about sales orders, deliveries, billing documents, or customers.",
            "question": question,
            "suggestions": self.get_suggestions(),
        }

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
        intent = pat_def.get("answer_key") or group or "generic"
        if pat_def.get("answer_key") == "sample_nodes":
            params["limit"] = min(int(match.group(1)), 500)

        if group == "billing_trace":
            bd_id = match.group(1).strip() if match.lastindex else ""
            cypher = """
                MATCH (bd:BillingDocument {id: $bd_id})
                OPTIONAL MATCH (bd)<-[:BILLED_IN]-(d:Delivery)
                OPTIONAL MATCH (d)<-[:FULFILLED_BY]-(so:SalesOrder)
                OPTIONAL MATCH (so)-[:PLACED_BY]->(bp:BusinessPartner)
                OPTIONAL MATCH (bd)-[:HAS_ITEM]->(bi:BillingItem)
                OPTIONAL MATCH (bi)-[:REFERS_TO_PRODUCT]->(p:Product)
                OPTIONAL MATCH (bd)-[:HAS_JOURNAL_ENTRY]->(je:JournalEntry)
                OPTIONAL MATCH (je)-[:SETTLED_BY]->(pay:Payment)
                RETURN bd, d, so, bp, je, pay,
                       collect(DISTINCT {item: bi.id, product: p.id, amount: bi.netAmount}) AS line_items
            """
            params = {"bd_id": bd_id}

        elif group == "customer_orders":
            cust_id = match.group(1).strip() if match.lastindex else ""
            cypher = """
                MATCH (bp:BusinessPartner {id: $cust_id})<-[:PLACED_BY]-(so:SalesOrder)
                OPTIONAL MATCH (so)-[:FULFILLED_BY]->(d:Delivery)
                OPTIONAL MATCH (d)-[:BILLED_IN]->(bd:BillingDocument)
                RETURN so.id AS sales_order, so.creationDate AS created,
                       so.totalNetAmount AS amount, so.transactionCurrency AS currency,
                       so.overallDeliveryStatus AS delivery_status,
                       so.overallOrdReltdBillgStatus AS billing_status,
                       d.id AS delivery_id, bd.id AS billing_document
                ORDER BY so.creationDate DESC
            """
            params = {"cust_id": cust_id}

        elif group == "order_lifecycle":
            so_id = match.group(1).strip() if match.lastindex else ""
            cypher = """
                MATCH (so:SalesOrder {id: $so_id})
                OPTIONAL MATCH (so)-[:PLACED_BY]->(bp:BusinessPartner)
                OPTIONAL MATCH (so)-[:FULFILLED_BY]->(d:Delivery)
                OPTIONAL MATCH (d)-[:BILLED_IN]->(bd:BillingDocument)
                OPTIONAL MATCH (bd)-[:HAS_JOURNAL_ENTRY]->(je:JournalEntry)
                OPTIONAL MATCH (je)-[:SETTLED_BY]->(pay:Payment)
                RETURN so, bp, d, bd, je, pay
            """
            params = {"so_id": so_id}

        elif group == "delivery_status":
            status_keyword = match.group(1).lower() if match.lastindex else ""
            status_map = {
                "not delivered": "A",
                "partially delivered": "B",
                "completely delivered": "C",
            }
            so_status = status_map.get(status_keyword)
            if so_status:
                cypher = """
                    MATCH (so:SalesOrder {overallDeliveryStatus: $status})-[:FULFILLED_BY]->(d:Delivery)
                    OPTIONAL MATCH (so)-[:PLACED_BY]->(bp:BusinessPartner)
                    RETURN so.id AS sales_order, d.id AS delivery,
                           d.overallGoodsMovementStatus AS goods_status,
                           bp.businessPartnerName AS customer
                    ORDER BY so.creationDate DESC
                """
                params = {"status": so_status}
            else:
                cypher = """
                    MATCH (d:Delivery)
                    OPTIONAL MATCH (d)<-[:FULFILLED_BY]-(so:SalesOrder)
                    OPTIONAL MATCH (so)-[:PLACED_BY]->(bp:BusinessPartner)
                    RETURN d.id AS delivery, d.overallGoodsMovementStatus AS goods_status,
                           so.id AS sales_order, bp.businessPartnerName AS customer
                    ORDER BY d.creationDate DESC
                    LIMIT 50
                """

        elif group == "journal_for_billing":
            bd_id = match.group(1).strip() if match.lastindex else ""
            cypher = """
                MATCH (bd:BillingDocument {id: $bd_id})-[:HAS_JOURNAL_ENTRY]->(je:JournalEntry)
                RETURN bd.id AS billing_document, bd.accountingDocument AS accounting_doc,
                       je.id AS journal_entry, je.accountingDocument AS journal_entry_number,
                       je.glAccount AS gl_account,
                       je.amountInTransactionCurrency AS amount,
                       je.postingDate AS posting_date
            """
            params = {"bd_id": bd_id}

        try:
            results = self.db.execute_query(cypher, params)
            answer = self._format_answer(intent, results, question)
            highlight_nodes = self._derive_highlight_nodes(intent, results)
            entities = self._derive_entities(intent, results)
            return {
                "success": True,
                "question": question,
                "intent": intent,
                "cypher_query": cypher.strip(),
                "parameters": params,
                "results": results,
                "result_count": len(results),
                "answer": answer,
                "highlight_nodes": highlight_nodes,
                "entities": entities,
            }
        except Exception as e:
            log.error(f"Query error: {e}")
            return {"success": False, "question": question, "error": str(e)}

    def _derive_highlight_nodes(self, intent: str, results: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        key_to_label = {
            "so": "SalesOrder",
            "bp": "BusinessPartner",
            "d": "Delivery",
            "bd": "BillingDocument",
            "bi": "BillingItem",
            "p": "Product",
            "je": "JournalEntry",
            "pay": "Payment",
        }

        seen = set()
        out: List[Dict[str, str]] = []

        def add(label: str, node_id: Any):
            if node_id is None:
                return
            node_id = str(node_id).strip()
            if not node_id:
                return
            k = (label, node_id)
            if k in seen:
                return
            seen.add(k)
            out.append({"label": label, "id": node_id})

        if intent == "sample_nodes":
            for r in results[:25]:
                add(str(r.get("label") or "Node"), r.get("id"))
            return out

        for r in results[:50]:
            for k, v in r.items():
                if isinstance(v, dict) and v.get("id"):
                    add(key_to_label.get(k, "Node"), v.get("id"))
                elif k.endswith("_id") and v:
                    add("Node", v)
                elif k in ("sales_order", "delivery", "billing_document", "journal_entry", "payment"):
                    label_guess = {
                        "sales_order": "SalesOrder",
                        "delivery": "Delivery",
                        "billing_document": "BillingDocument",
                        "journal_entry": "JournalEntry",
                        "payment": "Payment",
                    }.get(k, "Node")
                    add(label_guess, v)
                elif k == "customer_id":
                    add("BusinessPartner", v)

        return out

    def _derive_entities(self, intent: str, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        entities: Dict[str, Any] = {}
        if not results:
            return entities

        r0 = results[0]
        if isinstance(r0.get("bd"), dict) and r0["bd"].get("id"):
            entities["billing_document_id"] = r0["bd"]["id"]
        if isinstance(r0.get("so"), dict) and r0["so"].get("id"):
            entities["sales_order_id"] = r0["so"]["id"]
        if isinstance(r0.get("bp"), dict) and r0["bp"].get("id"):
            entities["business_partner_id"] = r0["bp"]["id"]
        if isinstance(r0.get("d"), dict) and r0["d"].get("id"):
            entities["delivery_id"] = r0["d"]["id"]
        if isinstance(r0.get("je"), dict) and r0["je"].get("id"):
            entities["journal_entry_id"] = r0["je"]["id"]
        if isinstance(r0.get("pay"), dict) and r0["pay"].get("id"):
            entities["payment_id"] = r0["pay"]["id"]

        if r0.get("billing_document") and "billing_document_id" not in entities:
            entities["billing_document_id"] = r0.get("billing_document")
        if r0.get("sales_order") and "sales_order_id" not in entities:
            entities["sales_order_id"] = r0.get("sales_order")
        if r0.get("customer_id") and "business_partner_id" not in entities:
            entities["business_partner_id"] = r0.get("customer_id")

        if intent == "sample_nodes" and r0.get("id"):
            entities["node_id"] = r0.get("id")
            entities["node_label"] = r0.get("label")

        return entities

    def to_sql(self, intent: str, parameters: Optional[Dict[str, Any]] = None) -> Optional[str]:
        p = parameters or {}
        if intent == "graph_stats":
            return "SELECT label, COUNT(*) AS cnt FROM nodes GROUP BY label ORDER BY cnt DESC;"
        if intent == "sample_nodes":
            limit = int(p.get("limit", 50))
            return f"SELECT id, label FROM nodes LIMIT {limit};"
        if intent == "rel_type_counts":
            return "SELECT rel_type, COUNT(*) AS cnt FROM relationships GROUP BY rel_type ORDER BY cnt DESC;"
        if intent == "billing_trace":
            bd_id = p.get("bd_id", "<BILLING_DOCUMENT_ID>")
            return (
                "SELECT bd.id AS billing_document_id, so.id AS sales_order_id, bp.id AS customer_id, "
                "d.id AS delivery_id, je.id AS journal_entry_id, pay.id AS payment_id "
                "FROM billing_documents bd "
                "LEFT JOIN deliveries d ON d.billing_document_id = bd.id "
                "LEFT JOIN sales_orders so ON so.delivery_id = d.id "
                "LEFT JOIN business_partners bp ON bp.id = so.customer_id "
                "LEFT JOIN journal_entries je ON je.billing_document_id = bd.id "
                "LEFT JOIN payments pay ON pay.journal_entry_id = je.id "
                f"WHERE bd.id = '{bd_id}';"
            )
        if intent == "top_customers":
            return (
                "SELECT bp.id AS customer_id, bp.name AS customer_name, "
                "SUM(bd.total_net_amount) AS total_billed, COUNT(*) AS billing_count "
                "FROM billing_documents bd "
                "JOIN sales_orders so ON so.id = bd.sales_order_id "
                "JOIN business_partners bp ON bp.id = so.customer_id "
                "GROUP BY bp.id, bp.name "
                "ORDER BY total_billed DESC "
                "LIMIT 10;"
            )
        return None

    def _format_answer(self, key: str, results: List[Dict], question: str) -> str:
        if not results:
            return "No matching records were found in the SAP O2C dataset."

        n = len(results)

        if key == "sample_nodes":
            lines = [f"• {r.get('label','Node')}: {r.get('id','')}" for r in results[:25]]
            more = "" if n <= 25 else f"\n… and {n - 25} more."
            return f"Here are {n} node(s):\n" + "\n".join(lines) + more

        if key == "rel_type_counts":
            lines = [f"• {r.get('rel_type','(unknown)')}: {r.get('cnt',0)}" for r in results[:15]]
            more = "" if n <= 15 else f"\n… and {n - 15} more."
            return "Relationship type counts:\n" + "\n".join(lines) + more

        if key == "products_billing":
            top = results[0]
            lines = [f"• {r['product_id']} ({r.get('product_name','')}): {r['billing_count']} billing document(s)" for r in results[:5]]
            return (f"The product with the most billing documents is **{top['product_id']}** "
                    f"({top['billing_count']} docs).\n\nTop {min(n,5)}:\n" + "\n".join(lines))

        if key == "broken_flows":
            not_billed = [r for r in results if r.get("issue_type") == "delivered_not_billed"]
            no_del = [r for r in results if r.get("issue_type") == "billed_no_delivery"]
            parts = []
            if not_billed:
                parts.append(f"**Delivered but NOT billed ({len(not_billed)}):** " +
                              ", ".join(r["sales_order"] for r in not_billed if r["sales_order"]))
            if no_del:
                parts.append(f"**Billed without delivery ({len(no_del)}):** " +
                              ", ".join(r["billing_document"] for r in no_del if r["billing_document"]))
            return (f"Found {n} flow issues.\n\n" + "\n\n".join(parts)) if parts else f"Found {n} records with incomplete flows."

        if key == "unpaid_items":
            lines = [f"• JE {r['journal_entry']} — {r.get('customer_name','Customer')} — {r['amount']} {r.get('currency','INR')} (posting {r['posting_date'][:10]})"
                     for r in results]
            return f"There are {n} open/unpaid journal entry item(s):\n" + "\n".join(lines[:10])

        if key == "revenue_summary":
            r = results[0]
            return (f"Total billing revenue: **{r['total_revenue']:,.2f}** across {r['billing_count']} billing document(s). "
                    f"Average: {r['avg_amount']:,.2f}.")

        if key == "top_customers":
            lines = [f"{i+1}. {r['customer_name']} ({r['customer_id']}) — {r['total_billed']:,.2f} ({r['billing_count']} bills)"
                     for i, r in enumerate(results)]
            return f"Top customers by billing amount:\n" + "\n".join(lines)

        if key == "graph_stats":
            lines = [f"• {r['label']}: {r['cnt']}" for r in results]
            return "Graph node counts:\n" + "\n".join(lines)

        if key == "billing_trace":
            if not results:
                return "Billing document not found."
            r = results[0]
            bd = r.get("bd") or {}
            so = r.get("so") or {}
            d = r.get("d") or {}
            bp = r.get("bp") or {}
            je = r.get("je") or {}
            pay = r.get("pay") or {}
            stages = [
                f"**Billing Document {bd.get('id')}** — {bd.get('billingDocumentType','')} — Net: {bd.get('totalNetAmount','')} {bd.get('transactionCurrency','')}",
                f"← Sales Order: {so.get('id','N/A')} (Delivery: {so.get('overallDeliveryStatus','N/A')}, Billing: {so.get('overallOrdReltdBillgStatus','N/A')})",
                f"← Customer: {bp.get('businessPartnerName','N/A')} ({bp.get('id','')})",
                f"← Delivery: {d.get('id','N/A')} (Goods status: {d.get('overallGoodsMovementStatus','N/A')})",
                f"→ Journal Entry: {je.get('id','N/A')} (Doc: {je.get('accountingDocument','N/A')})",
                f"→ Payment: {pay.get('id','None')} (Clearing: {pay.get('clearingAccountingDocument','N/A')})" if pay else "→ Payment: None (unsettled)",
            ]
            return "\n".join(stages)

        if key == "order_lifecycle":
            r = results[0]
            so = r.get("so") or {}
            bp = r.get("bp") or {}
            d = r.get("d") or {}
            bd = r.get("bd") or {}
            je = r.get("je") or {}
            pay = r.get("pay") or {}
            stages = [
                f"**Sales Order {so.get('id')}** — Net: {so.get('totalNetAmount','')} {so.get('transactionCurrency','')}",
                f"→ Customer: {bp.get('businessPartnerName','N/A')}" if bp else "→ Customer: N/A",
                f"→ Delivery: {d.get('id','N/A')} (Goods: {d.get('overallGoodsMovementStatus','N/A')})" if d else "→ Delivery: None",
                f"→ Billing: {bd.get('id','N/A')} (Type: {bd.get('billingDocumentType','N/A')})" if bd else "→ Billing: None",
                f"→ Journal: {je.get('accountingDocument','N/A')}" if je else "→ Journal: None",
                f"→ Payment: {pay.get('clearingAccountingDocument','N/A')}" if pay else "→ Payment: None",
            ]
            return "\n".join(stages)

        if key == "customer_orders":
            if not results:
                return "No orders found for that customer."
            cname = results[0].get("customer_name", "Customer")
            lines = [f"• SO {r['sales_order']}: {r['amount']} {r['currency']} | Delivery: {r.get('delivery_status','N/A')} | Billing: {r.get('billing_status','N/A')}"
                     for r in results]
            return f"{cname} has {n} sales order(s):\n" + "\n".join(lines)

        if key == "journal_for_billing":
            if not results:
                return "No journal entry found for that billing document."
            r = results[0]
            bd = r.get("billing_document", "the billing document")
            je_num = r.get("journal_entry_number") or r.get("accounting_doc") or r.get("journal_entry")
            if je_num:
                return f"The journal entry number linked to billing document {bd} is {je_num}."
            return f"A journal entry is linked to billing document {bd}, but the journal entry number is missing."

        return f"Found {n} result(s) for your query."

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

            intent = data.get("answer_key") or data.get("intent") or "openai"
            highlight_nodes = self._derive_highlight_nodes(intent, results)
            entities = self._derive_entities(intent, results)
            return {
                "success": True, "question": question,
                "intent": intent,
                "cypher_query": cypher, "parameters": params,
                "results": results, "result_count": len(results),
                "answer": answer,
                "highlight_nodes": highlight_nodes,
                "entities": entities,
            }
        except Exception as e:
            log.error(f"OpenAI error: {e}")
            return {"success": False, "question": question, "error": str(e)}

    def get_suggestions(self) -> List[Dict[str, str]]:
        return [
            {"query": "Show 50 nodes", "category": "Graph"},
            {"query": "Show relationship type counts", "category": "Graph"},
            {"query": "Which products are associated with the highest number of billing documents?", "category": "Analytics"},
            {"query": "Trace the full flow of billing document 90504248", "category": "Lifecycle"},
            {"query": "Show broken or incomplete order flows", "category": "Data Quality"},
            {"query": "Show sales orders for customer 310000108", "category": "Customer"},
            {"query": "What is the lifecycle of sales order 740506?", "category": "Lifecycle"},
            {"query": "Find all unpaid journal entries", "category": "Finance"},
            {"query": "What is the total billing revenue?", "category": "Analytics"},
            {"query": "Who are the top customers by billing amount?", "category": "Analytics"},
            {"query": "Show deliveries not completely delivered", "category": "Delivery"},
            {"query": "Find journal entry for billing document 90504248", "category": "Accounting"},
        ]
