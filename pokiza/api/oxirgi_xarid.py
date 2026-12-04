"""Purchase Invoice tovar qatori (qalamcha bilan ochilgan forma) uchun: shu tovarning oxirgi 5 ta xaridi."""
import frappe
from frappe.utils import cint


@frappe.whitelist()
def oxirgi_xaridlar(item_code, joriy=None, limit=5):
    """Tasdiqlangan (qaytarish emas) xarid fakturalaridagi oxirgi narxlar, yangisi birinchi. joriy — ochiq faktura
    (o'zi ro'yxatga tushmasin)."""
    frappe.has_permission("Purchase Invoice", "read", throw=True)
    return frappe.db.sql("""
        SELECT p.name, p.posting_date, IFNULL(p.supplier_name, p.supplier) AS supplier, p.currency,
            i.qty, i.uom, i.rate, i.base_rate, i.base_amount
        FROM `tabPurchase Invoice Item` i
        INNER JOIN `tabPurchase Invoice` p ON p.name = i.parent
        WHERE p.docstatus = 1 AND p.is_return = 0 AND i.item_code = %(item)s AND p.name != %(joriy)s
        ORDER BY p.posting_date DESC, p.posting_time DESC, p.creation DESC, i.idx
        LIMIT %(limit)s
    """, {"item": item_code, "joriy": joriy or "", "limit": max(1, min(cint(limit) or 5, 5))}, as_dict=True)
