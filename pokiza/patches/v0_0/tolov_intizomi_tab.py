# «To'lov intizomi» — alohida tab (2026-12-13, egasi talabi).
#
# MUAMMO: bo'lim SKU jadvalidan ham, oylik maqsadlar jadvalidan ham
# pastda qolgan edi — kartochkani ochgan odam uni ko'rmasdi. Sabab:
# maydonlar uch bosqichda (uch xil patch bilan) qo'shilgani uchun
# `insert_after` zanjiri aralashib ketdi: «Qoldiq turi» va kelishuvlar
# jadvali eng oxirida, o'z bo'limidan uzilib qolgan.
#
# YECHIM: to'lov intizomiga tegishli HAMMA maydon «Kartochka» tabidan
# chiqarilib, yangi «To'lov intizomi» tabiga mantiqiy tartibda terildi.
# Yangi maydon qo'shilmaydi (bitta bo'lim sarlavhasidan tashqari) —
# faqat joylashuv va sarlavhalar o'zgaradi, ma'lumotga tegilmaydi.
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

PL = 2

FIELDS = {
    "Customer": [
        {
            "fieldname": "custom_tolov_tab", "fieldtype": "Tab Break",
            "label": "To'lov intizomi",
            "insert_after": "custom_oylik_maqsadlar",
        },
        {
            "fieldname": "custom_sotuv_nazorat_sec", "fieldtype": "Section Break",
            "label": "Sotuv nazorati",
            "insert_after": "custom_ish_kuniga_surish",
            "description": ("Chegaradan oshganda nima bo'lishi. Chegara: "
                            "«Limit» turida — qoldiq limiti; «Foiz» turida — "
                            "kelishuv bo'yicha qolishi mumkin summa."),
        },
    ],
}

# (fieldname, insert_after) — yangi tartib zanjiri
ZANJIR = [
    # «Kartochka» tabida qoladiganlar
    ("custom_bonus_foiz", "custom_karta_cb1"),
    ("custom_kartochka_sana", "custom_bonus_foiz"),
    ("custom_karta_qatorlar_sec", "custom_kartochka_sana"),
    ("custom_karta_qatorlar", "custom_karta_qatorlar_sec"),
    ("custom_karta_izoh", "custom_karta_qatorlar"),
    ("custom_karta_maqsad_sec", "custom_karta_izoh"),
    ("custom_oylik_maqsadlar", "custom_karta_maqsad_sec"),

    # yangi «To'lov intizomi» tabi
    ("custom_tolov_tab", "custom_oylik_maqsadlar"),
    ("custom_kelishuv_tarixi_sec", "custom_tolov_tab"),
    ("custom_kelishuv_tarixi_html", "custom_kelishuv_tarixi_sec"),

    ("custom_karta_nazorat_sec", "custom_kelishuv_tarixi_html"),
    ("custom_qoldiq_turi", "custom_karta_nazorat_sec"),
    ("custom_qoladigan_foiz", "custom_qoldiq_turi"),
    ("custom_limit_summa", "custom_qoladigan_foiz"),
    ("custom_tolov_sharti", "custom_limit_summa"),
    ("custom_karta_cb2", "custom_tolov_sharti"),
    ("custom_tolov_foiz", "custom_karta_cb2"),
    ("custom_tolov_kuni", "custom_tolov_foiz"),
    ("custom_davr_turi", "custom_tolov_kuni"),
    ("custom_davr_boshi_kuni", "custom_davr_turi"),
    ("custom_oldingi_tovar_sharti", "custom_davr_boshi_kuni"),

    ("custom_tolov_kunlari_sec", "custom_oldingi_tovar_sharti"),
    ("custom_tolov_kunlari", "custom_tolov_kunlari_sec"),
    ("custom_ish_kuniga_surish", "custom_tolov_kunlari"),

    ("custom_sotuv_nazorat_sec", "custom_ish_kuniga_surish"),
    ("custom_kredit_blok", "custom_sotuv_nazorat_sec"),
    ("custom_taqiq_sabab", "custom_kredit_blok"),
]

SARLAVHA = {
    "custom_karta_nazorat_sec": {
        "label": "Amaldagi shartlar (kelishuvdan avto to'ladi)",
        "description": ("Bu qiymatlar BUGUN amalda bo'lgan kelishuvdan "
                        "avto to'ladi va qo'lda tahrirlanmaydi. "
                        "O'zgartirish uchun tepadagi «To'lov kelishuvlari» "
                        "bo'limidan yangi kelishuv oching — o'tgan davrlar "
                        "eski qoida bilan qoladi."),
    },
    "custom_tolov_kunlari_sec": {
        "label": "To'lov kunlari (taqvim shu jadvaldan quriladi)",
        "description": ("Amaldagi kelishuvning nusxasi. Bo'sh bo'lsa "
                        "yuqoridagi «To'lov kuni» bo'yicha bitta sanaga "
                        "100% qo'yiladi."),
    },
    "custom_kelishuv_tarixi_sec": {
        "label": "To'lov kelishuvlari (muddat bo'yicha)",
        "collapsible": 0,
    },
}


# Kelishuvga ko'chadigan oxirgi ikki maydon: oldin ular kartada qo'lda
# turardi, ya'ni «kelishuvdan avto to'ladi» deb yozilgan bo'limda ikkita
# tahrirlanadigan maydon qolib ketardi — aynan shu chalkashlikni
# yo'qotamiz.
KOCHADI = (("custom_tolov_kuni", "tolov_kuni"),
           ("custom_oldingi_tovar_sharti", "oldingi_tovar_sharti"))


def execute():
    create_custom_fields(FIELDS, update=True, ignore_validate=True)

    for nom, mijoz in frappe.db.sql(
        """SELECT name, mijoz FROM `tabMijoz Tolov Kelishuvi`"""
    ):
        karta = frappe.db.get_value(
            "Customer", mijoz, [k for k, _v in KOCHADI], as_dict=True) or {}
        frappe.db.set_value(
            "Mijoz Tolov Kelishuvi", nom,
            {kel: karta.get(kar) or 0 for kar, kel in KOCHADI},
            update_modified=False)

    for kar, _kel in KOCHADI:
        if frappe.db.exists("Custom Field", "Customer-" + kar):
            frappe.db.set_value("Custom Field", "Customer-" + kar, "read_only", 1,
                                update_modified=False)

    for fieldname, keyin in ZANJIR:
        nom = "Customer-" + fieldname
        if frappe.db.exists("Custom Field", nom):
            frappe.db.set_value("Custom Field", nom, "insert_after", keyin,
                                update_modified=False)

    for fieldname, qiymat in SARLAVHA.items():
        nom = "Customer-" + fieldname
        if frappe.db.exists("Custom Field", nom):
            frappe.db.set_value("Custom Field", nom, qiymat,
                                update_modified=False)

    frappe.clear_cache(doctype="Customer")
