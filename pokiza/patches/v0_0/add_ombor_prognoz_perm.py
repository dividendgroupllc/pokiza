"""«Ombor» roliga Bin ustida read + report ruxsati (2026-12-18).

`query_report.run` hisobotning ro'yxatidagi roldan tashqari ref_doctype ustida ham
read+report ruxsatini talab qiladi (add_stock_balance_roles dagi 2-shart bilan bir xil
sabab). Bin'da «Ombor» roli umuman yo'q edi — shuning uchun omborchi na yangi «Ombor
Buyurtma Prognozi» ni, na mavjud «Ombor Qoldigi Fakt» ni ocholmasdi.

Bin — faqat joriy miqdor keshi (pul yo'q), shuning uchun ombor/ishlab chiqarish
rollariga ochilishi xavfsiz.
"""

import frappe
from frappe.permissions import add_permission, update_permission_property

ROLLAR = ("Ombor", "Manufacturing Manager", "System Manager")


def execute():
    for rol in ROLLAR:
        if not frappe.db.exists("Role", rol):
            continue
        if not frappe.db.exists("Custom DocPerm", {"parent": "Bin", "role": rol}):
            add_permission("Bin", rol)
        update_permission_property("Bin", rol, 0, "read", 1)
        update_permission_property("Bin", rol, 0, "report", 1)
    frappe.clear_cache()
