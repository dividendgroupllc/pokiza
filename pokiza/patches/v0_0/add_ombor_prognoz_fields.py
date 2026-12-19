"""Item: ombor zakaz prognozi uchun mahsulotga xos muddatlar (2026-12-18, omborchi dashboardi).

ERPNext'ning o'z `lead_time_days` / `safety_stock` maydonlari bu bazada hech qayerda
to'ldirilmagan va Item Reorder ham sozlanmagan, shuning uchun prognoz o'z maydonlarini
ishlatadi — qiymati kun hisobida, bo'sh bo'lsa hisobotdagi umumiy standart qo'llanadi.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    create_custom_fields(
        {
            "Item": [
                {
                    "fieldname": "custom_ombor_prognoz_sec",
                    "fieldtype": "Section Break",
                    "label": "Zakaz prognozi",
                    "insert_after": "stock_uom",
                    "collapsible": 1,
                },
                {
                    "fieldname": "custom_yetkazish_kuni",
                    "label": "Yetkazib berish muddati (kun)",
                    "fieldtype": "Int",
                    "insert_after": "custom_ombor_prognoz_sec",
                    "non_negative": 1,
                    "description": "Zakaz berilgandan tovar kelguncha. Bo'sh — hisobotdagi umumiy standart.",
                },
                {
                    "fieldname": "custom_zaxira_kuni",
                    "label": "Xavfsizlik zaxirasi (kun)",
                    "fieldtype": "Int",
                    "insert_after": "custom_yetkazish_kuni",
                    "non_negative": 1,
                    "description": "Yetkazish muddati ustiga qo'shiladigan zaxira. Bo'sh — umumiy standart.",
                },
                {
                    "fieldname": "custom_prognozdan_chiqar",
                    "label": "Zakaz prognoziga kirmasin",
                    "fieldtype": "Check",
                    "insert_after": "custom_zaxira_kuni",
                    "description": "Bir martalik yoki to'xtatilgan mahsulot — omborchi ro'yxatida chiqmaydi.",
                },
            ],
        },
        update=True,
    )
    frappe.clear_cache(doctype="Item")
