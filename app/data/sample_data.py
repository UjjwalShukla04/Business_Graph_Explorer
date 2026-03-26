"""
Realistic sample dataset for the Graph-Based Business Data System.

Entities: Customers, Products, Addresses, Plants, Orders, Deliveries, Invoices, Payments
Intentionally includes broken/incomplete flows for query (c) in the requirements.
"""

SAMPLE_DATA = {
    "addresses": [
        {"id": "ADDR001", "street": "100 Corporate Drive", "city": "New York", "state": "NY", "postal_code": "10001", "country": "USA", "address_type": "billing"},
        {"id": "ADDR002", "street": "250 Warehouse Blvd", "city": "Newark", "state": "NJ", "postal_code": "07101", "country": "USA", "address_type": "shipping"},
        {"id": "ADDR003", "street": "500 Tech Park", "city": "San Francisco", "state": "CA", "postal_code": "94105", "country": "USA", "address_type": "billing"},
        {"id": "ADDR004", "street": "750 Distribution Ave", "city": "Dallas", "state": "TX", "postal_code": "75201", "country": "USA", "address_type": "shipping"},
        {"id": "ADDR005", "street": "88 Industrial Zone", "city": "Chicago", "state": "IL", "postal_code": "60601", "country": "USA", "address_type": "plant"},
        {"id": "ADDR006", "street": "12 Harbor Street", "city": "Boston", "state": "MA", "postal_code": "02101", "country": "USA", "address_type": "billing"},
        {"id": "ADDR007", "street": "321 Logistics Way", "city": "Memphis", "state": "TN", "postal_code": "38101", "country": "USA", "address_type": "shipping"},
        {"id": "ADDR008", "street": "999 Factory Road", "city": "Detroit", "state": "MI", "postal_code": "48201", "country": "USA", "address_type": "plant"},
        {"id": "ADDR009", "street": "44 Commerce Street", "city": "Atlanta", "state": "GA", "postal_code": "30301", "country": "USA", "address_type": "billing"},
        {"id": "ADDR010", "street": "200 Sunset Blvd", "city": "Los Angeles", "state": "CA", "postal_code": "90001", "country": "USA", "address_type": "shipping"},
    ],

    "plants": [
        {"id": "PLANT001", "name": "Chicago Manufacturing Hub", "address_id": "ADDR005", "city": "Chicago", "country": "USA", "plant_type": "manufacturing"},
        {"id": "PLANT002", "name": "Detroit Assembly Plant", "address_id": "ADDR008", "city": "Detroit", "country": "USA", "plant_type": "manufacturing"},
        {"id": "PLANT003", "name": "Memphis Distribution Center", "address_id": "ADDR007", "city": "Memphis", "country": "USA", "plant_type": "distribution"},
    ],

    "customers": [
        {"id": "CUST001", "name": "Acme Corporation", "email": "procurement@acme.com", "phone": "+1-212-555-0100", "address_id": "ADDR001", "city": "New York", "country": "USA", "customer_group": "Enterprise", "created_at": "2022-01-10T09:00:00"},
        {"id": "CUST002", "name": "TechVision Inc", "email": "orders@techvision.com", "phone": "+1-415-555-0200", "address_id": "ADDR003", "city": "San Francisco", "country": "USA", "customer_group": "Enterprise", "created_at": "2022-03-15T09:00:00"},
        {"id": "CUST003", "name": "Global Supplies Ltd", "email": "buying@globalsupplies.com", "phone": "+1-214-555-0300", "address_id": "ADDR004", "city": "Dallas", "country": "USA", "customer_group": "Mid-Market", "created_at": "2022-06-20T09:00:00"},
        {"id": "CUST004", "name": "Northeast Builders", "email": "ops@northeastbuilders.com", "phone": "+1-617-555-0400", "address_id": "ADDR006", "city": "Boston", "country": "USA", "customer_group": "Mid-Market", "created_at": "2023-01-05T09:00:00"},
        {"id": "CUST005", "name": "SunBelt Trading Co", "email": "trade@sunbelt.com", "phone": "+1-404-555-0500", "address_id": "ADDR009", "city": "Atlanta", "country": "USA", "customer_group": "SMB", "created_at": "2023-04-12T09:00:00"},
    ],

    "products": [
        {"id": "PROD001", "name": "Industrial Bearing 6205", "sku": "IB-6205", "description": "Deep groove ball bearing for industrial applications", "category": "Mechanical Parts", "material_type": "FINISHED", "plant_id": "PLANT001", "unit_price": 24.99, "currency": "USD"},
        {"id": "PROD002", "name": "Hydraulic Pump Unit", "sku": "HP-UNIT-200", "description": "High-pressure hydraulic pump 200 bar", "category": "Hydraulics", "material_type": "FINISHED", "plant_id": "PLANT002", "unit_price": 849.00, "currency": "USD"},
        {"id": "PROD003", "name": "Steel Sheet 2mm", "sku": "SS-2MM-4X8", "description": "Cold-rolled steel sheet 4x8 ft", "category": "Raw Materials", "material_type": "RAW", "plant_id": "PLANT001", "unit_price": 89.50, "currency": "USD"},
        {"id": "PROD004", "name": "Control Panel PLC", "sku": "CP-PLC-500", "description": "Programmable logic controller panel", "category": "Electronics", "material_type": "FINISHED", "plant_id": "PLANT002", "unit_price": 1250.00, "currency": "USD"},
        {"id": "PROD005", "name": "Safety Valve SV-50", "sku": "SV-50-NPT", "description": "Pressure relief safety valve 50 PSI", "category": "Safety Equipment", "material_type": "FINISHED", "plant_id": "PLANT001", "unit_price": 175.00, "currency": "USD"},
        {"id": "PROD006", "name": "Conveyor Belt 10m", "sku": "CB-10M-STD", "description": "Industrial conveyor belt 10 meter standard", "category": "Conveyor Systems", "material_type": "SEMI-FINISHED", "plant_id": "PLANT003", "unit_price": 320.00, "currency": "USD"},
        {"id": "PROD007", "name": "Electric Motor 5kW", "sku": "EM-5KW-380V", "description": "3-phase electric motor 5 kW 380V", "category": "Electrical", "material_type": "FINISHED", "plant_id": "PLANT002", "unit_price": 540.00, "currency": "USD"},
        {"id": "PROD008", "name": "Gear Box 1:10", "sku": "GB-1-10-STD", "description": "Worm gear reduction box ratio 1:10", "category": "Mechanical Parts", "material_type": "FINISHED", "plant_id": "PLANT001", "unit_price": 210.00, "currency": "USD"},
    ],

    "orders": [
        # CUST001 - Full flow (ORD001 → DEL001 → INV001 → PAY001)
        {
            "id": "ORD001", "customer_id": "CUST001", "order_date": "2024-01-10T08:00:00",
            "status": "delivered", "total_amount": 3748.00, "currency": "USD",
            "shipping_address_id": "ADDR002", "billing_address_id": "ADDR001",
            "plant_id": "PLANT001", "notes": "Urgent delivery requested",
            "items": [
                {"product_id": "PROD002", "quantity": 4, "unit_price": 849.00, "total_price": 3396.00},
                {"product_id": "PROD001", "quantity": 14, "unit_price": 24.99, "total_price": 349.86}
            ]
        },
        # CUST001 - Delivered but NOT billed (broken flow scenario)
        {
            "id": "ORD002", "customer_id": "CUST001", "order_date": "2024-02-05T09:30:00",
            "status": "delivered", "total_amount": 1280.00, "currency": "USD",
            "shipping_address_id": "ADDR002", "billing_address_id": "ADDR001",
            "plant_id": "PLANT001", "notes": "Second quarter stock replenishment",
            "items": [
                {"product_id": "PROD004", "quantity": 1, "unit_price": 1250.00, "total_price": 1250.00},
                {"product_id": "PROD001", "quantity": 12, "unit_price": 24.99, "total_price": 299.88}
            ]
        },
        # CUST002 - Full flow (ORD003 → DEL002 → INV002 → PAY002)
        {
            "id": "ORD003", "customer_id": "CUST002", "order_date": "2024-01-20T11:00:00",
            "status": "delivered", "total_amount": 2150.00, "currency": "USD",
            "shipping_address_id": "ADDR010", "billing_address_id": "ADDR003",
            "plant_id": "PLANT002", "notes": None,
            "items": [
                {"product_id": "PROD007", "quantity": 2, "unit_price": 540.00, "total_price": 1080.00},
                {"product_id": "PROD005", "quantity": 6, "unit_price": 175.00, "total_price": 1050.00},
                {"product_id": "PROD001", "quantity": 8, "unit_price": 24.99, "total_price": 199.92}
            ]
        },
        # CUST002 - Billed but NOT delivered (broken flow scenario)
        {
            "id": "ORD004", "customer_id": "CUST002", "order_date": "2024-03-01T14:00:00",
            "status": "processing", "total_amount": 960.00, "currency": "USD",
            "shipping_address_id": "ADDR010", "billing_address_id": "ADDR003",
            "plant_id": "PLANT002", "notes": "Express order",
            "items": [
                {"product_id": "PROD008", "quantity": 4, "unit_price": 210.00, "total_price": 840.00},
                {"product_id": "PROD001", "quantity": 5, "unit_price": 24.99, "total_price": 124.95}
            ]
        },
        # CUST003 - Full flow
        {
            "id": "ORD005", "customer_id": "CUST003", "order_date": "2024-02-14T10:00:00",
            "status": "delivered", "total_amount": 4500.00, "currency": "USD",
            "shipping_address_id": "ADDR004", "billing_address_id": "ADDR004",
            "plant_id": "PLANT003", "notes": "Monthly supply order",
            "items": [
                {"product_id": "PROD006", "quantity": 5, "unit_price": 320.00, "total_price": 1600.00},
                {"product_id": "PROD003", "quantity": 25, "unit_price": 89.50, "total_price": 2237.50},
                {"product_id": "PROD005", "quantity": 4, "unit_price": 175.00, "total_price": 700.00}
            ]
        },
        # CUST004 - Full flow
        {
            "id": "ORD006", "customer_id": "CUST004", "order_date": "2024-03-10T13:00:00",
            "status": "shipped", "total_amount": 2700.00, "currency": "USD",
            "shipping_address_id": "ADDR006", "billing_address_id": "ADDR006",
            "plant_id": "PLANT002", "notes": None,
            "items": [
                {"product_id": "PROD004", "quantity": 2, "unit_price": 1250.00, "total_price": 2500.00},
                {"product_id": "PROD001", "quantity": 8, "unit_price": 24.99, "total_price": 199.92}
            ]
        },
        # CUST004 - Confirmed, no delivery yet
        {
            "id": "ORD007", "customer_id": "CUST004", "order_date": "2024-04-01T09:00:00",
            "status": "confirmed", "total_amount": 630.00, "currency": "USD",
            "shipping_address_id": "ADDR006", "billing_address_id": "ADDR006",
            "plant_id": "PLANT001", "notes": "Awaiting production slot",
            "items": [
                {"product_id": "PROD008", "quantity": 3, "unit_price": 210.00, "total_price": 630.00}
            ]
        },
        # CUST005 - Full flow
        {
            "id": "ORD008", "customer_id": "CUST005", "order_date": "2024-02-28T08:30:00",
            "status": "delivered", "total_amount": 1750.00, "currency": "USD",
            "shipping_address_id": "ADDR009", "billing_address_id": "ADDR009",
            "plant_id": "PLANT003", "notes": None,
            "items": [
                {"product_id": "PROD003", "quantity": 10, "unit_price": 89.50, "total_price": 895.00},
                {"product_id": "PROD007", "quantity": 1, "unit_price": 540.00, "total_price": 540.00},
                {"product_id": "PROD001", "quantity": 13, "unit_price": 24.99, "total_price": 324.87}
            ]
        },
        # CUST005 - Delivered, invoice sent but NOT paid (overdue)
        {
            "id": "ORD009", "customer_id": "CUST005", "order_date": "2024-01-25T15:00:00",
            "status": "delivered", "total_amount": 3400.00, "currency": "USD",
            "shipping_address_id": "ADDR009", "billing_address_id": "ADDR009",
            "plant_id": "PLANT002", "notes": "Priority customer",
            "items": [
                {"product_id": "PROD002", "quantity": 4, "unit_price": 849.00, "total_price": 3396.00},
                {"product_id": "PROD001", "quantity": 1, "unit_price": 24.99, "total_price": 24.99}
            ]
        },
        # CUST001 - Large order, full flow
        {
            "id": "ORD010", "customer_id": "CUST001", "order_date": "2024-03-20T09:00:00",
            "status": "delivered", "total_amount": 6050.00, "currency": "USD",
            "shipping_address_id": "ADDR002", "billing_address_id": "ADDR001",
            "plant_id": "PLANT002", "notes": "Q1 end stock top-up",
            "items": [
                {"product_id": "PROD004", "quantity": 4, "unit_price": 1250.00, "total_price": 5000.00},
                {"product_id": "PROD007", "quantity": 1, "unit_price": 540.00, "total_price": 540.00},
                {"product_id": "PROD001", "quantity": 20, "unit_price": 24.99, "total_price": 499.80}
            ]
        },
    ],

    "deliveries": [
        {"id": "DEL001", "order_id": "ORD001", "customer_id": "CUST001", "tracking_number": "TRK1000000001", "carrier": "FedEx", "status": "delivered", "scheduled_date": "2024-01-14T09:00:00", "actual_delivery_date": "2024-01-14T15:30:00", "delivery_address_id": "ADDR002", "plant_id": "PLANT001", "recipient_name": "Alice Johnson", "recipient_phone": "+1-212-555-0101"},
        {"id": "DEL002", "order_id": "ORD002", "customer_id": "CUST001", "tracking_number": "TRK1000000002", "carrier": "UPS", "status": "delivered", "scheduled_date": "2024-02-10T09:00:00", "actual_delivery_date": "2024-02-11T11:00:00", "delivery_address_id": "ADDR002", "plant_id": "PLANT001", "recipient_name": "Alice Johnson", "recipient_phone": "+1-212-555-0101"},
        {"id": "DEL003", "order_id": "ORD003", "customer_id": "CUST002", "tracking_number": "TRK1000000003", "carrier": "FedEx", "status": "delivered", "scheduled_date": "2024-01-24T09:00:00", "actual_delivery_date": "2024-01-24T16:00:00", "delivery_address_id": "ADDR010", "plant_id": "PLANT002", "recipient_name": "Bob Smith", "recipient_phone": "+1-415-555-0201"},
        # ORD004 has NO delivery - billed without delivery (broken flow)
        {"id": "DEL004", "order_id": "ORD005", "customer_id": "CUST003", "tracking_number": "TRK1000000004", "carrier": "DHL", "status": "delivered", "scheduled_date": "2024-02-18T09:00:00", "actual_delivery_date": "2024-02-19T14:00:00", "delivery_address_id": "ADDR004", "plant_id": "PLANT003", "recipient_name": "Carol White", "recipient_phone": "+1-214-555-0301"},
        {"id": "DEL005", "order_id": "ORD006", "customer_id": "CUST004", "tracking_number": "TRK1000000005", "carrier": "UPS", "status": "in_transit", "scheduled_date": "2024-03-15T09:00:00", "actual_delivery_date": None, "delivery_address_id": "ADDR006", "plant_id": "PLANT002", "recipient_name": "David Brown", "recipient_phone": "+1-617-555-0401"},
        {"id": "DEL006", "order_id": "ORD008", "customer_id": "CUST005", "tracking_number": "TRK1000000006", "carrier": "FedEx", "status": "delivered", "scheduled_date": "2024-03-04T09:00:00", "actual_delivery_date": "2024-03-04T12:00:00", "delivery_address_id": "ADDR009", "plant_id": "PLANT003", "recipient_name": "Eve Davis", "recipient_phone": "+1-404-555-0501"},
        {"id": "DEL007", "order_id": "ORD009", "customer_id": "CUST005", "tracking_number": "TRK1000000007", "carrier": "DHL", "status": "delivered", "scheduled_date": "2024-01-29T09:00:00", "actual_delivery_date": "2024-01-30T10:00:00", "delivery_address_id": "ADDR009", "plant_id": "PLANT002", "recipient_name": "Eve Davis", "recipient_phone": "+1-404-555-0501"},
        {"id": "DEL008", "order_id": "ORD010", "customer_id": "CUST001", "tracking_number": "TRK1000000008", "carrier": "FedEx", "status": "delivered", "scheduled_date": "2024-03-25T09:00:00", "actual_delivery_date": "2024-03-26T09:00:00", "delivery_address_id": "ADDR002", "plant_id": "PLANT002", "recipient_name": "Alice Johnson", "recipient_phone": "+1-212-555-0101"},
    ],

    "invoices": [
        {"id": "INV001", "order_id": "ORD001", "customer_id": "CUST001", "delivery_id": "DEL001", "invoice_number": "BILL-2024-0001", "issue_date": "2024-01-15T00:00:00", "due_date": "2024-02-15T00:00:00", "status": "paid", "subtotal": 3748.00, "tax_amount": 299.84, "total_amount": 4047.84, "currency": "USD", "billing_address_id": "ADDR001"},
        # INV002 ties to ORD003 (delivered) - paid
        {"id": "INV002", "order_id": "ORD003", "customer_id": "CUST002", "delivery_id": "DEL003", "invoice_number": "BILL-2024-0002", "issue_date": "2024-01-26T00:00:00", "due_date": "2024-02-26T00:00:00", "status": "paid", "subtotal": 2150.00, "tax_amount": 172.00, "total_amount": 2322.00, "currency": "USD", "billing_address_id": "ADDR003"},
        # INV003 ties to ORD004 (no delivery = billed without delivery)
        {"id": "INV003", "order_id": "ORD004", "customer_id": "CUST002", "delivery_id": None, "invoice_number": "BILL-2024-0003", "issue_date": "2024-03-05T00:00:00", "due_date": "2024-04-05T00:00:00", "status": "sent", "subtotal": 960.00, "tax_amount": 76.80, "total_amount": 1036.80, "currency": "USD", "billing_address_id": "ADDR003"},
        # INV004 for ORD005 - paid
        {"id": "INV004", "order_id": "ORD005", "customer_id": "CUST003", "delivery_id": "DEL004", "invoice_number": "BILL-2024-0004", "issue_date": "2024-02-20T00:00:00", "due_date": "2024-03-20T00:00:00", "status": "paid", "subtotal": 4500.00, "tax_amount": 360.00, "total_amount": 4860.00, "currency": "USD", "billing_address_id": "ADDR004"},
        # INV005 for ORD008 - paid
        {"id": "INV005", "order_id": "ORD008", "customer_id": "CUST005", "delivery_id": "DEL006", "invoice_number": "BILL-2024-0005", "issue_date": "2024-03-06T00:00:00", "due_date": "2024-04-06T00:00:00", "status": "paid", "subtotal": 1750.00, "tax_amount": 140.00, "total_amount": 1890.00, "currency": "USD", "billing_address_id": "ADDR009"},
        # INV006 for ORD009 - OVERDUE, not paid
        {"id": "INV006", "order_id": "ORD009", "customer_id": "CUST005", "delivery_id": "DEL007", "invoice_number": "BILL-2024-0006", "issue_date": "2024-02-01T00:00:00", "due_date": "2024-03-01T00:00:00", "status": "overdue", "subtotal": 3400.00, "tax_amount": 272.00, "total_amount": 3672.00, "currency": "USD", "billing_address_id": "ADDR009"},
        # INV007 for ORD010 - paid
        {"id": "INV007", "order_id": "ORD010", "customer_id": "CUST001", "delivery_id": "DEL008", "invoice_number": "BILL-2024-0007", "issue_date": "2024-03-28T00:00:00", "due_date": "2024-04-28T00:00:00", "status": "paid", "subtotal": 6050.00, "tax_amount": 484.00, "total_amount": 6534.00, "currency": "USD", "billing_address_id": "ADDR001"},
        # INV008 for ORD006 - in transit, not yet paid
        {"id": "INV008", "order_id": "ORD006", "customer_id": "CUST004", "delivery_id": "DEL005", "invoice_number": "BILL-2024-0008", "issue_date": "2024-03-12T00:00:00", "due_date": "2024-04-12T00:00:00", "status": "sent", "subtotal": 2700.00, "tax_amount": 216.00, "total_amount": 2916.00, "currency": "USD", "billing_address_id": "ADDR006"},
        # NOTE: ORD002 was DELIVERED but has NO invoice = delivered but not billed (broken flow)
    ],

    "payments": [
        {"id": "PAY001", "invoice_id": "INV001", "customer_id": "CUST001", "amount": 4047.84, "currency": "USD", "payment_date": "2024-02-10T10:00:00", "payment_method": "bank_transfer", "status": "completed", "transaction_id": "TXN20240210001", "reference_number": "REF-ACME-001", "journal_entry_id": "JE-2024-001"},
        {"id": "PAY002", "invoice_id": "INV002", "customer_id": "CUST002", "amount": 2322.00, "currency": "USD", "payment_date": "2024-02-20T14:30:00", "payment_method": "credit_card", "status": "completed", "transaction_id": "TXN20240220002", "reference_number": "REF-TVISION-001", "journal_entry_id": "JE-2024-002"},
        {"id": "PAY003", "invoice_id": "INV004", "customer_id": "CUST003", "amount": 4860.00, "currency": "USD", "payment_date": "2024-03-15T09:00:00", "payment_method": "bank_transfer", "status": "completed", "transaction_id": "TXN20240315003", "reference_number": "REF-GLOBAL-001", "journal_entry_id": "JE-2024-003"},
        {"id": "PAY004", "invoice_id": "INV005", "customer_id": "CUST005", "amount": 1890.00, "currency": "USD", "payment_date": "2024-03-30T11:00:00", "payment_method": "digital_wallet", "status": "completed", "transaction_id": "TXN20240330004", "reference_number": "REF-SUNBELT-001", "journal_entry_id": "JE-2024-004"},
        {"id": "PAY005", "invoice_id": "INV007", "customer_id": "CUST001", "amount": 6534.00, "currency": "USD", "payment_date": "2024-04-20T10:00:00", "payment_method": "bank_transfer", "status": "completed", "transaction_id": "TXN20240420005", "reference_number": "REF-ACME-002", "journal_entry_id": "JE-2024-005"},
        # INV006 has NO payment - overdue (broken flow)
        # INV003 has NO payment - sent but unpaid
        # INV008 has NO payment - sent but unpaid
    ]
}
