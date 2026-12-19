# Copyright (c) 2026, Sardorbek and contributors
# For license information, please see license.txt

"""Ombor buyurtma prognozi — omborchining kunlik ish ro'yxati.

Savollar: qaysi mahsulot kam qolgan, qaysi biri necha kundan keyin tugaydi, bugun
nimani va qancha zakaz qilish kerak. Hisob mantig'i `pokiza.ombor.prognoz` da —
shu hisobot ham, har kungi bildirishnoma ham aynan bir xil raqamni ko'rsatishi uchun.
"""

import frappe
from frappe import _

from pokiza.ombor import prognoz


def execute(filters=None):
    filters = frappe._dict(filters or {})

    rows = prognoz.hisobla(
        warehouse=filters.get("warehouse"),
        item_group=filters.get("item_group"),
        davr_kun=filters.get("davr_kun") or prognoz.DAVR_KUN,
        yetkazish_kun=filters.get("yetkazish_kun") or prognoz.YETKAZISH_KUN,
        zaxira_kun=filters.get("zaxira_kun") or prognoz.ZAXIRA_KUN,
        qoplash_kun=filters.get("qoplash_kun") or prognoz.QOPLASH_KUN,
    )

    # kartochkalar har doim TO'LIQ manzaradan hisoblanadi: «faqat zakaz kerak» filtri
    # jadvalni qisqartiradi, lekin «yetarli 107 ta» raqami yo'qolib qolmasin
    hammasi = rows
    if filters.get("faqat_zakaz"):
        rows = [r for r in rows if r["holat"] in prognoz.OGOHLANTIRISH_HOLATLARI]

    data = [
        {
            "item_code": r["item_code"],
            "item_name": r["item_name"],
            "item_group": r["item_group"],
            "warehouse": r["warehouse"],
            "holat": f"{r['belgi']} {r['holat_nom']}",
            "qoldiq": r["qoldiq"],
            "stock_uom": r["stock_uom"],
            "kunlik": r["kunlik"],
            "tendensiya": r["tendensiya"],
            "yetadi": r["yetadi"],
            "nuqta": r["nuqta"],
            "zakaz": r["zakaz"],
            "yetkazish_kun": r["yetkazish_kun"],
            "oxirgi_xarid": r["oxirgi_xarid"],
            "oxirgi_narx": r["oxirgi_narx"],
            "postavshik": r["postavshik"],
            "summa": r["summa"],
            # formatter uchun (ustunda ko'rinmaydi)
            "holat_kodi": r["holat"],
        }
        for r in rows
    ]

    # Frappe script report tartibi: columns, data, message, chart, report_summary
    return _ustunlar(), data, None, _diagramma(rows), _xulosa(hammasi)


def _ustunlar():
    return [
        {"fieldname": "item_code", "label": _("Mahsulot"), "fieldtype": "Link", "options": "Item", "width": 230},
        {"fieldname": "holat", "label": _("Holat"), "fieldtype": "Data", "width": 130},
        {"fieldname": "qoldiq", "label": _("Qoldiq"), "fieldtype": "Float", "width": 100, "precision": 2},
        {"fieldname": "stock_uom", "label": _("Birlik"), "fieldtype": "Data", "width": 70},
        {"fieldname": "kunlik", "label": _("Kunlik sarf"), "fieldtype": "Float", "width": 100, "precision": 2},
        {"fieldname": "tendensiya", "label": _("Tendensiya %"), "fieldtype": "Float", "width": 110, "precision": 0},
        {"fieldname": "yetadi", "label": _("Yetadi (kun)"), "fieldtype": "Float", "width": 105, "precision": 1},
        {"fieldname": "zakaz", "label": _("Zakaz qilish"), "fieldtype": "Float", "width": 115, "precision": 2},
        {"fieldname": "summa", "label": _("Taxminiy summa"), "fieldtype": "Currency", "width": 130},
        {"fieldname": "postavshik", "label": _("Postavshik"), "fieldtype": "Data", "width": 170},
        {"fieldname": "oxirgi_xarid", "label": _("Oxirgi xarid"), "fieldtype": "Date", "width": 110},
        {"fieldname": "oxirgi_narx", "label": _("Oxirgi narx"), "fieldtype": "Currency", "width": 120},
        {"fieldname": "nuqta", "label": _("Zakaz nuqtasi"), "fieldtype": "Float", "width": 120, "precision": 2},
        {"fieldname": "yetkazish_kun", "label": _("Yetkazish (kun)"), "fieldtype": "Int", "width": 120},
        {"fieldname": "item_group", "label": _("Guruh"), "fieldtype": "Link", "options": "Item Group", "width": 150},
        {"fieldname": "warehouse", "label": _("Ombor"), "fieldtype": "Link", "options": "Warehouse", "width": 150},
    ]


def _xulosa(rows):
    """Hisobot tepasidagi kartochkalar — omborchi birinchi shu raqamlarni ko'radi."""
    sanoq = {k: 0 for k in prognoz.HOLATLAR}
    for r in rows:
        sanoq[r["holat"]] += 1
    shoshilinch = sanoq["tugagan"] + sanoq["shoshilinch"]
    zakaz_summa = sum(r["summa"] for r in rows if r["holat"] in prognoz.OGOHLANTIRISH_HOLATLARI)
    return [
        {"label": _("🔴 Shoshilinch"), "value": shoshilinch, "indicator": "Red" if shoshilinch else "Green"},
        {"label": _("🟠 Zakaz kerak"), "value": sanoq["zakaz"], "indicator": "Orange" if sanoq["zakaz"] else "Green"},
        {"label": _("🟡 Kuzatuv"), "value": sanoq["kuzatuv"], "indicator": "Yellow"},
        {"label": _("🟢 Yetarli"), "value": sanoq["yetarli"], "indicator": "Green"},
        {"label": _("Zakaz summasi"), "value": zakaz_summa, "datatype": "Currency", "indicator": "Blue"},
    ]


def _diagramma(rows):
    """Eng shoshilinch 10 ta: qoldiq necha kunga yetadi."""
    eng = [r for r in rows if r["yetadi"] is not None][:10]
    if not eng:
        return None
    return {
        "data": {
            "labels": [r["item_name"][:24] for r in eng],
            "datasets": [{"name": _("Yetadi (kun)"), "values": [r["yetadi"] for r in eng]}],
        },
        "type": "bar",
        "colors": ["#c0392b"],
        "barOptions": {"spaceRatio": 0.4},
    }
