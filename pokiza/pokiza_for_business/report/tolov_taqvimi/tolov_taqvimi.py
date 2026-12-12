# Copyright (c) 2026, Sardorbek and contributors
# For license information, please see license.txt

"""To'lov Taqvimi — mijozlardan qaysi hafta qancha pul kelishi.

Uch ko'rinish («Кўриниш» filtri, Akt Sverka / Kartochka Tahlili naqshi):

  * Oylik nazorat — Excel «Oylik nazorat» varag'ining aynan o'zi:
    mijozga bitta qator, davr → boshlang'ich qarz → savdo → bonus →
    qolishi mumkin → yopish rejasi → bergan → yana berishi kerak →
    haftalik ustunlar → sanasiz qism → muddati o'tgan.
  * Haftalik kalendar — pul oqimi prognozi: faqat sana va summa
    ustunlari, pastdagi JAMI qatori «shu hafta qancha pul kiradi»
    degan javob (postavshiklarga to'lov rejasi shundan tuziladi).
  * Muddati o'tgan — prostrochka ro'yxati: eng ko'p kechikkandan
    boshlab, eskalatsiya darajasi bilan.

Hisob pokiza/api/tolov_taqvimi.py da — bu yerda faqat ko'rsatish.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from pokiza.api.tolov_taqvimi import BARDOSHLIK, daraja, hisobla


def execute(filters=None):
    filters = frappe._dict(filters or {})
    korinish = filters.get("korinish") or "Oylik nazorat"
    qatorlar, hafta_royxati = hisobla(filters)

    if korinish == "Haftalik kalendar":
        return _haftalik(qatorlar, hafta_royxati)
    if korinish == "Muddati o'tgan":
        return _prostrochka(qatorlar)
    return _oylik(qatorlar, hafta_royxati, filters)


# --------------------------------------------------------------- umumiy

def _mijoz_ustuni():
    return {"label": _("Mijoz"), "fieldname": "mijoz", "fieldtype": "Link",
            "options": "Customer", "width": 220}


def _pul(label, fieldname, width=140):
    return {"label": label, "fieldname": fieldname, "fieldtype": "Currency",
            "width": width}


def _hafta_ustunlari(hafta_royxati):
    return [_pul(nom, "w%d" % i, 130)
            for i, (nom, _f, _t) in enumerate(hafta_royxati)]


def _hafta_qiymatlari(q, hafta_royxati):
    return {"w%d" % i: q.haftalar.get(nom, 0.0)
            for i, (nom, _f, _t) in enumerate(hafta_royxati)}


# -------------------------------------------------------- 1. Oylik nazorat

def _oylik(qatorlar, hafta_royxati, filters):
    ustunlar = [
        _mijoz_ustuni(),
        {"label": _("Davr boshi"), "fieldname": "davr_boshi", "fieldtype": "Date", "width": 95},
        {"label": _("Davr oxiri"), "fieldname": "davr_oxiri", "fieldtype": "Date", "width": 95},
        _pul(_("Boshlang'ich qarz"), "boshlangich_qarz"),
        _pul(_("Davr savdosi"), "davr_savdosi"),
        _pul(_("Bonus"), "bonus", 120),
        {"label": _("Qoldiq turi"), "fieldname": "qoldiq_turi", "fieldtype": "Data", "width": 90},
        _pul(_("Qolishi mumkin"), "qolishi_mumkin"),
        _pul(_("Yopish rejasi"), "yopish_rejasi", 150),
        _pul(_("Bergan jami"), "bergan"),
        _pul(_("Yana berishi kerak"), "yana", 150),
    ] + _hafta_ustunlari(hafta_royxati) + [
        _pul(_("Sanasiz qism"), "sanasiz"),
        _pul(_("Muddati o'tgan"), "muddati_otgan", 140),
        {"label": _("Nazorat"), "fieldname": "nazorat", "fieldtype": "Data", "width": 170},
    ]

    natija = []
    for q in qatorlar:
        if filters.get("faqat_qarzdor") and q.yana <= BARDOSHLIK:
            continue
        satr = {
            "mijoz": q.mijoz, "davr_boshi": q.davr_boshi, "davr_oxiri": q.davr_oxiri,
            "boshlangich_qarz": q.boshlangich_qarz, "davr_savdosi": q.davr_savdosi,
            "bonus": q.bonus, "qoldiq_turi": q.qoldiq_turi,
            "qolishi_mumkin": q.qolishi_mumkin, "yopish_rejasi": q.yopish_rejasi,
            "bergan": q.bergan, "yana": q.yana, "sanasiz": q.sanasiz,
            "muddati_otgan": q.muddati_otgan, "nazorat": q.nazorat,
        }
        satr.update(_hafta_qiymatlari(q, hafta_royxati))
        natija.append(satr)

    return ustunlar, natija, _xulosa_matni(qatorlar), None, _kartalar(qatorlar)


def _xulosa_matni(qatorlar):
    """Hisobot tepasidagi izoh — modelning o'zini tushuntiradi, chunki
    «yopish rejasi» raqami birinchi qaraganda tushunarsiz."""
    return _(
        "<b>Yopish rejasi</b> = boshlang'ich qarz + davr savdosi − bonus − "
        "qolishi mumkin. <b>Bonus</b> GL'dagi haqiqiy avto-bonus "
        "yozuvlaridan olinadi (kartadagi foizdan qayta hisoblanmaydi), "
        "<b>Bergan jami</b> esa haqiqiy pul tushumi — bonus unga "
        "qo'shilmaydi. Haftalik ustunlar kelishilgan sana bo'yicha HALI "
        "TUSHMAGAN pulni ko'rsatadi; muddati o'tgani birinchi ustunga "
        "yig'iladi."
    )


def _kartalar(qatorlar):
    """Tepadagi KPI kartalar (Kartochka Tahlili naqshi)."""
    yana = sum(q.yana for q in qatorlar)
    otgan = sum(q.muddati_otgan for q in qatorlar)
    sanasiz = sum(q.sanasiz for q in qatorlar)
    qarzdor = sum(1 for q in qatorlar if q.yana > BARDOSHLIK)
    return [
        {"value": yana, "label": _("Yana berishi kerak"), "datatype": "Currency",
         "indicator": "Blue"},
        {"value": otgan, "label": _("Muddati o'tgan"), "datatype": "Currency",
         "indicator": "Red" if otgan > BARDOSHLIK else "Green"},
        {"value": sanasiz, "label": _("Sanasiz qism"), "datatype": "Currency",
         "indicator": "Orange" if sanasiz > BARDOSHLIK else "Green"},
        {"value": qarzdor, "label": _("Qarzdor mijoz"), "datatype": "Int",
         "indicator": "Blue"},
    ]


# ------------------------------------------------------ 2. Haftalik kalendar

def _haftalik(qatorlar, hafta_royxati):
    """Pul oqimi prognozi — faqat haftalar. JAMI qatori asosiy javob."""
    ustunlar = [
        _mijoz_ustuni(),
        {"label": _("Mas'ul"), "fieldname": "masul", "fieldtype": "Data", "width": 120},
    ] + _hafta_ustunlari(hafta_royxati) + [
        _pul(_("Gorizontda jami"), "gorizont_jami", 150),
        _pul(_("Sanasiz qism"), "sanasiz"),
        _pul(_("Muddati o'tgan"), "muddati_otgan", 140),
    ]

    natija = []
    for q in qatorlar:
        hafta = _hafta_qiymatlari(q, hafta_royxati)
        jami = sum(hafta.values())
        if jami <= BARDOSHLIK and q.sanasiz <= BARDOSHLIK:
            continue
        satr = {"mijoz": q.mijoz, "masul": q.masul,
                "gorizont_jami": flt(jami, 2), "sanasiz": q.sanasiz,
                "muddati_otgan": q.muddati_otgan}
        satr.update(hafta)
        natija.append(satr)
    natija.sort(key=lambda r: -r["gorizont_jami"])

    izoh = _(
        "Har ustun — shu haftada kelishilgan va HALI TUSHMAGAN pul. "
        "Pastdagi <b>JAMI</b> qatori postavshiklarga to'lov rejasini "
        "tuzish uchun: shu hafta kassaga qancha kirishi kutilyapti."
    )
    return ustunlar, natija, izoh, None, _kartalar(qatorlar)


# --------------------------------------------------------- 3. Muddati o'tgan

def _prostrochka(qatorlar):
    ustunlar = [
        _mijoz_ustuni(),
        {"label": _("Mas'ul"), "fieldname": "masul", "fieldtype": "Data", "width": 120},
        {"label": _("Kelishilgan sana"), "fieldname": "sana", "fieldtype": "Date", "width": 120},
        {"label": _("Kechikdi (kun)"), "fieldname": "kun", "fieldtype": "Int", "width": 110},
        _pul(_("Reja summasi"), "reja"),
        _pul(_("Tushgan"), "yopildi"),
        _pul(_("Muddati o'tgan"), "qoldi", 150),
        {"label": _("Daraja"), "fieldname": "daraja", "fieldtype": "Data", "width": 200},
        _pul(_("Mijozning umumiy qarzi"), "joriy_qarz", 170),
    ]
    bugun = getdate(nowdate())
    natija = []
    for q in qatorlar:
        for r in q.reja:
            if r["qoldi"] <= BARDOSHLIK or r["sana"] >= bugun:
                continue
            kun = (bugun - r["sana"]).days
            natija.append({
                "mijoz": q.mijoz, "masul": q.masul, "sana": r["sana"],
                "kun": kun, "reja": r["reja"], "yopildi": r["yopildi"],
                "qoldi": r["qoldi"], "daraja": daraja(kun),
                "joriy_qarz": q.joriy_qarz,
            })
    natija.sort(key=lambda r: (-r["kun"], -r["qoldi"]))

    jami = sum(r["qoldi"] for r in natija)
    kartalar = [
        {"value": jami, "label": _("Muddati o'tgan jami"), "datatype": "Currency",
         "indicator": "Red" if jami > BARDOSHLIK else "Green"},
        {"value": len(natija), "label": _("Kechikkan to'lov"), "datatype": "Int",
         "indicator": "Orange"},
        {"value": len({r["mijoz"] for r in natija}), "label": _("Mijoz"),
         "datatype": "Int", "indicator": "Blue"},
    ]
    izoh = _(
        "Kelishilgan kun o'tgan, lekin yopilmagan summalar. "
        "<b>Daraja</b> — kechikish muddati bo'yicha eskalatsiya bosqichi; "
        "shu ro'yxat bilan kundalik ishlanadi."
    )
    return ustunlar, natija, izoh, None, kartalar
