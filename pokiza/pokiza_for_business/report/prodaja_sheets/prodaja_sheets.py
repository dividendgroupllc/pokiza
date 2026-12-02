# Copyright (c) 2026, Sardorbek and contributors
# For license information, please see license.txt
"""Prodaja Sheets — sotuv (Sales Invoice) qatorlari: narx, tannarx, ustama, marja. Jazira app'dagi shu nomli
hisobot mantiqi.

Pokiza farqi:
- Tannarx `incoming_rate` dan EMAS, ombor yozuvidan (Stock Ledger Entry, shu faktura qatori): Pokiza'da
  incoming_rate 2026-06..08 da bo'sh, sentabrda noaniq; ombor yozuvi qayta hisoblashdan keyin har oy aniq.
  Ombor yozuvi yo'q tasdiqlangan qator (update_stock=0) — 0, buxgalteriyadagidek.
- УОМ ustuni (кг / шт); ЖАМИ'da miqdor faqat bitta birlik bo'lsa yig'iladi.
- Тип filtri ichki guruhlarni ham qamraydi. Филиал yo'q (Pokiza bitta kompaniya).
- Barcha filtrlar ko'p tanlovli; «Ҳолат» — Тасдиқланган / Қоралама (standart: Тасдиқланган). Qoralamada ombor
  yozuvi yo'q — tannarx tovarning hozirgi ombor bahosi (Bin.valuation_rate) bo'yicha taxminiy.
- Marja bonusdan OLDIN (bonus alohida Journal Entry bilan yoziladi).
"""
import frappe
from frappe import _
from frappe.utils import flt, getdate

from pokiza.pokiza_for_business.report.prixod_sheets.prixod_sheets import (
    HOLAT_NOMI,
    guruh_sharti,
    royxat,
    umumiy_shartlar,
    validate_filters,
)


def execute(filters=None):
    filters = filters or {}
    validate_filters(filters)
    return get_columns(), get_data(filters)


def get_columns():
    return [
        {"fieldname": "posting_date", "label": _("Сана"), "fieldtype": "Date", "width": 95},
        {"fieldname": "holat", "label": _("Ҳолат"), "fieldtype": "Data", "width": 105},
        {"fieldname": "item_name", "label": _("Номланиши"), "fieldtype": "Data", "width": 220},
        {"fieldname": "qty", "label": _("Сони"), "fieldtype": "Float", "width": 80, "precision": 3},
        {"fieldname": "uom", "label": _("УОМ"), "fieldtype": "Data", "width": 60},
        {"fieldname": "rate", "label": _("Нарх"), "fieldtype": "Currency", "width": 110},
        {"fieldname": "amount", "label": _("Сумма"), "fieldtype": "Currency", "width": 130},
        {"fieldname": "customer", "label": _("Клиент"), "fieldtype": "Data", "width": 150},
        {"fieldname": "item_group", "label": _("Тип"), "fieldtype": "Data", "width": 120},
        {"fieldname": "cost_rate", "label": _("СС товар"), "fieldtype": "Currency", "width": 110},
        {"fieldname": "cost_amount", "label": _("СС Сумма"), "fieldtype": "Currency", "width": 130},
        {"fieldname": "markup", "label": _("Наценка"), "fieldtype": "Percent", "width": 100},
        {"fieldname": "margin", "label": _("Маржа"), "fieldtype": "Percent", "width": 100},
        {"fieldname": "remarks", "label": _("Изоҳ"), "fieldtype": "Data", "width": 150},
        {"fieldname": "sales_invoice", "label": _("Ҳужжат"), "fieldtype": "Link", "options": "Sales Invoice", "width": 150},
    ]


def get_data(filters):
    params = {}
    conditions = umumiy_shartlar(filters, "si", params)
    if royxat(filters.get("customer")):
        conditions.append("si.customer IN %(customer)s")
        params["customer"] = tuple(royxat(filters["customer"]))
    if royxat(filters.get("item_group")):
        conditions.append(guruh_sharti("sii.item_group", royxat(filters["item_group"]), params))
    where = " AND ".join(conditions)

    rows = frappe.db.sql(f"""
        SELECT si.posting_date, si.docstatus, sii.item_name, sii.qty, sii.uom, sii.stock_qty, sii.base_rate AS rate, sii.base_amount AS amount,
            IFNULL(si.customer_name, si.customer) AS customer, sii.item_group,
            sii.incoming_rate, sle.svd, si.remarks, sii.parent AS sales_invoice,
            (SELECT b.valuation_rate FROM `tabBin` b WHERE b.item_code = sii.item_code AND b.warehouse = sii.warehouse) AS bin_rate
        FROM `tabSales Invoice Item` sii
        INNER JOIN `tabSales Invoice` si ON si.name = sii.parent
        LEFT JOIN (
            SELECT voucher_detail_no, SUM(stock_value_difference) AS svd
            FROM `tabStock Ledger Entry`
            WHERE is_cancelled = 0 AND voucher_type = 'Sales Invoice'
              AND posting_date BETWEEN %(from_date)s AND %(to_date)s
            GROUP BY voucher_detail_no
        ) sle ON sle.voucher_detail_no = sii.name
        WHERE {where}
        ORDER BY si.posting_date, si.name, sii.idx
    """, params, as_dict=True)

    data = []
    tot_amount = tot_cost = tot_qty = 0.0
    uomlar = set()
    for r in rows:
        amount = flt(r.amount)
        # ombor yozuvidagi chiqim qiymati (sotuvda manfiy, qaytarishda musbat) -> tannarx
        if r.svd is not None:
            cost_amount = -flt(r.svd)
        elif r.docstatus == 0:  # qoralama: ombor yozuvi hali yo'q — hozirgi ombor bahosi bo'yicha taxminiy
            cost_amount = flt(r.incoming_rate or r.bin_rate) * flt(r.stock_qty)
        else:  # tasdiqlangan, lekin ombor harakatisiz faktura — buxgalteriyada tannarx yozilmagan: 0
            cost_amount = 0.0
        cost_rate = cost_amount / flt(r.qty) if flt(r.qty) else 0
        profit = amount - cost_amount
        tot_amount += amount
        tot_cost += cost_amount
        tot_qty += flt(r.qty)
        uomlar.add(r.uom)
        data.append({
            "posting_date": r.posting_date,
            "holat": HOLAT_NOMI.get(r.docstatus),
            "item_name": r.item_name,
            "qty": flt(r.qty),
            "uom": r.uom,
            "rate": flt(r.rate),
            "amount": amount,
            "customer": r.customer,
            "item_group": r.item_group,
            "cost_rate": cost_rate,
            "cost_amount": cost_amount,
            "markup": (profit / cost_amount * 100) if cost_amount else None,
            "margin": (profit / amount * 100) if amount else None,
            "remarks": r.remarks if (r.remarks or "").strip() not in ("No Remarks", "") else None,
            "sales_invoice": r.sales_invoice,
        })

    if data:
        t_profit = tot_amount - tot_cost
        data.append({
            "item_name": _("ЖАМИ"),
            "qty": tot_qty if len(uomlar) == 1 else None,
            "uom": next(iter(uomlar)) if len(uomlar) == 1 else None,
            "amount": tot_amount,
            "cost_amount": tot_cost,
            "markup": (t_profit / tot_cost * 100) if tot_cost else None,
            "margin": (t_profit / tot_amount * 100) if tot_amount else None,
            "is_total": 1,
        })
    return data
