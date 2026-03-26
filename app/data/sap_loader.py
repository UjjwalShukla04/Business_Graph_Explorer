"""
SAP Order-to-Cash (O2C) JSONL data loader.
Reads all 19 entity folders from sap-o2c-data/ and loads them into Neo4j.

Graph model:
  Nodes:
    BusinessPartner  (business_partners)
    Address          (business_partner_addresses)
    SalesOrder       (sales_order_headers)
    SalesOrderItem   (sales_order_items)
    ScheduleLine     (sales_order_schedule_lines)
    Delivery         (outbound_delivery_headers)
    DeliveryItem     (outbound_delivery_items)
    BillingDocument  (billing_document_headers)
    BillingItem      (billing_document_items)
    BillingCancellation (billing_document_cancellations)
    JournalEntry     (journal_entry_items_accounts_receivable)
    Payment          (payments_accounts_receivable)
    Product          (products + product_descriptions)
    Plant            (plants)
    ProductPlant     (product_plants)

  Relationships (→):
    (SalesOrder)-[:PLACED_BY]->(BusinessPartner)
    (SalesOrder)-[:HAS_ITEM]->(SalesOrderItem)
    (SalesOrderItem)-[:REFERS_TO_PRODUCT]->(Product)
    (SalesOrderItem)-[:PRODUCED_AT]->(Plant)
    (SalesOrderItem)-[:HAS_SCHEDULE_LINE]->(ScheduleLine)
    (SalesOrder)-[:FULFILLED_BY]->(Delivery)          via delivery items referencing SO
    (Delivery)-[:HAS_ITEM]->(DeliveryItem)
    (DeliveryItem)-[:REFERS_TO_PRODUCT]->(Product)
    (DeliveryItem)-[:AT_PLANT]->(Plant)
    (Delivery)-[:BILLED_IN]->(BillingDocument)        via billing items referencing delivery
    (BillingDocument)-[:HAS_ITEM]->(BillingItem)
    (BillingItem)-[:REFERS_TO_PRODUCT]->(Product)
    (BillingItem)-[:REFERENCES_DELIVERY]->(Delivery)
    (BillingDocument)-[:SOLD_TO]->(BusinessPartner)
    (BillingDocument)-[:HAS_JOURNAL_ENTRY]->(JournalEntry)   via accountingDocument
    (JournalEntry)-[:SETTLED_BY]->(Payment)           via clearingAccountingDocument
    (BusinessPartner)-[:HAS_ADDRESS]->(Address)
    (Product)-[:AVAILABLE_AT]->(Plant)                via product_plants
"""

import os, glob, json, logging
from pathlib import Path

log = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent.parent / "sap-o2c-data"


def _read_folder(folder_name: str):
    """Read all JSONL files in a folder and return list of dicts."""
    folder = DATA_DIR / folder_name
    if not folder.exists():
        log.warning(f"Folder not found: {folder}")
        return []
    records = []
    for fpath in sorted(folder.glob("*.jsonl")):
        with open(fpath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError as e:
                        log.warning(f"Bad JSON in {fpath}: {e}")
    log.info(f"  {folder_name}: {len(records)} records")
    return records


def load_all_data():
    """Load every entity type and return as a dict keyed by entity name."""
    log.info(f"Loading SAP O2C data from {DATA_DIR}")
    return {
        "business_partners":            _read_folder("business_partners"),
        "business_partner_addresses":   _read_folder("business_partner_addresses"),
        "plants":                       _read_folder("plants"),
        "products":                     _read_folder("products"),
        "product_descriptions":         _read_folder("product_descriptions"),
        "product_plants":               _read_folder("product_plants"),
        "product_storage_locations":    _read_folder("product_storage_locations"),
        "customer_company_assignments": _read_folder("customer_company_assignments"),
        "customer_sales_area_assignments": _read_folder("customer_sales_area_assignments"),
        "sales_order_headers":          _read_folder("sales_order_headers"),
        "sales_order_items":            _read_folder("sales_order_items"),
        "sales_order_schedule_lines":   _read_folder("sales_order_schedule_lines"),
        "outbound_delivery_headers":    _read_folder("outbound_delivery_headers"),
        "outbound_delivery_items":      _read_folder("outbound_delivery_items"),
        "billing_document_headers":     _read_folder("billing_document_headers"),
        "billing_document_items":       _read_folder("billing_document_items"),
        "billing_document_cancellations": _read_folder("billing_document_cancellations"),
        "journal_entry_items":          _read_folder("journal_entry_items_accounts_receivable"),
        "payments":                     _read_folder("payments_accounts_receivable"),
    }
