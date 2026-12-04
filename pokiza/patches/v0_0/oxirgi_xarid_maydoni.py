"""Purchase Invoice Item: qator formasida (qalamcha) shu tovarning oxirgi 5 ta xaridi jadvali uchun joy.
Jadvalni public/js/purchase_invoice.js to'ldiradi (pokiza.api.oxirgi_xarid.oxirgi_xaridlar)."""
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    create_custom_fields({"Purchase Invoice Item": [
        {"fieldname": "custom_oxirgi_xarid_sec", "fieldtype": "Section Break", "label": "Охирги 5 та харид",
         "insert_after": "item_name", "collapsible": 0},
        {"fieldname": "custom_oxirgi_xaridlar", "fieldtype": "HTML", "label": "Охирги харидлар",
         "insert_after": "custom_oxirgi_xarid_sec"},
    ]}, update=True)
