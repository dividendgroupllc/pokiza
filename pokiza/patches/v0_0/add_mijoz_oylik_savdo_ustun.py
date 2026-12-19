"""«Shu oy savdosi» ustuni Customer ro'yxatida haqiqatan ko'rinsin (2026-12-19).

Maydondagi `in_list_view` faqat ustunlar ALOHIDA sozlanmagan doctype'da ishlaydi:
`list_view.js` avval `List View Settings.fields` ni o'qiydi, u bor bo'lsa
`in_list_view` e'tiborga olinmaydi. Customer ro'yxatidagi ustunlar (Telefon raqam,
Bonus foizi, To'lov sharti) aynan shunday qo'lda sozlangan — shuning uchun yangi
maydon o'z-o'zidan chiqmaydi.

Shu sababli ustun mavjud ro'yxatga QO'SHILADI, almashtirilmaydi: foydalanuvchi
tanlagan ustunlar va ularning tartibi saqlanib qoladi.

Sozlama umuman bo'lmasa — hech narsa yaratilmaydi: u holda `in_list_view` o'zi
ishlaydi va bu yerda sun'iy sozlama yasash foydalanuvchi tanlovini qotirib qo'yardi.
"""

import json

import frappe
from frappe.utils import cint

MAYDON = "custom_oylik_savdo"
NOM = "Shu oy savdosi"
# Subject + Tag + Status ustunlari ham `total_fields` chegarasiga kiradi (list_view.js)
XIZMAT_USTUN = 3
# total_fields — Select, ruxsat etilgan qiymatlar "4".."10" (MATN sifatida saqlanadi)
MIN_USTUN = 4
MAX_USTUN = 10


def execute():
    if not frappe.db.exists("List View Settings", "Customer"):
        return  # sozlama yo'q — in_list_view o'zi yetarli

    doc = frappe.get_doc("List View Settings", "Customer")
    try:
        fields = json.loads(doc.fields or "[]")
    except ValueError:
        return  # buzuq JSON — tegmaymiz

    if any(f.get("fieldname") == MAYDON for f in fields):
        return  # allaqachon bor

    fields.append({"fieldname": MAYDON, "label": NOM})
    doc.fields = json.dumps(fields)

    # yangi ustun chegaradan tashqarida qolib ketmasin (faqat oshiramiz, kamaytirmaymiz)
    kerak = max(MIN_USTUN, min(MAX_USTUN, len(fields) + XIZMAT_USTUN))
    if cint(doc.total_fields) < kerak:
        doc.total_fields = str(kerak)  # Select — matn kutadi

    doc.save(ignore_permissions=True)
    frappe.clear_cache(doctype="Customer")
