"""Hujjat vaqtini avtomatik qo'yish (egasi 2026-12-05).

Hujjat kim tomonidan va qachon submit qilinmasin, SANA hujjatdagidek qoladi
(kim qaysi kunga kiritgan bo'lsa), VAQT esa kun ichidagi tartibga qarab
avtomatik qo'yiladi:

    Purchase Invoice (xomashyo keldi)        09:00
    Farsh ishlab chiqarish (Manufacture)     11:00
    GP ishlab chiqarish / qadoqlash          14:00
    Sales Invoice (sotuv)                    17:00

Shunda bir kun ichidagi ombor harakatlari doim to'g'ri ketma-ketlikda
yuradi: avval kirim, keyin farsh, keyin qadoqlash, oxirida sotuv (minus
qoldiq va noto'g'ri tannarx chiqmaydi).

set_posting_time=1 qo'yiladi: aks holda ERPNext validate'da sanani ham
bugungi kunga almashtirib yuboradi (transaction_base.validate_posting_time).

Farsh / GP ajratish "Ishlab Chiqarish Hisoboti" bilan bir xil: Production
Entry'dan yaratilgan yoki chiqqan mahsuloti norma guruhida (Фарш, Готовый
продукт) bo'lgan Manufacture — farsh; qolgan Manufacture — GP (qadoqlash).
Repack, Material Receipt/Issue va boshqa turlarga tegilmaydi.
"""

import frappe

VAQT_PI = "09:00:00"
VAQT_FARSH = "11:00:00"
VAQT_GP = "14:00:00"
VAQT_SI = "17:00:00"


def _qoy(doc, vaqt):
    # before_validate faqat qoralamani saqlash va submit paytida chaqiriladi (submitdan keyingi
    # o'zgartirish / bekor qilishda emas) — shuning uchun tasdiqlangan hujjat vaqti o'zgarmaydi
    if doc.docstatus == 2 or not doc.get("posting_date"):
        return
    doc.set_posting_time = 1
    doc.posting_time = vaqt


def purchase_invoice(doc, method=None):
    _qoy(doc, VAQT_PI)


def sales_invoice(doc, method=None):
    _qoy(doc, VAQT_SI)


def _norma_guruhlari():
    from pokiza.guruhlar import NORMA_GURUHLAR

    return set(frappe.db.sql_list("""SELECT c.name FROM `tabItem Group` c JOIN `tabItem Group` p
        ON c.lft >= p.lft AND c.rgt <= p.rgt WHERE p.name IN %s""", (tuple(NORMA_GURUHLAR),)))


def farshmi(doc):
    if doc.get("custom_production_entry"):
        return True
    chiqqan = [r.item_code for r in doc.items if r.t_warehouse and not r.s_warehouse and r.item_code]
    if not chiqqan:
        return False
    guruhlar = {frappe.get_cached_value("Item", i, "item_group") for i in chiqqan}
    return bool(guruhlar & _norma_guruhlari())


def stock_entry(doc, method=None):
    if (doc.get("stock_entry_type") or doc.get("purpose")) != "Manufacture":
        return
    _qoy(doc, VAQT_FARSH if farshmi(doc) else VAQT_GP)
