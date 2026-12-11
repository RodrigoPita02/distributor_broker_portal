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

# Columns kept in memory/UI/search but omitted from the exported workbook only.
EXPORT_EXCLUDE_COLUMNS = {
    "REQ Status",
    "Line Impact (in days)",
    "Unit Price EUR",
    "Total Broker Price ($)",
    "Total Production Price ($)",
}

# Preserve relative order from DISPLAY_COLUMNS while dropping export-only exclusions.
EXPORT_COLUMNS = [column for column in DISPLAY_COLUMNS if column not in EXPORT_EXCLUDE_COLUMNS]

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

# Excel number formats for the exported workbook only.
EXPORT_INTEGER_COLUMNS = {
    "PPV ($)",
    "QTY Requested",
    "Qty Available",
}
EXPORT_DECIMAL3_COLUMNS = {
    "Unit Price USD",
    "Standard Cost",
}
EXPORT_NUMBER_FORMATS = {
    **{column: "#,##0" for column in EXPORT_INTEGER_COLUMNS},
    **{column: "#,##0.000" for column in EXPORT_DECIMAL3_COLUMNS},
}
# Keep comment text left-aligned; center everything else in the export.
EXPORT_LEFT_ALIGN_COLUMNS = {
    "Comments from Requester",
    "Comments",
}
