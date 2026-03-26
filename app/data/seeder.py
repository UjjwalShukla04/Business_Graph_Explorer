"""
Data seeder: loads sample_data into Neo4j, creating all nodes and edges.
"""
import os, sys, logging
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from app.database.neo4j_client import Neo4jClient
from app.data.sample_data import SAMPLE_DATA

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

db = Neo4jClient()


def _iso(val):
    if isinstance(val, datetime):
        return val.isoformat()
    return val


def _props(d: dict) -> dict:
    return {k: _iso(v) for k, v in d.items() if v is not None}


# ── helpers ──────────────────────────────────────────────────────────────────

def merge_node(label: str, node_id: str, props: dict):
    p = _props(props)
    q = f"""
    MERGE (n:{label} {{id: $id}})
    SET n += $props
    RETURN n
    """
    db.execute_write(q, {"id": node_id, "props": p})


def merge_rel(from_label, from_id, to_label, to_id, rel_type, props=None):
    props = _props(props or {})
    q = f"""
    MATCH (a:{from_label} {{id: $from_id}})
    MATCH (b:{to_label} {{id: $to_id}})
    MERGE (a)-[r:{rel_type}]->(b)
    SET r += $props
    """
    try:
        db.execute_write(q, {"from_id": from_id, "to_id": to_id, "props": props})
    except Exception as e:
        log.warning(f"Skipping rel {from_label}({from_id})->{to_label}({to_id}): {e}")


# ── seeders ──────────────────────────────────────────────────────────────────

def seed_addresses():
    log.info("Seeding addresses…")
    for a in SAMPLE_DATA["addresses"]:
        merge_node("Address", a["id"], a)


def seed_plants():
    log.info("Seeding plants…")
    for p in SAMPLE_DATA["plants"]:
        merge_node("Plant", p["id"], p)
        if p.get("address_id"):
            merge_rel("Plant", p["id"], "Address", p["address_id"], "LOCATED_AT")


def seed_customers():
    log.info("Seeding customers…")
    for c in SAMPLE_DATA["customers"]:
        merge_node("Customer", c["id"], c)
        if c.get("address_id"):
            merge_rel("Customer", c["id"], "Address", c["address_id"], "HAS_ADDRESS")


def seed_products():
    log.info("Seeding products…")
    for p in SAMPLE_DATA["products"]:
        merge_node("Product", p["id"], p)
        if p.get("plant_id"):
            merge_rel("Product", p["id"], "Plant", p["plant_id"], "PRODUCED_AT")


def seed_orders():
    log.info("Seeding orders…")
    for o in SAMPLE_DATA["orders"]:
        items = o.pop("items", [])
        merge_node("Order", o["id"], o)

        # Order → Customer
        merge_rel("Order", o["id"], "Customer", o["customer_id"], "PLACED_BY",
                  {"order_date": o["order_date"]})

        # Order → Plant
        if o.get("plant_id"):
            merge_rel("Order", o["id"], "Plant", o["plant_id"], "FULFILLED_BY_PLANT")

        # Order → shipping/billing addresses
        if o.get("shipping_address_id"):
            merge_rel("Order", o["id"], "Address", o["shipping_address_id"], "SHIPS_TO")
        if o.get("billing_address_id"):
            merge_rel("Order", o["id"], "Address", o["billing_address_id"], "BILLED_TO")

        # Order → Products (order items)
        for item in items:
            merge_node("OrderItem", f"{o['id']}-{item['product_id']}", {
                "id": f"{o['id']}-{item['product_id']}",
                "order_id": o["id"],
                "product_id": item["product_id"],
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
                "total_price": item["total_price"]
            })
            merge_rel("Order", o["id"], "OrderItem", f"{o['id']}-{item['product_id']}", "HAS_ITEM",
                      {"quantity": item["quantity"], "unit_price": item["unit_price"]})
            merge_rel("OrderItem", f"{o['id']}-{item['product_id']}", "Product", item["product_id"], "REFERS_TO_MATERIAL")

        o["items"] = items   # restore


def seed_deliveries():
    log.info("Seeding deliveries…")
    for d in SAMPLE_DATA["deliveries"]:
        merge_node("Delivery", d["id"], d)
        # Delivery → Order
        merge_rel("Order", d["order_id"], "Delivery", d["id"], "HAS_DELIVERY")
        # Delivery → Customer
        merge_rel("Delivery", d["id"], "Customer", d["customer_id"], "DELIVERS_TO")
        # Delivery → Address
        if d.get("delivery_address_id"):
            merge_rel("Delivery", d["id"], "Address", d["delivery_address_id"], "DELIVERY_ADDRESS")
        # Delivery → Plant (dispatched from)
        if d.get("plant_id"):
            merge_rel("Delivery", d["id"], "Plant", d["plant_id"], "DISPATCHED_FROM")


def seed_invoices():
    log.info("Seeding invoices…")
    for i in SAMPLE_DATA["invoices"]:
        merge_node("Invoice", i["id"], i)
        # Invoice → Order
        merge_rel("Order", i["order_id"], "Invoice", i["id"], "BILLED_IN")
        # Invoice → Customer
        merge_rel("Invoice", i["id"], "Customer", i["customer_id"], "INVOICED_TO")
        # Invoice → Delivery (if linked)
        if i.get("delivery_id"):
            merge_rel("Invoice", i["id"], "Delivery", i["delivery_id"], "BASED_ON_DELIVERY")
        # Invoice → billing address
        if i.get("billing_address_id"):
            merge_rel("Invoice", i["id"], "Address", i["billing_address_id"], "BILLING_ADDRESS")


def seed_payments():
    log.info("Seeding payments…")
    for p in SAMPLE_DATA["payments"]:
        merge_node("Payment", p["id"], p)
        # Payment → Invoice
        merge_rel("Invoice", p["invoice_id"], "Payment", p["id"], "SETTLED_BY")
        # Payment → Customer
        merge_rel("Payment", p["id"], "Customer", p["customer_id"], "PAID_BY_CUSTOMER")


# ── main ─────────────────────────────────────────────────────────────────────

def seed_all(clear: bool = False):
    log.info("Initialising schema…")
    db.init_schema()

    if clear:
        log.warning("Clearing existing data…")
        db.clear_database()

    seed_addresses()
    seed_plants()
    seed_customers()
    seed_products()
    seed_orders()
    seed_deliveries()
    seed_invoices()
    seed_payments()

    stats = db.get_graph_stats()
    log.info(f"Done. Nodes: {stats.get('nodes')}, Relationships: {stats.get('relationships')}")
    return stats


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Seed the Neo4j graph database")
    parser.add_argument("--clear", action="store_true", help="Clear existing data before seeding")
    args = parser.parse_args()
    seed_all(clear=args.clear)
