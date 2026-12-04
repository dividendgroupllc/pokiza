# Mijoz Kartochkasi -> Customer ko'chirish, 1-qadam (2026-12-04, egasi qarori):
# Customer formasiga «Kartochka» tab va kartochkaning barcha maydonlari.
# Ma'lumot keyingi patch'da ko'chadi (move_kartochka_to_customer), eski
# doctype hamma narsa tekshirilgach alohida patch bilan o'chiriladi.
#
# PERMLEVEL 2: ERPNext Customer'da permlevel 1 ni o'zi ishlatadi (Sales User
# u darajada faqat o'qiydi), kartochkani esa Sales User ham tahrirlashi
# kerak — shuning uchun alohida 2-daraja. Yozish: sotuv/kassa rollari,
# o'qish: eski kartochka read-ro'yxati. Custom DocPerm matritsasi Customer'da
# allaqachon mavjud (standard nusxalangan), shuning uchun qator qo'shish
# xavfsiz (frappe-custom-docperm-tuzogi).
#
# custom_karta_holat'da ATAYLAB default yo'q: default bo'lsa har eski
# Customer birinchi saqlashda «holat o'zgardi» bo'lib, kartochka zanjiri
# (jurnal, narx sinxroni) bekorga yurardi.
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import add_permission, update_permission_property

PL = 2  # kartochka maydonlari darajasi

FIELDS = {
    "Customer": [
        {
            "fieldname": "custom_kartochka_tab", "fieldtype": "Tab Break",
            "label": "Kartochka", "insert_after": "customer_details",
        },
        {
            "fieldname": "custom_karta_holat", "fieldtype": "Select",
            "label": "Kartochka holati", "options": "\nQoralama\nTasdiqlangan",
            "insert_after": "custom_kartochka_tab", "permlevel": PL,
            "in_standard_filter": 1,
        },
        {
            "fieldname": "custom_hudud", "fieldtype": "Data", "label": "Hudud",
            "insert_after": "custom_karta_holat", "permlevel": PL,
        },
        {
            "fieldname": "custom_masul", "fieldtype": "Data", "label": "Mas'ul",
            "insert_after": "custom_hudud", "permlevel": PL,
        },
        {
            "fieldname": "custom_karta_cb1", "fieldtype": "Column Break",
            "insert_after": "custom_masul",
        },
        {
            "fieldname": "custom_tolov_sharti", "fieldtype": "Data",
            "label": "To'lov sharti (matn)",
            "insert_after": "custom_karta_cb1", "permlevel": PL,
            "description": "Faqat ma'lumot uchun — nazorat pastdagi raqamli maydonlardan yuradi",
        },
        {
            "fieldname": "custom_limit_summa", "fieldtype": "Currency",
            "label": "Limit (so'm)",
            "insert_after": "custom_tolov_sharti", "permlevel": PL,
            "description": "Hozircha faqat ma'lumot va ogohlantirish uchun — schyotni bloklamaydi",
        },
        {
            "fieldname": "custom_kartochka_sana", "fieldtype": "Date",
            "label": "Kartochka sanasi",
            "insert_after": "custom_limit_summa", "permlevel": PL,
        },
        {
            "fieldname": "custom_karta_qatorlar_sec", "fieldtype": "Section Break",
            "label": "SKU – Norma – Narx qatorlari",
            "insert_after": "custom_kartochka_sana",
        },
        {
            "fieldname": "custom_karta_qatorlar", "fieldtype": "Table",
            "label": "Qatorlar", "options": "Mijoz Kartochka Qatori",
            "insert_after": "custom_karta_qatorlar_sec", "permlevel": PL,
        },
        {
            "fieldname": "custom_karta_izoh", "fieldtype": "Small Text",
            "label": "Kartochka izohi",
            "insert_after": "custom_karta_qatorlar", "permlevel": PL,
        },
        {
            "fieldname": "custom_karta_nazorat_sec", "fieldtype": "Section Break",
            "label": "To'lov intizomi (nazorat)",
            "insert_after": "custom_karta_izoh",
            "description": ("Rahbar hisobotidagi \"Debitorlik\" va \"Nazoratdagi mijozlar\" "
                            "shu maydonlardan hisoblanadi. Yuqoridagi \"To'lov sharti\" "
                            "matni faqat ma'lumot uchun."),
        },
        {
            "fieldname": "custom_tolov_foiz", "fieldtype": "Percent",
            "label": "Har oy yopiladigan qism (%)",
            "insert_after": "custom_karta_nazorat_sec", "permlevel": PL,
            "description": ("70/30 kelishuvda 70: o'tgan oy tovarining shuncha foizi "
                            "to'lov kunigacha yopilishi shart. NAXT = 100"),
        },
        {
            "fieldname": "custom_tolov_kuni", "fieldtype": "Int",
            "label": "To'lov kuni (keyingi oyning sanasi)",
            "insert_after": "custom_tolov_foiz", "permlevel": PL,
            "description": "Masalan 10: oktabr tovari 10-noyabrgacha. NAXT = 0 (shu oy ichida)",
        },
        {
            "fieldname": "custom_karta_cb2", "fieldtype": "Column Break",
            "insert_after": "custom_tolov_kuni",
        },
        {
            "fieldname": "custom_oldingi_tovar_sharti", "fieldtype": "Check",
            "label": "Keyingi tovardan oldin oldingisini yopadi",
            "insert_after": "custom_karta_cb2", "permlevel": PL,
            "description": ("Nazoratdagi mijoz: yangi tovar olishdan oldin oldingi "
                            "tovar puli to'liq yopilishi kerak"),
        },
        {
            "fieldname": "custom_karta_maqsad_sec", "fieldtype": "Section Break",
            "label": "Oylik maqsadlar", "collapsible": 1,
            "insert_after": "custom_oldingi_tovar_sharti",
            "description": "Oylik mijoz hisobotining \"Keyingi oy maqsadi\" bo'limi shu jadvaldan olinadi.",
        },
        {
            "fieldname": "custom_oylik_maqsadlar", "fieldtype": "Table",
            "label": "Maqsadlar", "options": "Mijoz Oylik Maqsad",
            "insert_after": "custom_karta_maqsad_sec", "permlevel": PL,
        },
    ],
}

# Eski kartochka rol matritsasi aynan (mijoz_kartochkasi.json dan):
# yozish — SM (admin baribir cheklanmaydi), Sales Manager, Sales User, kassa;
# investor eski kartochkada yozardi, lekin Customer'da level-0 write'i yo'q —
# baribir saqlay olmasdi; unga o'qish beriladi (ongli qaror, egasiga aytilgan).
# Sales Master Manager Customer'ning to'liq egasi — bonusni avval ham
# tahrirlardi, chetda qolmasin.
YOZADI = ("Sales Manager", "Sales Master Manager", "Sales User", "kassa")
OQIYDI = ("investor", "Accounts Manager", "Sotuv")


def execute():
    create_custom_fields(FIELDS, update=True, ignore_validate=True)

    # custom_bonus_foiz endi kartochkaning «umumiy bonusi» — tab ichiga ko'chadi
    frappe.db.set_value(
        "Custom Field", "Customer-custom_bonus_foiz",
        {"insert_after": "custom_tolov_sharti", "permlevel": PL},
        update_modified=False,
    )

    for rol in YOZADI + OQIYDI:
        if not frappe.db.exists("Role", rol):
            continue
        add_permission("Customer", rol, permlevel=PL)  # read=1 qator
        if rol in YOZADI:
            update_permission_property("Customer", rol, PL, "write", 1)

    frappe.clear_cache(doctype="Customer")
