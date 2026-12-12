# To'lov taqvimi (2026-12-12, egasi talabi): mijoz bilan tuzilgan to'lov
# kelishuvining RAQAMLI shakli. Excel namunasi («Jonibek_tolov_namunasi»)
# va jahon amaliyoti (1C soglashenie grafigi + ERPNext Payment Schedule +
# SAP/NetSuite promise-to-pay) asosida.
#
# ASOSIY TUSHUNCHA: bu mijozlar «balance forward» (aylanma) hisobda —
# har to'lov aniq fakturaga emas, mijozning umumiy havzasiga tushadi
# («30% astatka qoladi», «100 mln turadi, qolganini yopasan»). ERPNext
# esa open-item'ga qurilgan, shuning uchun kelishuv shartlari shu yerda
# alohida saqlanadi.
#
# IKKI XIL FOIZ — aralashtirmaslik uchun:
#   custom_tolov_foiz      — YOPILADIGAN qism (70/30 dagi 70). Eski maydon,
#                            Kartochka Tahlili FIFO shkalasi shundan yuradi.
#   custom_qoladigan_foiz  — QOLADIGAN qism (70/30 dagi 30). Yangi maydon,
#                            Excel va mijoz bilan gaplashish tili shu.
# Ikkisi bir-birini to'ldiradi (100 − X) va events/customer.py da avto
# sinxron bo'ladi — ikkita haqiqat manbai bo'lib qolmasin.
#
# custom_limit_summa QAYTA ISHLATILADI (yangi maydon qo'shilmadi): oldin
# «faqat ma'lumot uchun» edi, endi «Limit» turidagi kelishuvning haqiqiy
# chegarasi va ERPNext native kredit limitiga sinxronlanadi.
#
# PERMLEVEL 2 — kartochka maydonlari darajasi (add_mijoz_karta_customer_fields).
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import flt

PL = 2

FIELDS = {
    "Customer": [
        # --- kelishuv turi -------------------------------------------------
        {
            "fieldname": "custom_qoldiq_turi", "fieldtype": "Select",
            "label": "Qoldiq turi", "options": "\nFoiz\nLimit",
            "insert_after": "custom_karta_nazorat_sec", "permlevel": PL,
            "in_standard_filter": 1,
            "description": (
                "<b>Foiz</b> — 70/30, 60/40, 50/50: davr savdosining shuncha "
                "foizi mijozda qoladi.<br>"
                "<b>Limit</b> — «senda 200 mln turadi, qolganini yopasan»."
            ),
        },
        {
            "fieldname": "custom_qoladigan_foiz", "fieldtype": "Percent",
            "label": "Qoladigan foiz (%)",
            "insert_after": "custom_qoldiq_turi", "permlevel": PL,
            "depends_on": "eval:doc.custom_qoldiq_turi=='Foiz'",
            "description": (
                "70/30 da 30, 60/40 da 40, 50/50 da 50. Faqat SHU DAVR "
                "savdosidan hisoblanadi. «Har oy yopiladigan qism» bilan "
                "avto sinxron: 30 ↔ 70."
            ),
        },
        # --- hisob davri ---------------------------------------------------
        {
            "fieldname": "custom_davr_turi", "fieldtype": "Select",
            "label": "Hisob davri", "options": "\nKalendar oy\nSiljuvchi davr",
            "insert_after": "custom_tolov_kuni", "permlevel": PL,
            "description": (
                "<b>Kalendar oy</b> — 1-sanadan oy oxirigacha.<br>"
                "<b>Siljuvchi davr</b> — 19.10–20.11 kabi: davr quyidagi "
                "kundan boshlanadi."
            ),
        },
        {
            "fieldname": "custom_davr_boshi_kuni", "fieldtype": "Int",
            "label": "Davr boshlanish kuni",
            "insert_after": "custom_davr_turi", "permlevel": PL,
            "depends_on": "eval:doc.custom_davr_turi=='Siljuvchi davr'",
            "description": "Masalan 19: davr 19-sanadan keyingi oyning 18-sanasigacha",
        },
        # --- to'lov kunlari jadvali ----------------------------------------
        {
            "fieldname": "custom_tolov_kunlari_sec", "fieldtype": "Section Break",
            "label": "To'lov kunlari (taqvim shu jadvaldan quriladi)",
            "insert_after": "custom_oldingi_tovar_sharti", "collapsible": 1,
            "description": (
                "Bo'sh qoldirilsa yuqoridagi «To'lov kuni» bo'yicha bitta "
                "sanaga 100% qo'yiladi. Bir necha sanaga bo'lish uchun "
                "qator qo'shing: 10-kun 50%, 25-kun 50%."
            ),
        },
        {
            "fieldname": "custom_tolov_kunlari", "fieldtype": "Table",
            "label": "To'lov kunlari", "options": "Mijoz Tolov Kuni",
            "insert_after": "custom_tolov_kunlari_sec", "permlevel": PL,
        },
        {
            "fieldname": "custom_ish_kuniga_surish", "fieldtype": "Check",
            "label": "Dam olish kuniga tushsa — oldinga surilsin",
            "insert_after": "custom_tolov_kunlari", "permlevel": PL,
            "description": "Yakshanbaga tushgan muddat shanbaga suriladi (1C naqshi)",
        },
        {
            "fieldname": "custom_kredit_blok", "fieldtype": "Check",
            "label": "Limitdan oshsa yangi schyotni bloklasin",
            "insert_after": "custom_ish_kuniga_surish", "permlevel": PL,
            "description": (
                "Yoqilsa «Qoldiq limiti» ERPNext kredit limitiga yoziladi: "
                "limitdan oshgan schyot/buyurtma saqlanmaydi, faqat kredit "
                "nazoratchisi roli ochadi."
            ),
        },
    ],
}


def execute():
    create_custom_fields(FIELDS, update=True, ignore_validate=True)

    # «Limit (so'm)» endi haqiqiy shart — nomi va izohi yangilanadi
    if frappe.db.exists("Custom Field", "Customer-custom_limit_summa"):
        frappe.db.set_value(
            "Custom Field", "Customer-custom_limit_summa",
            {
                "label": "Qoldiq limiti (so'm)",
                "depends_on": "eval:doc.custom_qoldiq_turi=='Limit'",
                "description": ("«Limit» turidagi kelishuvda mijozda doimiy "
                                "qolishi mumkin bo'lgan summa"),
            },
            update_modified=False,
        )

    # Mavjud 35 mijoz: tolov_foiz=70 turibdi -> qoldiq turi «Foiz», qoladigan 30
    for name, foiz, lim in frappe.db.sql(
        """SELECT name, IFNULL(custom_tolov_foiz, 0), IFNULL(custom_limit_summa, 0)
           FROM `tabCustomer`
           WHERE IFNULL(custom_qoldiq_turi, '') = ''
             AND (IFNULL(custom_tolov_foiz, 0) > 0
                  OR IFNULL(custom_limit_summa, 0) > 0)"""
    ):
        if flt(foiz) > 0:
            turi, qoladigan = "Foiz", max(0.0, 100.0 - flt(foiz))
        else:
            turi, qoladigan = "Limit", 0.0
        frappe.db.set_value("Customer", name, {
            "custom_qoldiq_turi": turi,
            "custom_qoladigan_foiz": qoladigan,
            # davr turi ko'rsatilmaganda kalendar oy (hozirgi hisobotlar shunday)
            "custom_davr_turi": "Kalendar oy",
        }, update_modified=False)

    frappe.clear_cache(doctype="Customer")
