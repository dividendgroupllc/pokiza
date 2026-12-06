# Copyright (c) 2026, Sardorbek and contributors
# For license information, please see license.txt
"""Ishlab Chiqarish Hisoboti — "Business" dasturidagi ishlab chiqarish nakladnoyi ko'rinishi (ВЫДАНО / ПОЛУЧЕНО /
БАЛАНС), lekin to'g'ridan-to'g'ri ERPNext ma'lumotidan.

Manba: tasdiqlangan Stock Entry (Manufacture, Repack). Qiymatlar HUJJATNING O'ZIDAN (Stock Entry Detail.amount —
qayta hisoblash ularni ham yangilaydi), xuddi Business'dagidek. Ombor yozuvidagi (SLE) qiymat ishlatilmaydi: ombor
minusda turganda (2026-06..07, ERP ishga tushgan davr) kirim yozuviga minus qoldiqni qayta baholash farqi ham
qo'shiladi — bu ishlab chiqarishga tegishli emas va soxta "БАЛАНС" beradi (iyulda +166 mln).

Hujjat turi:
  Фарш ишлаб чиқариш — faqat Production Entry orqali (haqiqiy farsh ishlab chiqarish);
  Тушёнка — farsh guruhidagi, nomida "туш" bo'lgan mahsulot (Production Entry orqali ham, Услуга тущенка ham):
    miqdori BANKA soni, birligi "кг" deb turgan bo'lsa ham — shuning uchun farsh kg / chiqish % ga qo'shilmaydi;
  Қадоқлаш — sotuv mahsuloti (BOM bo'yicha Manufacture); Пересорт — Repack.

Ko'rinishlar: Накладной бўйича (har hujjat), Кунлик (kun bo'yicha jamlangan), Давр жами (butun davr).
Pokiza qo'shimchasi: Чиқиш % (chiqqan kg / sarflangan kg), 1 кг таннархи, Жами баланс (jamlanib boruvchi).
"""
import base64
import json
from collections import OrderedDict, defaultdict
from io import BytesIO

import frappe
from frappe import _
from frappe.utils import flt, format_date, getdate

TUR_FARSH, TUR_QADOQ, TUR_PERESORT, TUR_TUSHONKA = "Фарш ишлаб чиқариш", "Қадоқлаш", "Пересорт", "Тушёнка"
KOR_NAKLADNOY, KOR_KUNLIK, KOR_DAVR = "Накладной бўйича", "Кунлик", "Давр жами"
VYDANO, POLUCHENO, BALANS = "ВЫДАНО", "ПОЛУЧЕНО", "БАЛАНС"
KG = ("кг", "kg", "Kg", "КГ")
# hujjat holati (Prixod / Prodaja Sheets bilan bir xil). Filtr bo'sh bo'lsa — ikkalasi ham
HOLAT = {"Тасдиқланган": 1, "Қоралама": 0}
HOLAT_NOMI = {v: k for k, v in HOLAT.items()}


# ---------------------------------------------------------------- yordamchilar
def _royxat(v):
    if not v:
        return []
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            v = [v]
    return [x for x in (v if isinstance(v, (list, tuple)) else [v]) if x]


def _guruhlar_bilan(guruhlar):
    """Tanlangan guruhlar va ularning ichki guruhlari."""
    if not guruhlar:
        return set()
    return set(frappe.db.sql_list("""SELECT c.name FROM `tabItem Group` c JOIN `tabItem Group` p
        ON c.lft >= p.lft AND c.rgt <= p.rgt WHERE p.name IN %s""", (tuple(guruhlar),)))


def _farsh_guruhlari():
    from pokiza.guruhlar import NORMA_GURUHLAR

    return _guruhlar_bilan(list(NORMA_GURUHLAR))


# ---------------------------------------------------------------- asosiy
def execute(filters=None):
    filters = frappe._dict(filters or {})
    if not filters.get("from_date") or not filters.get("to_date"):
        frappe.throw(_("Сана оралиғи мажбурий"))
    if getdate(filters.from_date) > getdate(filters.to_date):
        frappe.throw(_("Бошланиш санаси тугаш санасидан катта бўлиши мумкин эмас"))
    hujjatlar = hujjatlar_ol(filters)
    data = qurish(hujjatlar, filters.get("korinish") or KOR_NAKLADNOY, filters)
    return kenglik_moslash(get_columns(filters.get("korinish") or KOR_NAKLADNOY), data), data, None, None, xulosa(hujjatlar)


def kenglik_moslash(columns, data):
    """Ustun kengligi ma'lumotdagi eng uzun qiymatga qarab (summa kattalashsa ustun ham kengayadi, qo'lda
    cho'zish shart emas). Sonlar ekrandagi ko'rinishida (minglik bo'shliq + kasr) o'lchanadi."""
    for c in columns:
        n = len(c["label"]) + 2
        for r in data:
            v = r.get(c["fieldname"])
            if v is None or v == "":
                continue
            if c["fieldtype"] in ("Currency", "Float"):
                kasr = c.get("precision") or 3
                t = f"{abs(flt(v)):,.{kasr}f}" + ("-" if flt(v) < 0 else "")
            elif c["fieldtype"] == "Percent":
                t = f"{flt(v):.1f}%"
            elif c["fieldtype"] == "Date":
                t = "00-00-0000"
            else:
                t = str(v)[:60]
            n = max(n, len(t) + (2 * (int(r.get("indent") or 0) + (1 if r.get("is_item") else 0))
                                 if c["fieldname"] in ("tip", "nomi") else 0))
        # uzun nomlar jadvalni cho'zib yubormasin; Номи — hujjat + PE havolasi to'liq sig'sin (qalin matn)
        if c["fieldname"] == "ochish":
            continue
        chegara = 360 if c["fieldname"] == "nomi" else (300 if c["fieldtype"] == "Data" else 420)
        if c["fieldname"] == "nomi":
            n = int(n * 1.12)  # qalin havola matni oddiydan kengroq
        c["width"] = max(c.get("min_width", 50), min(int(n * 7.6 + 26), chegara))
    return columns


# jamlangan ko'rinishlarda ma'nosi yo'q (bitta qatorda ko'p hujjat) — ustun umuman ko'rsatilmaydi.
# Накладной'da hujjat raqami Номи'ning o'zida (havola bilan) — alohida "Ҳужжат" ustuni takror bo'lardi
HUJJAT_USTUNLARI = {KOR_NAKLADNOY: {"hujjat"}, KOR_KUNLIK: {"holat", "vaqt", "kim", "hujjat", "pe"},
                    KOR_DAVR: {"sana", "holat", "vaqt", "kim", "hujjat", "pe"}}


def get_columns(korinish=KOR_NAKLADNOY):
    yashir = HUJJAT_USTUNLARI.get(korinish, set())
    return [c for c in _ustunlar() if c["fieldname"] not in yashir]


def _ustunlar():
    return [
        {"fieldname": "tip", "label": _("Тип"), "fieldtype": "Data", "width": 170},
        {"fieldname": "nomi", "label": _("Номи"), "fieldtype": "Data", "width": 260},
        # qaysi BOM (retsept) bo'yicha chiqqani — chiqqan mahsulot qatorida va hujjat sarlavhasida. Data (Link emas):
        # BOM o'qish ruxsati yo'q rollar ham hisobotni ochsin; havola JS'da chiziladi
        {"fieldname": "bom", "label": _("BOM"), "fieldtype": "Data", "width": 200},
        {"fieldname": "qty", "label": _("Миқдор"), "fieldtype": "Float", "width": 100, "precision": 3},
        {"fieldname": "uom", "label": _("УОМ"), "fieldtype": "Data", "width": 55},
        {"fieldname": "rate", "label": _("Нарх"), "fieldtype": "Currency", "width": 110},
        {"fieldname": "summa", "label": _("Сумма"), "fieldtype": "Currency", "width": 140},
        # ＋ / − : quyidagi 4 ta tahlil ustuni odatda yig'iq turadi, sarlavhadagi tugma bilan ochiladi (JS)
        {"fieldname": "ochish", "label": "＋", "fieldtype": "Data", "width": 40, "min_width": 40},
        {"fieldname": "balans", "label": _("Баланс"), "fieldtype": "Currency", "width": 110},
        {"fieldname": "jami_balans", "label": _("Жами баланс"), "fieldtype": "Currency", "width": 120},
        {"fieldname": "chiqish", "label": _("Чиқиш %"), "fieldtype": "Percent", "width": 85, "precision": 1},
        {"fieldname": "kg_tannarx", "label": _("1 кг таннархи"), "fieldtype": "Currency", "width": 115},
        {"fieldname": "sana", "label": _("Сана"), "fieldtype": "Date", "width": 95},
        {"fieldname": "holat", "label": _("Ҳолат"), "fieldtype": "Data", "width": 105},
        {"fieldname": "vaqt", "label": _("Вақт"), "fieldtype": "Data", "width": 60},
        {"fieldname": "kim", "label": _("Ким"), "fieldtype": "Data", "width": 130},
        {"fieldname": "hujjat", "label": _("Ҳужжат"), "fieldtype": "Link", "options": "Stock Entry", "width": 150},
        # Data (Link emas): Link ustun hisobot ochuvchidan Production Entry o'qish ruxsatini ham talab qiladi —
        # investor / buxgalterda u yo'q. Havola JS formatter'da chiziladi.
        {"fieldname": "pe", "label": _("Production Entry"), "fieldtype": "Data", "width": 130},
    ]


def hujjatlar_ol(filters):
    """OrderedDict se -> {sana, vaqt, kim, tur, pe, chiqim: [qator], kirim: [qator]} (filtrlar qo'llangan)."""
    # qoralama qiymati — saqlangan paytdagi baho (submitda qayta hisoblanadi)
    holatlar = tuple(HOLAT[h] for h in _royxat(filters.get("holat")) if h in HOLAT) or (0, 1)
    rows = frappe.db.sql("""
        SELECT se.name AS se, se.posting_date, se.posting_time, se.owner, se.stock_entry_type, se.docstatus, se.custom_production_entry,
            d.name AS det, d.item_code, d.item_name, i.item_group, d.transfer_qty AS qty, d.stock_uom AS uom,
            d.s_warehouse, d.t_warehouse, d.amount, d.basic_amount, NULL AS svd, se.bom_no, b.item AS bom_item
        FROM `tabStock Entry Detail` d
        INNER JOIN `tabStock Entry` se ON se.name = d.parent
        INNER JOIN `tabItem` i ON i.name = d.item_code
        LEFT JOIN `tabBOM` b ON b.name = se.bom_no
        WHERE se.docstatus IN %(holatlar)s AND se.stock_entry_type IN ('Manufacture', 'Repack')
          AND se.posting_date BETWEEN %(d1)s AND %(d2)s
        ORDER BY se.posting_date, se.posting_time, se.name, d.idx
    """, {"d1": filters.from_date, "d2": filters.to_date, "holatlar": holatlar}, as_dict=True)

    # PE hujjat raqami bo'yicha bog'lanadi (sanasiga qaramay — PE va SE sanasi farq qilsa ham tur to'g'ri chiqadi)
    se_lar = list({r.se for r in rows})
    pe_map = dict(frappe.db.sql("""SELECT stock_entry, name FROM `tabProduction Entry`
        WHERE docstatus = 1 AND stock_entry IN %s""", (tuple(se_lar),))) if se_lar else {}
    farsh = _farsh_guruhlari()

    docs = OrderedDict()
    for r in rows:
        h = docs.setdefault(r.se, {"se": r.se, "sana": r.posting_date, "vaqt": str(r.posting_time or "")[:5],
                                   "kim": r.owner, "se_turi": r.stock_entry_type,
                                   "holat": HOLAT_NOMI.get(r.docstatus),
                                   # qoralama PE havolasi hali yo'q (PE submitda SE yaratadi) — SE'dagi maydondan
                                   "pe": pe_map.get(r.se) or r.custom_production_entry or None,
                                   "chiqim": [], "kirim": []})
        qiymat = flt(r.amount) if r.amount is not None else abs(flt(r.svd))
        q = {"item_code": r.item_code, "nomi": r.item_name or r.item_code, "tip": r.item_group,
             "qty": flt(r.qty), "uom": r.uom, "summa": qiymat}
        kirimmi = bool(r.t_warehouse and not r.s_warehouse)
        if kirimmi and r.bom_no and r.item_code == r.bom_item:
            # BOM faqat o'zi chiqaradigan mahsulot qatorida (qo'shimcha chiqim/chiqindida emas). Ro'yxat ham saqlanadi:
            # BOM nomining o'zida vergul bo'ladi ("BOM-Ак. Док Бур., Бояр 5-001") — matnni bo'lib bo'lmaydi
            q["bom"], q["bomlar"] = r.bom_no, [r.bom_no]
        (h["kirim"] if kirimmi else h["chiqim"]).append(q)

    for h in docs.values():
        if h["se_turi"] == "Repack":
            h["tur"] = TUR_PERESORT
        elif any(q["tip"] in farsh and "туш" in (q["nomi"] or "").lower() for q in h["kirim"]):
            h["tur"] = TUR_TUSHONKA  # miqdori banka soni — Production Entry orqali bo'lsa ham farsh kg'ga qo'shilmaydi
        elif h["pe"] or any(q["tip"] in farsh for q in h["kirim"]):
            h["tur"] = TUR_FARSH
        else:
            h["tur"] = TUR_QADOQ
        # kg hisobi: "кг" birlikdagi qatorlar; farsh ishlab chiqarishda chiqqan farsh doim kg (Production Entry kg
        # bilan), ba'zi farsh tovarlarida birlik xato "Nos" bo'lsa ham
        for q in h["chiqim"] + h["kirim"]:
            q["kg"] = q["qty"] if q["uom"] in KG else 0.0
        if h["tur"] == TUR_FARSH:
            for q in h["kirim"]:
                q["kg"] = q["qty"]
        # chiqish % faqat xomashyosi to'liq kg bo'lgan hujjatda o'lchanadi (2026-06 boshida ba'zi xomashyo "Nos"/"шт"
        # birligida kiritilgan — kirgan kg kam sanalib, chiqish 180% bo'lib ketardi)
        h["kg_olchanadi"] = bool(h["chiqim"]) and all(q["uom"] in KG for q in h["chiqim"])

    # filtrlar — hujjat darajasida (hujjat butunligicha qoladi)
    turlar = set(_royxat(filters.get("tur")))
    guruhlar = _guruhlar_bilan(_royxat(filters.get("item_group")))
    mahsulot = set(_royxat(filters.get("mahsulot")))
    xomashyo = set(_royxat(filters.get("xomashyo")))

    def mos(h):
        if turlar and h["tur"] not in turlar:
            return False
        if guruhlar and not any(q["tip"] in guruhlar for q in h["kirim"]):
            return False
        if mahsulot and not any(q["item_code"] in mahsulot for q in h["kirim"]):
            return False
        if xomashyo and not any(q["item_code"] in xomashyo for q in h["chiqim"]):
            return False
        return True

    return OrderedDict((k, v) for k, v in docs.items() if mos(v))


def _jamla(qatorlar):
    """Bir xil tovarlarni qo'shadi (kunlik / davr ko'rinishi)."""
    out = OrderedDict()
    for q in qatorlar:
        a = out.setdefault(q["item_code"], {**q, "qty": 0.0, "summa": 0.0, "kg": 0.0, "bomlar": []})
        for b in q.get("bomlar") or []:  # bir mahsulot turli kunlarda turli BOM bilan chiqqan bo'lishi mumkin
            if b not in a["bomlar"]:
                a["bomlar"].append(b)
        a["bom"] = "; ".join(a["bomlar"]) or None
        a["qty"] += q["qty"]
        a["summa"] += q["summa"]
        a["kg"] += q["kg"]
    return sorted(out.values(), key=lambda x: (x["tip"] or "", -x["summa"]))


def _kg(qatorlar):
    return sum(q.get("kg") or 0.0 for q in qatorlar)


def _bir_uom(qatorlar):
    u = {q["uom"] for q in qatorlar}
    return next(iter(u)) if len(u) == 1 else None


def _blok(row_id, sarlavha, chiqim, kirim, jami, farsh_hujjatlar=None):
    """Bitta blok: sarlavha qatori + ВЫДАНО (qatorlar) + ПОЛУЧЕНО (qatorlar) + БАЛАНС. jami — [jamlanib boruvchi].
    farsh_hujjatlar — kunlik/davr blokida chiqish % va 1 kg tannarxi faqat farsh hujjatlaridan (aralash turlarni
    qo'shsa ma'nosiz bo'ladi: qadoqlashda farsh "kiradi", sotuv mahsuloti "chiqadi")."""
    c_sum = sum(q["summa"] for q in chiqim)
    k_sum = sum(q["summa"] for q in kirim)
    balans = k_sum - c_sum
    jami[0] += balans
    if farsh_hujjatlar is not None:
        olch = [h for h in farsh_hujjatlar if h["kg_olchanadi"]]
        c_kg = sum(_kg(h["chiqim"]) for h in olch)
        k_kg_ch = sum(_kg(h["kirim"]) for h in olch)  # chiqish % uchun — faqat o'lchanadigan hujjatlar
        k_kg = sum(_kg(h["kirim"]) for h in farsh_hujjatlar)
        k_kg_sum = sum(q["summa"] for h in farsh_hujjatlar for q in h["kirim"])
    else:
        olchanadi = bool(chiqim) and all(q["uom"] in KG for q in chiqim)
        c_kg, k_kg, k_kg_sum = (_kg(chiqim) if olchanadi else 0.0), _kg(kirim), k_sum
        k_kg_ch = k_kg
    uom = _bir_uom(kirim)
    bomlar = list(dict.fromkeys(b for q in kirim for b in (q.get("bomlar") or [])))
    head = {
        **sarlavha, "row_id": row_id, "indent": 0, "is_head": 1,
        # yopiq hujjatda ham ko'rinsin (bitta BOM bo'lsa)
        "bom": bomlar[0] if len(bomlar) == 1 else None, "bomlar": bomlar if len(bomlar) == 1 else None,
        "qty": sum(q["qty"] for q in kirim) if uom else None, "uom": uom,
        "summa": k_sum, "balans": balans, "jami_balans": jami[0],
        "chiqish": (k_kg_ch / c_kg * 100) if c_kg and k_kg_ch else None,
        "kg_tannarx": (k_kg_sum / k_kg) if k_kg and (farsh_hujjatlar is not None
                                                    or abs(k_kg - sum(q["qty"] for q in kirim)) < 0.001) else None,
    }
    rows = [head]
    for nom, qatorlar, summa in ((VYDANO, chiqim, c_sum), (POLUCHENO, kirim, k_sum)):
        sid = f"{row_id}|{nom}"
        rows.append({"row_id": sid, "parent_row_id": row_id, "indent": 1, "is_section": nom,
                     "nomi": nom, "summa": summa, "qty": sum(q["qty"] for q in qatorlar) if _bir_uom(qatorlar) else None,
                     "uom": _bir_uom(qatorlar)})
        for i, q in enumerate(qatorlar):
            # bo'lim (ВЫДАНО/ПОЛУЧЕНО) alohida yig'ilmaydi: hujjat ochilganda hammasi birdan ko'rinadi — tovar qatori
            # bo'lim bilan bir darajada (indent 1), ichkariga surilishi faqat ko'rinishda (JS / Excel: is_item)
            rows.append({"row_id": f"{sid}|{i}", "parent_row_id": row_id, "indent": 1, "is_item": 1,
                         "tip": q["tip"], "nomi": q["nomi"], "bom": q.get("bom"), "bomlar": q.get("bomlar") or None,
                         "qty": q["qty"], "uom": q["uom"], "rate": (q["summa"] / q["qty"]) if q["qty"] else None,
                         "summa": q["summa"]})
    rows.append({"row_id": f"{row_id}|{BALANS}", "parent_row_id": row_id, "indent": 1, "is_section": BALANS,
                 "nomi": BALANS, "balans": balans, "jami_balans": jami[0]})
    # har qatorda qaysi kun / hujjatga tegishli ekani ko'rinsin (va jadval filtri ishlasin)
    for r in rows[1:]:
        for k in ("sana", "holat", "hujjat"):
            if sarlavha.get(k):
                r[k] = sarlavha[k]
    return rows


def qurish(docs, korinish, filters):
    data, jami = [], [0.0]
    if korinish == KOR_NAKLADNOY:
        for h in docs.values():
            data += _blok(h["se"], {"tip": h["tur"], "nomi": f"№ {h['se']}", "sana": h["sana"], "holat": h["holat"], "vaqt": h["vaqt"],
                                    "kim": h["kim"], "hujjat": h["se"], "pe": h["pe"]}, h["chiqim"], h["kirim"], jami)
    elif korinish == KOR_KUNLIK:
        kunlar = OrderedDict()
        for h in docs.values():
            kunlar.setdefault(h["sana"], []).append(h)
        for sana, hs in kunlar.items():
            turlar = defaultdict(int)
            for h in hs:
                turlar[h["tur"]] += 1
            data += _blok(f"kun:{sana}", {"tip": ", ".join(f"{t} {n}" for t, n in turlar.items()),
                                          "nomi": f"{format_date(sana)} · {len(hs)} та ҳужжат", "sana": sana},
                          _jamla([q for h in hs for q in h["chiqim"]]), _jamla([q for h in hs for q in h["kirim"]]), jami,
                          [h for h in hs if h["tur"] == TUR_FARSH])
    else:
        if docs:
            hs = list(docs.values())
            data += _blok("davr", {"tip": f"{len(hs)} та ҳужжат",
                                   "nomi": f"Давр: {format_date(filters.from_date)} — {format_date(filters.to_date)}"},
                          _jamla([q for h in hs for q in h["chiqim"]]), _jamla([q for h in hs for q in h["kirim"]]), jami,
                          [h for h in hs if h["tur"] == TUR_FARSH])
    return data


def _son(v, kasr=0, qoshimcha=""):
    """1234567.8 -> '1 234 567,8' (kartochkada tizim aniqligidagi ortiqcha nollarsiz)."""
    v = round(flt(v), kasr) + 0.0  # "-0" chiqmasin
    if abs(v) < 0.5 * 10 ** -kasr:
        v = 0.0
    t = f"{v:,.{kasr}f}".replace(",", " ").replace(".", ",")
    return t + qoshimcha


def xulosa(docs):
    """Tepadagi kartochkalar."""
    farsh = [h for h in docs.values() if h["tur"] == TUR_FARSH]
    qadoq = [h for h in docs.values() if h["tur"] == TUR_QADOQ]
    f_kg = sum(_kg(h["kirim"]) for h in farsh)
    f_sum = sum(q["summa"] for h in farsh for q in h["kirim"])
    olch = [h for h in farsh if h["kg_olchanadi"]]
    f_in_kg = sum(_kg(h["chiqim"]) for h in olch)
    f_out_ch = sum(_kg(h["kirim"]) for h in olch)
    q_kg = sum(_kg(h["kirim"]) for h in qadoq)
    balans = sum(sum(q["summa"] for q in h["kirim"]) - sum(q["summa"] for q in h["chiqim"]) for h in docs.values())
    return [
        {"label": _("Ҳужжатлар"), "value": len(docs), "datatype": "Int", "indicator": "Blue"},
        {"label": _("Фарш чиқди, кг"), "value": _son(f_kg, 1), "datatype": "Data", "indicator": "Green"},
        {"label": _("Фарш 1 кг таннархи"), "value": _son(f_sum / f_kg if f_kg else 0, 0, " сўм"), "datatype": "Data"},
        {"label": _("Фарш чиқиш %"), "value": _son(f_out_ch / f_in_kg * 100, 1, "%") if f_in_kg else "—",
         "datatype": "Data"},  # "—": xomashyo kg da emas — o'lchab bo'lmaydi
        {"label": _("Қадоқланди, кг"), "value": _son(q_kg, 1), "datatype": "Data", "indicator": "Green"},
        {"label": _("Баланс"), "value": _son(balans, 0, " сўм"), "datatype": "Data",
         "indicator": "Green" if abs(balans) < 1 else "Red"},
    ]


# ---------------------------------------------------------------- Excel
@frappe.whitelist()
def excel_yukla(filters):
    """Ekrandagi jadval (barcha bloklar ochiq holda) — rangli xlsx, base64."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    if not frappe.get_doc("Report", "Ishlab Chiqarish Hisoboti").is_permitted():
        frappe.throw(_("Ҳисоботга рухсат йўқ"), frappe.PermissionError)
    frappe.has_permission("Stock Entry", "report", throw=True)
    filters = frappe._dict(json.loads(filters) if isinstance(filters, str) else (filters or {}))
    columns, data, _m, _c, _s = execute(filters)
    columns = [c for c in columns if c["fieldname"] != "ochish"]  # Excel'da hamma ustun ochiq

    wb = Workbook()
    ws = wb.active
    ws.title = "Ishlab chiqarish"
    # fon bo'yalmaydi — sarlavha qatori qalin, bo'lim qatorlari qalin va rangli yozuv (ekrandagidek)
    rang = {"head": "000000", VYDANO: "B42318", POLUCHENO: "1E7B4F", BALANS: "9A6A00"}
    chiziq = Side(style="thin", color="D0D7DE")
    hoshiya = Border(left=chiziq, right=chiziq, top=chiziq, bottom=chiziq)
    ws.append([f"Ишлаб чиқариш ҳисоботи: {format_date(filters.from_date)} — {format_date(filters.to_date)} "
               f"({filters.get('korinish') or KOR_NAKLADNOY})"])
    ws["A1"].font = Font(bold=True, size=12)
    ws.append([c["label"] for c in columns])
    for i, c in enumerate(columns, 1):
        cell = ws.cell(row=2, column=i)
        cell.font, cell.border = Font(bold=True), hoshiya
        cell.fill = PatternFill("solid", fgColor="EEEEEE")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = max(9, (c.get("width") or 100) / 7)
    for r in data:
        vals = []
        for c in columns:
            v = r.get(c["fieldname"])
            if c["fieldname"] == "nomi" and v is not None:
                v = "    " * (int(r.get("indent") or 0) + (1 if r.get("is_item") else 0)) + str(v)
            vals.append(v)
        ws.append(vals)
        n = ws.max_row
        turi = "head" if r.get("is_head") else r.get("is_section")
        for i, c in enumerate(columns, 1):
            cell = ws.cell(row=n, column=i)
            cell.border = hoshiya
            if c["fieldtype"] in ("Currency",):
                cell.number_format = "#,##0.00"
            elif c["fieldtype"] == "Float":
                cell.number_format = "#,##0.000"
            elif c["fieldtype"] == "Percent":
                cell.number_format = "0.0"
            if turi:
                cell.font = Font(bold=True, color=rang[turi])
    ws.freeze_panes = "C3"
    buf = BytesIO()
    wb.save(buf)
    return base64.b64encode(buf.getvalue()).decode()
