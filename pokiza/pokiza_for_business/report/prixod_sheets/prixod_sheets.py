# Copyright (c) 2026, Sardorbek and contributors
# For license information, please see license.txt
"""Prixod Sheets — xarid (Purchase Invoice) qatorlari jadvali, Jazira app'dagi shu nomli hisobot mantiqi.

Pokiza farqi:
- Narx va summa har doim SO'MDA (base_rate / base_amount): xaridlarning bir qismi dollarda kiritiladi, ularni
  asl valyutada qo'shib bo'lmaydi. Dollar xarid uchun «Валюта» va asl valyutadagi summa alohida ustunda.
- O'lchov birliklari har xil (кг, шт, мт) — УОМ ustuni; ЖАМИ'da miqdor faqat bitta birlik bo'lsa yig'iladi.
- Barcha filtrlar ko'p tanlovli; «Ҳолат» — Тасдиқланган / Қоралама (standart: Тасдиқланган).
"""
import json

import frappe
from frappe import _
from frappe.utils import flt, getdate

HOLAT = {"Тасдиқланган": 1, "Қоралама": 0}
HOLAT_NOMI = {v: k for k, v in HOLAT.items()}


def execute(filters=None):
    filters = filters or {}
    validate_filters(filters)
    return get_columns(), get_data(filters)


def validate_filters(filters):
    if not filters.get("from_date") or not filters.get("to_date"):
        frappe.throw(_("Сана оралиғи мажбурий (from_date / to_date)"))
    if getdate(filters["from_date"]) > getdate(filters["to_date"]):
        frappe.throw(_("Бошланиш санаси тугаш санасидан катта бўлиши мумкин эмас"))


def royxat(v):
    """MultiSelectList qiymati: list, JSON matn yoki bitta qiymat -> list."""
    if not v:
        return []
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            v = [v]
    return [x for x in (v if isinstance(v, (list, tuple)) else [v]) if x]


def umumiy_shartlar(filters, alias, params):
    """Sana, holat (standart: Тасдиқланган), kompaniya — Prixod va Prodaja uchun bir xil."""
    holatlar = [HOLAT[h] for h in royxat(filters.get("holat")) if h in HOLAT] or [1]
    params.update({"from_date": filters["from_date"], "to_date": filters["to_date"], "holatlar": tuple(holatlar)})
    sh = [f"{alias}.docstatus IN %(holatlar)s", f"{alias}.posting_date BETWEEN %(from_date)s AND %(to_date)s"]
    if royxat(filters.get("company")):
        sh.append(f"{alias}.company IN %(company)s")
        params["company"] = tuple(royxat(filters["company"]))
    return sh


def guruh_sharti(maydon, guruhlar, params):
    """Tanlangan guruh(lar) va ularning barcha ichki guruhlari (Сотув махсулотлари -> Сосиски, ...)."""
    params["item_group"] = tuple(guruhlar)
    return f"""{maydon} IN (SELECT c.name FROM `tabItem Group` c JOIN `tabItem Group` p
        ON c.lft >= p.lft AND c.rgt <= p.rgt WHERE p.name IN %(item_group)s)"""


def get_columns():
    return [
        {"fieldname": "posting_date", "label": _("Сана"), "fieldtype": "Date", "width": 100},
        {"fieldname": "holat", "label": _("Ҳолат"), "fieldtype": "Data", "width": 105},
        {"fieldname": "supplier", "label": _("Етказиб берувчи"), "fieldtype": "Data", "width": 180},
        {"fieldname": "item_name", "label": _("Товар номи"), "fieldtype": "Data", "width": 240},
        {"fieldname": "qty", "label": _("Миқдор"), "fieldtype": "Float", "width": 100, "precision": 3},
        {"fieldname": "uom", "label": _("УОМ"), "fieldtype": "Data", "width": 60},
        {"fieldname": "rate", "label": _("Нархи"), "fieldtype": "Currency", "width": 120},
        {"fieldname": "amount", "label": _("Суммаси"), "fieldtype": "Currency", "width": 140},
        {"fieldname": "currency", "label": _("Валюта"), "fieldtype": "Data", "width": 70},
        {"fieldname": "amount_valyuta", "label": _("Сумма (валюта)"), "fieldtype": "Float", "width": 110, "precision": 2},
        {"fieldname": "item_group", "label": _("Тип"), "fieldtype": "Data", "width": 110},
        {"fieldname": "company", "label": _("Компания"), "fieldtype": "Link", "options": "Company", "width": 110},
        {"fieldname": "purchase_invoice", "label": _("Ҳужжат"), "fieldtype": "Link", "options": "Purchase Invoice", "width": 170},
    ]


def get_data(filters):
    params = {"som": frappe.get_cached_value("Company", (royxat(filters.get("company")) or [frappe.defaults.get_user_default("Company")])[0],
                                            "default_currency") or "UZS"}
    conditions = umumiy_shartlar(filters, "pi", params)
    if royxat(filters.get("supplier")):
        conditions.append("pi.supplier IN %(supplier)s")
        params["supplier"] = tuple(royxat(filters["supplier"]))
    if royxat(filters.get("item_group")):
        conditions.append(guruh_sharti("pii.item_group", royxat(filters["item_group"]), params))

    rows = frappe.db.sql(f"""
        SELECT pi.name AS purchase_invoice, pi.posting_date, pi.docstatus, pi.company,
            IFNULL(pi.supplier_name, pi.supplier) AS supplier,
            pii.item_name, pii.qty, pii.uom, pii.base_rate AS rate, pii.base_amount AS amount, pii.item_group,
            pi.currency, IF(pi.currency = %(som)s, NULL, pii.amount) AS amount_valyuta
        FROM `tabPurchase Invoice Item` pii
        INNER JOIN `tabPurchase Invoice` pi ON pi.name = pii.parent
        WHERE {" AND ".join(conditions)}
        ORDER BY pi.posting_date, pi.name, pii.idx
    """, params, as_dict=True)

    for r in rows:
        r["holat"] = HOLAT_NOMI.get(r.pop("docstatus"))
    if rows:
        uomlar = {r.uom for r in rows}
        rows.append({
            "item_name": _("ЖАМИ"),
            "qty": sum(flt(r.qty) for r in rows) if len(uomlar) == 1 else None,
            "uom": next(iter(uomlar)) if len(uomlar) == 1 else None,
            "amount": sum(flt(r.amount) for r in rows),
            "is_total": 1,
        })
    return rows
