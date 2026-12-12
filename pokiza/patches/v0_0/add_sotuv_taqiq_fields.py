# Sotuv nazorati: ogohlantirish vs taqiq (2026-12-12, egasi qarori).
#
# «Limitdan oshib ketsa hozircha cheklov qo'ymasin, ogohlantirish bo'lsin.
#  Va shunaqa ptichka bo'lsinki belgilangan mijozlarga sotish taqiqlansin,
#  qolganlariga faqat ogohlantirish chiqsin.»
#
# Mavjud `custom_kredit_blok` maydonining MA'NOSI kengaytiriladi (yangi
# maydon qo'shilmaydi — prodda allaqachon chiqib bo'lgan, hamma joyda 0):
#   oldin — «Limitdan oshsa yangi schyotni bloklasin», faqat «Limit» turida,
#           ERPNext'ning native kredit limitiga yozilardi;
#   endi  — «Chegaradan oshsa sotish TAQIQLANSIN», ikkala kelishuv turida,
#           nazorat pokiza/events/tolov_nazorat.py da.
#
# Native kredit limitidan voz kechildi: u doim bloklaydi va «kimgadir
# ogohlantirish, kimgadir taqiq» degan talabni bajara olmaydi.
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

PL = 2  # kartochka maydonlari darajasi

FIELDS = {
    "Customer": [
        {
            "fieldname": "custom_taqiq_sabab", "fieldtype": "Small Text",
            "label": "Taqiq sababi",
            "insert_after": "custom_kredit_blok", "permlevel": PL,
            "depends_on": "eval:doc.custom_kredit_blok",
            "description": ("Sotuvchiga ko'rinadigan izoh: nega bu mijozga "
                            "sotish to'xtatilgan"),
        },
    ],
}


def execute():
    create_custom_fields(FIELDS, update=True, ignore_validate=True)

    if frappe.db.exists("Custom Field", "Customer-custom_kredit_blok"):
        frappe.db.set_value(
            "Custom Field", "Customer-custom_kredit_blok",
            {
                "label": "Chegaradan oshsa sotish TAQIQLANSIN",
                "description": (
                    "<b>Bo'sh</b> — chegaradan oshganda faqat sariq "
                    "ogohlantirish chiqadi, schyot saqlanadi.<br>"
                    "<b>Belgilangan</b> — schyot/buyurtma umuman "
                    "saqlanmaydi.<br>"
                    "Chegara: «Limit» turida — qoldiq limiti; «Foiz» "
                    "turida — kelishuv bo'yicha qolishi mumkin summa."
                ),
                "depends_on": "",
            },
            update_modified=False,
        )

    frappe.clear_cache(doctype="Customer")
