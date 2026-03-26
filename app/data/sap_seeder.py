"""
SAP O2C Graph Seeder.
Reads real JSONL data and populates Neo4j with properly linked nodes and edges.
"""
import logging, sys, os
from typing import Dict, Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from app.database.neo4j_client import Neo4jClient
from app.data.sap_loader import load_all_data

log = logging.getLogger(__name__)
db = Neo4jClient()


# ── helpers ───────────────────────────────────────────────────────────────────

def _clean(d: dict) -> dict:
    """Remove None values and flatten nested dicts (e.g. creationTime)."""
    out = {}
    for k, v in d.items():
        if v is None:
            continue
        if isinstance(v, dict):
            # flatten e.g. {"hours":7,"minutes":21,"seconds":19} → "07:21:19"
            if set(v.keys()) <= {"hours", "minutes", "seconds"}:
                out[k] = f"{v.get('hours',0):02d}:{v.get('minutes',0):02d}:{v.get('seconds',0):02d}"
            else:
                out[k] = str(v)
        elif isinstance(v, bool):
            out[k] = v
        else:
            out[k] = str(v) if not isinstance(v, (int, float)) else v
    return out


def merge_node(label: str, node_id: str, props: dict):
    p = _clean(props)
    q = f"MERGE (n:{label} {{id: $id}}) SET n += $props"
    db.execute_write(q, {"id": node_id, "props": p})


def merge_rel(from_label, from_id, to_label, to_id, rel_type, props=None):
    props = _clean(props or {})
    q = f"""
    MATCH (a:{from_label} {{id: $from_id}})
    MATCH (b:{to_label} {{id: $to_id}})
    MERGE (a)-[r:{rel_type}]->(b)
    SET r += $props
    """
    try:
        db.execute_write(q, {"from_id": from_id, "to_id": to_id, "props": props})
    except Exception as e:
        log.debug(f"Skipping rel {from_label}({from_id})-[{rel_type}]->{to_label}({to_id}): {e}")


# ── create constraints ────────────────────────────────────────────────────────

def init_schema():
    labels = [
        "BusinessPartner", "Address", "Plant", "Product",
        "SalesOrder", "SalesOrderItem", "ScheduleLine",
        "Delivery", "DeliveryItem",
        "BillingDocument", "BillingItem", "BillingCancellation",
        "JournalEntry", "Payment",
    ]
    with db.session() as session:
        for label in labels:
            try:
                session.run(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{label}) REQUIRE n.id IS UNIQUE")
            except Exception as e:
                log.debug(f"Constraint {label}: {e}")
    log.info("Schema initialised")


# ── node seeders ──────────────────────────────────────────────────────────────

def seed_business_partners(data):
    log.info("Seeding BusinessPartners…")
    for r in data:
        nid = r.get("businessPartner") or r.get("customer")
        if not nid:
            continue
        merge_node("BusinessPartner", nid, {**r, "id": nid})


def seed_addresses(data):
    log.info("Seeding Addresses…")
    for r in data:
        bp = r.get("businessPartner")
        aid = r.get("addressId")
        if not aid:
            continue
        nid = f"ADDR-{aid}"
        merge_node("Address", nid, {**r, "id": nid})
        if bp:
            merge_rel("BusinessPartner", bp, "Address", nid, "HAS_ADDRESS")


def seed_plants(data):
    log.info("Seeding Plants…")
    for r in data:
        pid = r.get("plant")
        if not pid:
            continue
        merge_node("Plant", pid, {**r, "id": pid})


def seed_products(data, descriptions):
    log.info("Seeding Products…")
    # Build description lookup: material → productDescription
    desc_map: Dict[str, str] = {}
    for d in descriptions:
        mat = d.get("product") or d.get("material")
        if mat:
            desc_map[mat] = d.get("productDescription", "")

    for r in data:
        pid = r.get("product") or r.get("material")
        if not pid:
            continue
        props = {**r, "id": pid}
        if pid in desc_map:
            props["description"] = desc_map[pid]
        merge_node("Product", pid, props)


def seed_product_plants(data):
    log.info("Seeding Product→Plant links…")
    for r in data:
        prod = r.get("product") or r.get("material")
        plant = r.get("plant")
        if prod and plant:
            merge_rel("Product", prod, "Plant", plant, "AVAILABLE_AT", {"mrpType": r.get("mrpType", "")})


def seed_sales_orders(headers, items, schedule_lines):
    log.info("Seeding SalesOrders…")

    # Build schedule-line lookup: (salesOrder, salesOrderItem) → list of schedule lines
    sl_map: Dict[str, list] = {}
    for sl in schedule_lines:
        key = f"{sl.get('salesOrder')}-{sl.get('salesOrderItem')}"
        sl_map.setdefault(key, []).append(sl)

    for r in headers:
        so = r.get("salesOrder")
        if not so:
            continue
        merge_node("SalesOrder", so, {**r, "id": so})
        # SO → BusinessPartner
        bp = r.get("soldToParty")
        if bp:
            merge_rel("SalesOrder", so, "BusinessPartner", bp, "PLACED_BY",
                      {"creationDate": r.get("creationDate", "")})

    for r in items:
        so = r.get("salesOrder")
        item_no = r.get("salesOrderItem")
        if not so or not item_no:
            continue
        item_id = f"{so}-{item_no}"
        merge_node("SalesOrderItem", item_id, {**r, "id": item_id})
        # SO → Item
        merge_rel("SalesOrder", so, "SalesOrderItem", item_id, "HAS_ITEM",
                  {"itemNumber": item_no})
        # Item → Product
        mat = r.get("material")
        if mat:
            merge_rel("SalesOrderItem", item_id, "Product", mat, "REFERS_TO_PRODUCT")
        # Item → Plant
        plant = r.get("productionPlant")
        if plant:
            merge_rel("SalesOrderItem", item_id, "Plant", plant, "PRODUCED_AT")

        # Schedule lines for this item
        for sl in sl_map.get(f"{so}-{item_no}", []):
            sl_num = sl.get("scheduleLine") or sl.get("salesOrderScheduleLine", "")
            sl_id = f"{item_id}-SL{sl_num}"
            merge_node("ScheduleLine", sl_id, {**sl, "id": sl_id})
            merge_rel("SalesOrderItem", item_id, "ScheduleLine", sl_id, "HAS_SCHEDULE_LINE")


def seed_deliveries(headers, items):
    log.info("Seeding Deliveries…")
    # Build delivery→SO map from items
    del_so_map: Dict[str, set] = {}
    for r in items:
        dd = r.get("deliveryDocument")
        so = r.get("referenceSdDocument")
        if dd and so:
            del_so_map.setdefault(dd, set()).add(so)

    for r in headers:
        dd = r.get("deliveryDocument")
        if not dd:
            continue
        merge_node("Delivery", dd, {**r, "id": dd})
        # Delivery → SalesOrder
        for so in del_so_map.get(dd, []):
            merge_rel("SalesOrder", so, "Delivery", dd, "FULFILLED_BY")

    for r in items:
        dd = r.get("deliveryDocument")
        item_no = r.get("deliveryDocumentItem")
        if not dd or not item_no:
            continue
        di_id = f"{dd}-{item_no}"
        merge_node("DeliveryItem", di_id, {**r, "id": di_id})
        merge_rel("Delivery", dd, "DeliveryItem", di_id, "HAS_ITEM")
        mat = r.get("material") or r.get("product")
        if mat:
            merge_rel("DeliveryItem", di_id, "Product", mat, "REFERS_TO_PRODUCT")
        plant = r.get("plant")
        if plant:
            merge_rel("DeliveryItem", di_id, "Plant", plant, "AT_PLANT")


def seed_billing_documents(headers, items, cancellations):
    log.info("Seeding BillingDocuments…")
    # Build cancellation set
    cancelled_docs = set()
    for r in cancellations:
        bd = r.get("billingDocument") or r.get("cancelledBillingDocument")
        if bd:
            cancelled_docs.add(bd)

    # billing item → delivery map
    bi_del_map: Dict[str, str] = {}
    for r in items:
        bd = r.get("billingDocument")
        ref_del = r.get("referenceSdDocument")
        if bd and ref_del:
            bi_del_map[bd] = ref_del

    for r in headers:
        bd = r.get("billingDocument")
        if not bd:
            continue
        props = {**r, "id": bd, "isCancelled": bd in cancelled_docs}
        merge_node("BillingDocument", bd, props)
        # BillingDocument → BusinessPartner
        bp = r.get("soldToParty")
        if bp:
            merge_rel("BillingDocument", bd, "BusinessPartner", bp, "SOLD_TO")
        # Delivery → BillingDocument (via items reference)
        del_ref = bi_del_map.get(bd)
        if del_ref:
            merge_rel("Delivery", del_ref, "BillingDocument", bd, "BILLED_IN")

    for r in items:
        bd = r.get("billingDocument")
        item_no = r.get("billingDocumentItem")
        if not bd or not item_no:
            continue
        bi_id = f"{bd}-{item_no}"
        merge_node("BillingItem", bi_id, {**r, "id": bi_id})
        merge_rel("BillingDocument", bd, "BillingItem", bi_id, "HAS_ITEM")
        mat = r.get("material")
        if mat:
            merge_rel("BillingItem", bi_id, "Product", mat, "REFERS_TO_PRODUCT")
        # BillingItem → Delivery
        ref_del = r.get("referenceSdDocument")
        if ref_del:
            merge_rel("BillingItem", bi_id, "Delivery", ref_del, "REFERENCES_DELIVERY")

    for r in cancellations:
        bd = r.get("billingDocument")
        if not bd:
            continue
        can_id = f"CANCEL-{bd}"
        merge_node("BillingCancellation", can_id, {**r, "id": can_id})
        merge_rel("BillingDocument", bd, "BillingCancellation", can_id, "CANCELLED_BY")


def seed_journal_entries(data, billing_headers):
    log.info("Seeding JournalEntries…")
    # Build accountingDocument → billingDocument map
    acc_bd_map: Dict[str, str] = {}
    for bh in billing_headers:
        acc = bh.get("accountingDocument")
        bd = bh.get("billingDocument")
        if acc and bd:
            acc_bd_map[acc] = bd

    for r in data:
        acc = r.get("accountingDocument")
        item = r.get("accountingDocumentItem", "1")
        if not acc:
            continue
        je_id = f"JE-{acc}-{item}"
        merge_node("JournalEntry", je_id, {**r, "id": je_id})
        # BillingDocument → JournalEntry
        bd = acc_bd_map.get(acc) or r.get("referenceDocument")
        if bd:
            merge_rel("BillingDocument", bd, "JournalEntry", je_id, "HAS_JOURNAL_ENTRY",
                      {"accountingDocument": acc})


def seed_payments(data):
    log.info("Seeding Payments…")
    for r in data:
        acc = r.get("accountingDocument")
        item = r.get("accountingDocumentItem", "1")
        if not acc:
            continue
        pay_id = f"PAY-{acc}-{item}"
        merge_node("Payment", pay_id, {**r, "id": pay_id})
        # JournalEntry → Payment (via clearingAccountingDocument)
        clearing = r.get("clearingAccountingDocument")
        if clearing:
            # match journal entries that have this clearing doc
            q = """
            MATCH (je:JournalEntry)
            WHERE je.clearingAccountingDocument = $clearing
            MATCH (p:Payment {id: $pay_id})
            MERGE (je)-[:SETTLED_BY]->(p)
            """
            try:
                db.execute_write(q, {"clearing": clearing, "pay_id": pay_id})
            except Exception as e:
                log.debug(f"Payment link error: {e}")
        # Customer link
        cust = r.get("customer")
        if cust:
            merge_rel("Payment", pay_id, "BusinessPartner", cust, "PAID_BY")


# ── main seeder ───────────────────────────────────────────────────────────────

def seed_sap(clear: bool = False):
    log.info("=== SAP O2C Seeder starting ===")
    init_schema()

    if clear:
        log.warning("Clearing all data…")
        db.clear_database()

    data = load_all_data()

    seed_business_partners(data["business_partners"])
    seed_addresses(data["business_partner_addresses"])
    seed_plants(data["plants"])
    seed_products(data["products"], data["product_descriptions"])
    seed_product_plants(data["product_plants"])
    seed_sales_orders(
        data["sales_order_headers"],
        data["sales_order_items"],
        data["sales_order_schedule_lines"],
    )
    seed_deliveries(data["outbound_delivery_headers"], data["outbound_delivery_items"])
    seed_billing_documents(
        data["billing_document_headers"],
        data["billing_document_items"],
        data["billing_document_cancellations"],
    )
    seed_journal_entries(data["journal_entry_items"], data["billing_document_headers"])
    seed_payments(data["payments"])

    stats = db.get_graph_stats()
    log.info(f"=== Done. Nodes: {stats.get('nodes')}, Rels: {stats.get('relationships')} ===")
    return stats


if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--clear", action="store_true")
    args = parser.parse_args()
    seed_sap(clear=args.clear)
