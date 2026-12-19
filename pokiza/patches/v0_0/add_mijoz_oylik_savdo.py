"""Customer: «Shu oy savdosi» ustuni (2026-12-19, egasi talabi).

Mijozlar ro'yxatida joriy oydagi savdo summasi ko'rinib tursin. Frappe ustuni
bazadagi maydondan o'qiydi, shuning uchun maydon haqiqiy (Currency) — qiymatini
`pokiza.events.oylik_savdo` yozib boradi.

`in_list_view` — ro'yxatda standart ustun sifatida chiqsin; foydalanuvchi uni
ustun sozlamalaridan o'rnini almashtira oladi.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    create_custom_fields(
        {
            "Customer": [
                {
                    "fieldname": "custom_oylik_savdo",
                    "label": "Shu oy savdosi",
                    "fieldtype": "Currency",
                    "insert_after": "customer_group",
                    "read_only": 1,
                    "no_copy": 1,
                    "print_hide": 1,
                    "in_list_view": 1,
                    "allow_on_submit": 0,
                    "description": "Joriy oydagi sof savdo: qoralama + tasdiqlangan schyotlar, "
                                   "qaytarishlar ayirilgan. Har schyot saqlanganda va kuniga bir marta yangilanadi.",
                },
            ],
        },
        update=True,
    )
    frappe.clear_cache(doctype="Customer")

    # mavjud mijozlarga darhol joriy oy qiymati yozilsin — ustun bo'sh turmasin
    from pokiza.events.oylik_savdo import hammasi

    hammasi()
