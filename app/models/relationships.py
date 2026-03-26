from enum import Enum


class RelationshipType(str, Enum):
    """Defines all possible relationship types in the business graph"""
    
    # Customer relationships
    PLACED_BY = "PLACED_BY"           # Order -> Customer
    BELONGS_TO = "BELONGS_TO"         # Invoice/Payment -> Customer
    
    # Order relationships
    CONTAINS = "CONTAINS"             # Order -> Product
    FULFILLED_BY = "FULFILLED_BY"     # Order -> Delivery
    BILLED_IN = "BILLED_IN"           # Order -> Invoice
    
    # Invoice relationships
    PAID_BY = "PAID_BY"               # Invoice -> Payment
    
    # Delivery relationships
    DELIVERS_TO = "DELIVERS_TO"       # Delivery -> Customer
    
    # Product relationships
    SUPPLIED_BY = "SUPPLIED_BY"       # Product -> Supplier (future)
    
    # Inverse relationships (for bidirectional traversal)
    HAS_ORDER = "HAS_ORDER"           # Customer -> Order
    HAS_INVOICE = "HAS_INVOICE"       # Customer -> Invoice
    HAS_PAYMENT = "HAS_PAYMENT"       # Customer -> Payment
    HAS_DELIVERY = "HAS_DELIVERY"     # Customer -> Delivery


class RelationshipDefinition:
    """Defines the schema for each relationship type"""
    
    SCHEMA = {
        RelationshipType.PLACED_BY: {
            "from": "Order",
            "to": "Customer",
            "properties": ["order_date", "channel"]
        },
        RelationshipType.CONTAINS: {
            "from": "Order",
            "to": "Product",
            "properties": ["quantity", "unit_price", "total_price"]
        },
        RelationshipType.FULFILLED_BY: {
            "from": "Order",
            "to": "Delivery",
            "properties": ["assigned_date", "priority"]
        },
        RelationshipType.BILLED_IN: {
            "from": "Order",
            "to": "Invoice",
            "properties": ["billing_date", "amount"]
        },
        RelationshipType.PAID_BY: {
            "from": "Invoice",
            "to": "Payment",
            "properties": ["payment_date", "amount", "method"]
        },
        RelationshipType.BELONGS_TO: {
            "from": ["Invoice", "Payment"],
            "to": "Customer",
            "properties": ["created_date"]
        },
        RelationshipType.DELIVERS_TO: {
            "from": "Delivery",
            "to": "Customer",
            "properties": ["delivery_date", "signature_required"]
        }
    }
    
    @classmethod
    def get_schema(cls, relationship_type: RelationshipType):
        return cls.SCHEMA.get(relationship_type, {})
    
    @classmethod
    def get_valid_relationships(cls, from_label: str, to_label: str):
        """Get all valid relationship types between two node labels"""
        valid = []
        for rel_type, schema in cls.SCHEMA.items():
            from_labels = schema["from"] if isinstance(schema["from"], list) else [schema["from"]]
            if from_label in from_labels and schema["to"] == to_label:
                valid.append(rel_type)
        return valid