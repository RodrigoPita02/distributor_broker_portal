"""Column contracts for the Distributor & Broker worksheet."""

from __future__ import annotations

FILTER_COLUMNS = {
    "req": "REQ#",
    "request_date": "Date of Request",
    "requester": "Requester",
    "plant": "Plant",
    "supplier": "Original Supplier",
    "visteon_part_number": "Visteon Part Number",
    "manufacturer_part_number": "Manufacturer Part Number",
}

# Hierarchical fallback columns (never exposed as independent filters).
SUPPLIER_PRIMARY = "Original Supplier"
SUPPLIER_FALLBACK = "Alternative Supplier"
MPN_PRIMARY = "Manufacturer Part Number"
MPN_FALLBACK = "MPN Alternate"

DROPDOWN_FILTERS = {"requester", "plant"}
TEXT_FILTERS = {"req", "visteon_part_number"}
HIERARCHICAL_FILTERS = {
    "supplier": (SUPPLIER_PRIMARY, SUPPLIER_FALLBACK),
    "manufacturer_part_number": (MPN_PRIMARY, MPN_FALLBACK),
}

DISPLAY_COLUMNS = [
    "REQ#",
    "REQ Status",
    "Date of Request",
    "Quote date",
    "Requester",
    "Plant",
    "Line Impact (in days)",
    "Original Supplier",
    "Visteon Part Number",
    "Manufacturer Part Number",
    "MPN Alternate",
    "Alternative Supplier",
    "QTY Requested",
    "Comments from Requester",
    "Qty Available",
    "Broker/Distributor",
    "Supplier Code",
    "Unit Price USD",
    "Unit Price EUR",
    "Lead Time",
    "Date Code",
    "Standard Cost",
    "Total Broker Price ($)",
    "Total Production Price ($)",
    "PPV ($)",
    "Comments",
]

DATE_COLUMNS = {"Date of Request", "Quote date"}
NUMERIC_HINT_COLUMNS = {
    "Line Impact (in days)",
    "QTY Requested",
    "Qty Available",
    "Unit Price USD",
    "Unit Price EUR",
    "Standard Cost",
    "Total Broker Price ($)",
    "Total Production Price ($)",
    "PPV ($)",
}
