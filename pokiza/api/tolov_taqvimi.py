"""To'lov taqvimi — mijozlardan qachon, qancha pul kelishining hisobi.

NEGA KERAK (egasi, 2026-12-12): mijozlar bilan «bir oyda bir marta
yopasan, 30% astatka qoladi» yoki «senda 200 mln turadi, qolganini
yopasan» deb kelishilgan. Kelishilgan sana kelganda kim qancha berishi
kerakligi hozir Excelda qo'lda yuritiladi. Shu hisobdan postavshiklarga
qachon va qancha to'lash mumkinligi aniqlanadi.

HISOB MODELI — «balance forward» (aylanma hisob)
------------------------------------------------
AR dunyosida ikki model bor: `open item` (har to'lov aniq fakturaga
biriktiriladi — ERPNext default shu) va `balance forward` (mijoz hisobi
bitta pul havzasi: savdo qo'shadi, to'lov kamaytiradi). Bu kelishuvlar —
sof balance forward, shuning uchun standart «Accounts Receivable»
hisoboti kerakli javobni bermaydi va hisob shu yerda quriladi.

DAVR ZANJIRI (Excel «Qo'llanma» varag'i bilan bir xil):

    boshlang'ich qarz (davr boshidagi GL qoldiq)
  + davr savdosi      (Sales Invoice, davr ichida)
  − bonus             (avto bonus Journal Entry, davr ichida)
  = yig'ilgan majburiyat
  − qolishi mumkin    (Foiz: savdo×%; Limit: min(limit, majburiyat))
  = YOPISH REJASI
  − bergan            (davr boshidan buyon haqiqiy pul tushumi)
  = YANA BERISHI KERAK  -> kelishilgan sanalarga taqsimlanadi

IKKI TUZOQ (loyihaning eng nozik joyi)
--------------------------------------
1. BONUSNI IKKI MARTA CHEGIRMASLIK. Schyot tasdiqlanganda bonus Journal
   Entry bilan Dt «Бонус» / Kt Debtors yoziladi — ya'ni GL qarzi bonusdan
   KEYINGI holat. Shuning uchun bu yerda savdo SI'ning to'liq summasidan,
   bonus esa GL'dagi haqiqiy bonus JE'laridan olinadi (kartadagi foizdan
   qayta hisoblanmaydi): foiz o'zgarsa ham o'tgan davr raqami buzilmaydi.
2. BONUS JE'NI «TO'LOV» DEB SANAMASLIK. Bonus GL'da Journal Entry krediti,
   ya'ni oddiy «to'lov» so'rovi uni pul tushumi deb oladi. Haftalik pul
   oqimi prognozi soxta bo'lmasligi uchun bonus JE'lari tushumdan
   chiqarib tashlanadi (`_BONUS_REMARK` bo'yicha).

Tekshirilgan misol (ЧП Жамилов Жонибек, 19.10–20.11.2026): boshlang'ich
qarz 717 664 169, savdo 1 124 117 908, bonus 224 823 582 — uchalasi ham
Excel bilan tiyinigacha bir xil chiqdi. «Bergan jami» esa Excelda
436 866 000 deb qo'lda kiritilgan, GL bo'yicha haqiqiy tushum
718 719 130 — 281 853 130 so'm tushum hisobga olinmay, mijozdan
shuncha ortiqcha talab qilinayotgan edi. Avtomatlashtirishning asosiy
foydasi shu.
"""

import bisect
from collections import defaultdict

import frappe
from frappe.utils import (add_days, add_months, flt, get_first_day,
                          get_last_day, getdate, nowdate)

# events/sales_invoice.py dagi bonus JE izohi — tushumdan ajratish belgisi
_BONUS_REMARK = "Avto bonus"

PUL = 2            # pul ustunlari aniqligi
BARDOSHLIK = 1000  # so'm — Kartochka Tahlili bilan bir xil chegara


def _p(x):
    return flt(flt(x), PUL)


# Eskalatsiya bosqichlari (Odoo «follow-up levels» / ERPNext Dunning
# g'oyasi, JARIMASIZ — bu yerda faqat kim bilan gaplashish kerakligi
# hal qilinadi). Ro'yxat kattadan kichikka tekshiriladi.
DARAJALAR = (
    (15, "3-daraja — rahbarga: yangi yuk to'xtatilsin"),
    (7, "2-daraja — mas'ul sotuvchiga"),
    (3, "1-daraja — eslatma"),
)


def daraja(kechikkan_kun):
    """Kechikish kuniga mos eskalatsiya bosqichi matni."""
    for kun, nom in DARAJALAR:
        if kechikkan_kun >= kun:
            return nom
    return "Yangi kechikish"


# ----------------------------------------------------------------- davr

def davr_oraligi(karta, reja_oyi):
    """(davr_boshi, davr_oxiri) — REJA OYIdan oldin yopilgan oxirgi davr.

    Reja oyi — pul tushadigan oy. Unda o'tgan davrda olingan tovar puli
    yopiladi, shuning uchun davr doim reja oyidan oldin tugaydi.

    * Kalendar oy — reja oyidan oldingi oy: 01.11–30.11 -> reja 01.12.
    * Siljuvchi davr — kartadagi kundan: kun=20 bo'lsa 20.10–19.11
      (Excel qo'llanmasi: «20-sanadan yangi davr boshlansa, avvalgi davr
      19-sanada tugaydi»).
    """
    reja_boshi = get_first_day(getdate(reja_oyi))
    kun = int(karta.get("davr_boshi_kuni") or 0)
    if karta.get("davr_turi") != "Siljuvchi davr" or not 1 <= kun <= 28:
        oldingi = add_months(reja_boshi, -1)
        return get_first_day(oldingi), get_last_day(oldingi)

    # davr oxiri — reja oyi boshlangunga qadar tugagan oxirgi (kun−1)
    oxiri = add_days(reja_boshi.replace(day=kun), -1)
    if oxiri >= reja_boshi:  # reja oyida tugaydigan davr hali yopilmagan
        oxiri = add_days(add_months(reja_boshi, -1).replace(day=kun), -1)
    return add_months(add_days(oxiri, 1), -1), oxiri


def _dam_olishdan_sur(sana, surilsinmi):
    """Yakshanba (va shanba) ga tushgan muddat oldinga — oxirgi ish kuniga.
    1C «график с учётом рабочих дней» naqshi. Bayramlar hisobga olinmaydi:
    ularning ro'yxati tizimda yuritilmaydi, noto'g'ri surishdan ko'ra
    tegmagan ma'qul."""
    if not surilsinmi:
        return sana
    while sana.weekday() == 6:  # yakshanba
        sana = add_days(sana, -1)
    return sana


def muddatlar(karta, davr_oxiri):
    """[(sana, ulush)] — kelishuv bo'yicha pul tushishi kerak kunlar.

    Manba: kartadagi «To'lov kunlari» jadvali. Jadval bo'sh bo'lsa eski
    `tolov_kuni` maydonidan bitta sana quriladi (100%) — shunda mavjud
    35 mijoz hech narsa kiritmasdan ham taqvimga tushadi.
    """
    qatorlar = karta.get("tolov_kunlari") or []
    sur = bool(karta.get("ish_kuniga_surish"))
    if not qatorlar:
        kun = int(karta.get("tolov_kuni") or 0)
        if not kun:
            # NAXT (0) — davr oxirining o'zi
            return [(_dam_olishdan_sur(davr_oxiri, sur), 100.0)]
        return [(_dam_olishdan_sur(_kun_sanasi(davr_oxiri, kun, 1), sur), 100.0)]

    siljish = {"Shu oy": 0, "Keyingi oy": 1, "2 oydan keyin": 2}
    natija = []
    for r in qatorlar:
        s = _kun_sanasi(davr_oxiri, int(r.kun or 1),
                        siljish.get(r.oy_siljishi, 1))
        natija.append((_dam_olishdan_sur(s, sur), flt(r.ulush)))
    natija.sort(key=lambda x: x[0])
    return natija


def _kun_sanasi(davr_oxiri, kun, oy_siljishi):
    """Davr oxiridan N oy keyingi oyning `kun`-sanasi. 31 kabi uzun kun
    qisqa oyda oy oxiriga qisqaradi (29-fevral muammosi)."""
    asos = get_first_day(add_months(get_first_day(davr_oxiri), oy_siljishi))
    oxirgi = get_last_day(asos).day
    return asos.replace(day=min(max(kun, 1), oxirgi))


# -------------------------------------------------------------- manbalar

def kartalar(filters):
    """Kelishuvi bor mijozlar. «Kelishuv bor» = qoldiq turi belgilangan,
    yoki eski usulda yopiladigan foiz kiritilgan."""
    shart = ["""(IFNULL(c.custom_qoldiq_turi, '') != ''
                 OR IFNULL(c.custom_tolov_foiz, 0) > 0)"""]
    qiymat = {}
    if filters.get("mijoz"):
        shart.append("c.name = %(mijoz)s")
        qiymat["mijoz"] = filters.get("mijoz")
    if filters.get("masul"):
        shart.append("c.custom_masul = %(masul)s")
        qiymat["masul"] = filters.get("masul")
    if filters.get("hudud"):
        shart.append("c.custom_hudud = %(hudud)s")
        qiymat["hudud"] = filters.get("hudud")

    royxat = frappe.db.sql(
        """
        SELECT c.name AS mijoz, c.customer_name AS nomi,
               c.custom_karta_holat AS holat,
               c.custom_hudud AS hudud, c.custom_masul AS masul,
               c.custom_qoldiq_turi AS qoldiq_turi,
               c.custom_qoladigan_foiz AS qoladigan_foiz,
               c.custom_limit_summa AS qoldiq_limiti,
               c.custom_tolov_foiz AS tolov_foiz,
               c.custom_tolov_kuni AS tolov_kuni,
               c.custom_davr_turi AS davr_turi,
               c.custom_davr_boshi_kuni AS davr_boshi_kuni,
               c.custom_ish_kuniga_surish AS ish_kuniga_surish,
               c.custom_bonus_foiz AS bonus_foiz
        FROM `tabCustomer` c
        WHERE %s ORDER BY c.name
        """ % " AND ".join(shart),
        qiymat, as_dict=1,
    )
    if not royxat:
        return royxat

    kunlar = defaultdict(list)
    for r in frappe.db.sql(
        """SELECT parent, kun, oy_siljishi, ulush FROM `tabMijoz Tolov Kuni`
           WHERE parenttype = 'Customer' AND parent IN %(m)s ORDER BY parent, idx""",
        {"m": tuple(r.mijoz for r in royxat)}, as_dict=1,
    ):
        kunlar[r.parent].append(r)
    for r in royxat:
        r.tolov_kunlari = kunlar.get(r.mijoz) or []
    if filters.get("barcha_qarzdorlar"):
        royxat += _kelishuvsiz_qarzdorlar(filters, {r.mijoz for r in royxat})
        royxat.sort(key=lambda r: r.mijoz)
    return royxat


def _kelishuvsiz_qarzdorlar(filters, bor):
    """Kelishuvi yo'q, lekin GL'da qarzi bor mijozlar (Kartochka Tahlili
    naqshi). Ularsiz hisobotning «jami» ko'rsatkichi bosh kitob bilan
    hech qachon tenglashmaydi — qarz bor, lekin hisobotda ko'rinmaydi.

    Bunday mijozda kelishuv bo'lmagani uchun «qolishi mumkin» ham,
    kelishilgan sana ham yo'q: butun qarz «Sanasiz qism» ustuniga
    tushadi va nazorat «Kelishuv yo'q» deydi.
    """
    shart = ["gle.is_cancelled = 0", "gle.party_type = 'Customer'"]
    qiymat = {"b": BARDOSHLIK}
    if filters.get("mijoz"):
        shart.append("gle.party = %(mijoz)s")
        qiymat["mijoz"] = filters.get("mijoz")
    satrlar = frappe.db.sql(
        """SELECT gle.party FROM `tabGL Entry` gle WHERE %s
           GROUP BY gle.party HAVING SUM(gle.debit - gle.credit) > %%(b)s"""
        % " AND ".join(shart), qiymat)

    natija = []
    for (p,) in satrlar:
        if p in bor:
            continue
        c = frappe.db.get_value(
            "Customer", p, ["customer_name", "custom_karta_holat",
                            "custom_hudud", "custom_masul"], as_dict=True) or {}
        if filters.get("masul") and c.get("custom_masul") != filters.get("masul"):
            continue
        if filters.get("hudud") and c.get("custom_hudud") != filters.get("hudud"):
            continue
        natija.append(frappe._dict({
            "mijoz": p, "nomi": c.get("customer_name"),
            "holat": c.get("custom_karta_holat"), "hudud": c.get("custom_hudud"),
            "masul": c.get("custom_masul"), "kelishuv_yoq": 1,
            "qoldiq_turi": None, "qoladigan_foiz": 0, "qoldiq_limiti": 0,
            "tolov_foiz": 0, "tolov_kuni": 0, "davr_turi": None,
            "davr_boshi_kuni": 0, "ish_kuniga_surish": 0, "bonus_foiz": 0,
            "tolov_kunlari": [],
        }))
    return natija


def kelishuvni_qolla(karta, sana):
    """Kartani O'SHA SANADA amalda bo'lgan kelishuv bilan almashtiradi.

    «Qaysidir sanagacha bir qoida, qaysidir sanadan boshqa qoida» (egasi,
    2026-12-12): shartlar vaqti-vaqti bilan qayta kelishiladi, lekin
    o'tgan davr ESKI qoida bilan qolishi kerak. Shuning uchun har davr
    uchun o'sha davr yopilgan kundagi kelishuv olinadi.

    Kelishuv zanjiri yo'q mijozda karta o'z holicha qoladi (eski tartib).
    """
    from pokiza.pokiza_for_business.doctype.mijoz_tolov_kelishuvi\
        .mijoz_tolov_kelishuvi import amaldagi

    if karta.get("kelishuv_yoq"):
        return karta
    k = amaldagi(karta.mijoz, sana)
    if not k:
        return karta
    yangi = karta.copy()
    yangi.update({
        "kelishuv": k["name"],
        "qoldiq_turi": k["qoldiq_turi"],
        "qoladigan_foiz": k["qoladigan_foiz"],
        "qoldiq_limiti": k["qoldiq_limiti"],
        "davr_turi": k["davr_turi"],
        "davr_boshi_kuni": k["davr_boshi_kuni"],
        "ish_kuniga_surish": k["ish_kuniga_surish"],
        "tolov_kuni": k["tolov_kuni"],
        "tolov_kunlari": [frappe._dict(r) for r in k["tolov_kunlari"]],
    })
    if k["qoldiq_turi"] == "Foiz":
        yangi["tolov_foiz"] = 100.0 - k["qoladigan_foiz"]
    return yangi


def _bonus_summa(mijozlar, f, t):
    """{mijoz: davr ichidagi avto bonus summasi}.

    Formulada bonus KARTADAGI foizdan qayta hisoblanmaydi — GL'dagi
    haqiqiy yozuvdan olinadi: foiz keyin o'zgarsa ham o'tgan davr raqami
    buzilmaydi.
    """
    if not mijozlar:
        return {}
    return {c: flt(v) for c, v in frappe.db.sql(
        """SELECT gle.party, SUM(gle.credit - gle.debit)
           FROM `tabGL Entry` gle
           INNER JOIN `tabJournal Entry` je ON je.name = gle.voucher_no
           WHERE gle.is_cancelled = 0 AND gle.party_type = 'Customer'
             AND gle.voucher_type = 'Journal Entry'
             AND je.user_remark LIKE %(r)s
             AND gle.party IN %(m)s
             AND gle.posting_date BETWEEN %(f)s AND %(t)s
           GROUP BY gle.party""",
        {"m": tuple(mijozlar), "f": f, "t": t, "r": _BONUS_REMARK + "%"})}


def _savdo(mijozlar, f, t):
    """{mijoz: davr savdosi} — SI to'liq summasi (bonus chegirilmagan)."""
    if not mijozlar:
        return {}
    return {c: flt(v) for c, v in frappe.db.sql(
        """SELECT customer, SUM(base_grand_total) FROM `tabSales Invoice`
           WHERE docstatus = 1 AND customer IN %(m)s
             AND posting_date BETWEEN %(f)s AND %(t)s
           GROUP BY customer""",
        {"m": tuple(mijozlar), "f": f, "t": t})}


def _tushum(mijozlar, f, t):
    """{mijoz: [(sana, summa)]} — HAQIQIY pul tushumi.

    Sales Invoice (savdo nachisleniyasi) va avto bonus JE'lari chiqarib
    tashlanadi: taqvimning butun ma'nosi «qancha PUL keladi» bo'lgani
    uchun bonus bu yerda tushum emas.

    BONUS FILTRI SO'ROVNING O'ZIDA (2026-12-13 tuzatishi). Oldin u
    tashqaridan `bonus_vouncherlar` to'plami bilan berilardi, lekin u
    to'plam faqat HISOB DAVRI oynasidan yig'ilardi — tushum esa doim
    bugungacha olinadi. Natijada davrdan KEYINGI bonus yozuvlari
    (noyabr, dekabr) filtrdan o'tib, pul tushumi bo'lib sanalardi va
    «Yana berishi kerak» shunga kamayib ketardi. Endi filtr oynaga
    bog'liq emas — qaysi sanada bo'lmasin bonus pul emas.
    """
    if not mijozlar:
        return {}
    natija = defaultdict(list)
    for c, d, v in frappe.db.sql(
        """SELECT gle.party, gle.posting_date, SUM(gle.credit - gle.debit)
           FROM `tabGL Entry` gle
           LEFT JOIN `tabJournal Entry` je ON je.name = gle.voucher_no
                 AND gle.voucher_type = 'Journal Entry'
           WHERE gle.is_cancelled = 0 AND gle.party_type = 'Customer'
             AND gle.voucher_type != 'Sales Invoice'
             AND IFNULL(je.user_remark, '') NOT LIKE %(bonus)s
             AND gle.party IN %(m)s
             AND gle.posting_date BETWEEN %(f)s AND %(t)s
           GROUP BY gle.party, gle.posting_date""",
        {"m": tuple(mijozlar), "f": f, "t": t, "bonus": _BONUS_REMARK + "%"},
    ):
        natija[c].append((getdate(d), flt(v)))
    for c in natija:
        natija[c].sort()
    return dict(natija)


def _qarz_funksiya(mijozlar, f0, t1):
    """qarz(mijoz, sana) — GL qoldiq istalgan sanaga (prefiks-yig'indi).
    Kartochka Tahlilidagi bilan bir xil naqsh: har (mijoz, sana) juftiga
    alohida so'rov yubormaslik uchun."""
    if not mijozlar:
        return lambda m, s: 0.0
    baza = {p: flt(v) for p, v in frappe.db.sql(
        """SELECT party, SUM(debit - credit) FROM `tabGL Entry`
           WHERE is_cancelled = 0 AND party_type = 'Customer'
             AND party IN %(m)s AND posting_date < %(f)s GROUP BY party""",
        {"m": tuple(mijozlar), "f": f0})}
    sanalar, yigindi = {}, {}
    for p, d, v in frappe.db.sql(
        """SELECT party, posting_date, SUM(debit - credit) FROM `tabGL Entry`
           WHERE is_cancelled = 0 AND party_type = 'Customer'
             AND party IN %(m)s AND posting_date BETWEEN %(f)s AND %(t)s
           GROUP BY party, posting_date ORDER BY party, posting_date""",
        {"m": tuple(mijozlar), "f": f0, "t": t1},
    ):
        sanalar.setdefault(p, []).append(getdate(d))
        oldingi = yigindi[p][-1] if yigindi.get(p) else flt(baza.get(p))
        yigindi.setdefault(p, []).append(oldingi + flt(v))

    def qarz(mijoz, sana):
        s = sanalar.get(mijoz)
        if not s:
            return flt(baza.get(mijoz))
        i = bisect.bisect_right(s, getdate(sana))
        return yigindi[mijoz][i - 1] if i else flt(baza.get(mijoz))

    return qarz


# ------------------------------------------------------------- haftalar

def haftalar(reja_oyi, gorizont):
    """[(nom, boshi, oxiri)] — taqvim ustunlari.

    `gorizont` = 1 bo'lsa Excel bilan bir xil 4 ustun: 1–7, 8–14, 15–21,
    22–oy oxiri (oxirgisi 28 emas, oy oxirigacha — qisqa qolmasin).
    Katta gorizontda 7 kunlik aylanma oyna (amaliyotdagi 13 haftalik
    prognoz naqshi).
    """
    boshi = get_first_day(getdate(reja_oyi))
    if gorizont <= 1:
        oxiri = get_last_day(boshi)
        return [
            ("1–7 kuni", boshi, add_days(boshi, 6)),
            ("8–14 kuni", add_days(boshi, 7), add_days(boshi, 13)),
            ("15–21 kuni", add_days(boshi, 14), add_days(boshi, 20)),
            ("22–oy oxiri", add_days(boshi, 21), oxiri),
        ]
    natija = []
    for i in range(gorizont):
        f = add_days(boshi, i * 7)
        natija.append((f.strftime("%d.%m") + "–" + add_days(f, 6).strftime("%d.%m"),
                       f, add_days(f, 6)))
    return natija


# ----------------------------------------------------------------- yadro

def hisobla(filters):
    """Har mijoz uchun to'liq taqvim qatori.

    Qaytaradi: (qatorlar, haftalar). Har qator — Excelning «Oylik
    nazorat» varag'idagi bitta qator + reja sanalari tafsiloti.
    """
    filters = frappe._dict(filters or {})
    reja_oyi = get_first_day(getdate(filters.get("reja_oyi") or nowdate()))
    gorizont = int(filters.get("gorizont") or 1)
    bugun = getdate(nowdate())
    hafta_royxati = haftalar(reja_oyi, gorizont)
    gorizont_oxiri = hafta_royxati[-1][2]

    karta_royxati = kartalar(filters)
    if not karta_royxati:
        return [], hafta_royxati
    mijozlar = [k.mijoz for k in karta_royxati]

    # Har davr O'SHA DAVRDA amalda bo'lgan kelishuv bilan hisoblanadi.
    # Davr oxiri doim reja oyi boshlangunga qadar bo'lgani uchun (davr
    # yopilmasa reja ham tuzilmaydi) kelishuv reja oyidan bir kun oldingi
    # holatga olinadi — aylanma bog'liqlik yo'q.
    kelishuv_sanasi = add_days(reja_oyi, -1)
    karta_royxati = [kelishuvni_qolla(k, kelishuv_sanasi) for k in karta_royxati]

    # eng erta davr boshi — bitta GL oynasi hammaga yetsin
    oraliqlar = {k.mijoz: davr_oraligi(k, reja_oyi) for k in karta_royxati}
    eng_erta = min(f for f, _ in oraliqlar.values())
    t_chegara = max(bugun, gorizont_oxiri)

    qarz_at = _qarz_funksiya(mijozlar, eng_erta, t_chegara)
    # davr mijozma-mijoz farq qiladi, lekin amalda 2–3 xil bo'ladi:
    # bir xil oraliqdagilar bitta so'rovga birlashtiriladi
    guruh = defaultdict(list)
    for m, (f, t) in oraliqlar.items():
        guruh[(f, t)].append(m)
    bonus_map, savdo_map = {}, {}
    for (f, t), m_royxat in guruh.items():
        bonus_map.update(_bonus_summa(m_royxat, f, t))
        savdo_map.update(_savdo(m_royxat, f, t))
    tushum_map = _tushum(mijozlar, eng_erta, t_chegara)

    qatorlar = []
    for k in karta_royxati:
        f, t = oraliqlar[k.mijoz]
        q0 = _p(qarz_at(k.mijoz, add_days(f, -1)))
        savdo = _p(savdo_map.get(k.mijoz) or 0)
        bonus = _p(bonus_map.get(k.mijoz) or 0)
        yigilgan = _p(q0 + savdo - bonus)

        if k.get("kelishuv_yoq"):
            # kelishuv yo'q -> ruxsat etilgan qoldiq ham yo'q
            qolishi_mumkin = 0.0
        elif (k.qoldiq_turi or "Foiz") == "Limit":
            qolishi_mumkin = _p(min(flt(k.qoldiq_limiti), max(yigilgan, 0)))
        else:
            # kartada «qoladigan» bo'sh bo'lsa eski maydondan: 100 − yopiladigan
            foiz = (flt(k.qoladigan_foiz) if flt(k.qoladigan_foiz)
                    else max(0.0, 100.0 - flt(k.tolov_foiz)))
            qolishi_mumkin = _p(savdo * foiz / 100.0)

        yopish_rejasi = _p(max(0.0, yigilgan - qolishi_mumkin))

        # tushum: davr boshidan bugungacha (davr ichidagisi ham yopadi)
        tushumlar = [(d, v) for d, v in (tushum_map.get(k.mijoz) or [])
                     if f <= d <= bugun and v > 0]
        bergan = _p(sum(v for _d, v in tushumlar))
        yana = _p(max(0.0, yopish_rejasi - bergan))

        # ---- reja sanalari va ularga tushum taqsimoti (FIFO) ----
        reja = []
        # kelishuvsiz mijozda kelishilgan sana yo'q — sana o'ylab
        # topilmaydi, hammasi «Sanasiz qism» da ko'rinadi
        for sana, ulush in ([] if k.get("kelishuv_yoq") else muddatlar(k, t)):
            reja.append({"sana": sana, "reja": _p(yopish_rejasi * flt(ulush) / 100.0),
                         "ulush": flt(ulush)})
        havza = bergan
        for r in reja:
            yopildi = min(r["reja"], havza)
            r["yopildi"] = _p(yopildi)
            r["qoldi"] = _p(r["reja"] - yopildi)
            havza -= yopildi

        # ---- haftalik ustunlar ----
        hafta_qiymat = {nom: 0.0 for nom, _a, _b in hafta_royxati}
        joylashgan = 0.0
        for r in reja:
            if r["qoldi"] <= BARDOSHLIK:
                continue
            for nom, hf, ht in hafta_royxati:
                if hf <= r["sana"] <= ht:
                    hafta_qiymat[nom] += r["qoldi"]
                    joylashgan += r["qoldi"]
                    break
        # muddati o'tgan reja (gorizontdan oldin qolgan) birinchi ustunda
        # ko'rinsin — pul bu hafta talab qilinadi, kechagi sanada emas
        birinchi = hafta_royxati[0]
        for r in reja:
            if r["qoldi"] > BARDOSHLIK and r["sana"] < birinchi[1]:
                hafta_qiymat[birinchi[0]] += r["qoldi"]
                joylashgan += r["qoldi"]

        sanasiz = _p(max(0.0, yana - joylashgan))
        muddati_otgan = _p(sum(r["qoldi"] for r in reja
                               if r["sana"] < bugun and r["qoldi"] > BARDOSHLIK))

        qatorlar.append(frappe._dict({
            "mijoz": k.mijoz, "nomi": k.nomi, "holat": k.holat,
            "hudud": k.hudud, "masul": k.masul,
            "davr_boshi": f, "davr_oxiri": t,
            "boshlangich_qarz": q0, "davr_savdosi": savdo, "bonus": bonus,
            "qoldiq_turi": "—" if k.get("kelishuv_yoq") else (k.qoldiq_turi or "Foiz"),
            "qolishi_mumkin": qolishi_mumkin,
            "yopish_rejasi": yopish_rejasi,
            "bergan": bergan, "yana": yana,
            "sanasiz": sanasiz, "muddati_otgan": muddati_otgan,
            "joriy_qarz": _p(qarz_at(k.mijoz, bugun)),
            "reja": reja, "haftalar": hafta_qiymat,
            "nazorat": _nazorat(k, q0, savdo, reja, yana, joylashgan, sanasiz),
        }))
    return qatorlar, hafta_royxati


# --------------------------------------------- oylik reja hujjatlari

@frappe.whitelist()
def oylik_rejalarni_yarat(reja_oyi=None, qayta=False):
    """Har oyning 1-sanasida — kelishuvni MUZLATIB oylik reja yaratadi.

    Hisobot jonli hisoblaydi, hujjat esa kelishuvni o'sha kundagi holida
    saqlaydi: kartadagi foiz keyin o'zgarsa ham o'tgan oy rejasi
    buzilmaydi. Mavjud rejaga tegilmaydi (`qayta=1` bo'lsa qoralama
    holatdagilar qayta quriladi) — qo'lda kelishilgan sanalar
    yo'qolmasin.
    """
    reja_oyi = get_first_day(getdate(reja_oyi or nowdate()))
    qatorlar, _hafta = hisobla({"reja_oyi": reja_oyi, "gorizont": 13})
    yaratildi = yangilandi = 0

    for q in qatorlar:
        mavjud = frappe.db.get_value(
            "Mijoz Tolov Rejasi", {"mijoz": q.mijoz, "reja_oyi": reja_oyi},
            ["name", "holat"], as_dict=True)
        if mavjud and not (qayta and mavjud.holat == "Qoralama"):
            continue
        doc = (frappe.get_doc("Mijoz Tolov Rejasi", mavjud.name) if mavjud
               else frappe.new_doc("Mijoz Tolov Rejasi"))
        doc.update({
            "mijoz": q.mijoz, "reja_oyi": reja_oyi,
            "davr_boshi": q.davr_boshi, "davr_oxiri": q.davr_oxiri,
            "boshlangich_qarz": q.boshlangich_qarz,
            "davr_savdosi": q.davr_savdosi, "bonus": q.bonus,
            "qoldiq_turi": q.qoldiq_turi, "qolishi_mumkin": q.qolishi_mumkin,
            "yopish_rejasi": q.yopish_rejasi,
        })
        doc.set("qatorlar", [])
        for r in q.reja:
            doc.append("qatorlar", {
                "kelishilgan_sana": r["sana"], "ulush": r["ulush"],
                "reja_summa": r["reja"], "tushgan": r["yopildi"],
                "qoldi": r["qoldi"], "vada_natija": "Kutilmoqda",
            })
        doc.tushgan_jami = q.bergan
        doc.yana_berishi_kerak = q.yana
        doc.flags.ignore_permissions = True
        doc.save()
        if mavjud:
            yangilandi += 1
        else:
            yaratildi += 1

    frappe.db.commit()
    return {"yaratildi": yaratildi, "yangilandi": yangilandi,
            "reja_oyi": str(reja_oyi)}


@frappe.whitelist()
def reja_qiymatlari(mijoz, reja_oyi):
    """Qo'lda tuzilayotgan rejaning SARLAVHA raqamlari.

    «Bo'lib to'lash» oqimi (egasi, 2026-12-12): tovar qarzga beriladi va
    sotuvchi dasturga «shu sanagacha buncha, u sanagacha buncha» deb
    kiritadi. Summalarni odam yozadi, lekin davr/qarz/savdo/bonus va
    yopish rejasi qo'lda hisoblanmaydi — shu funksiya to'ldiradi.
    """
    qatorlar, _hafta = hisobla({"mijoz": mijoz, "reja_oyi": reja_oyi,
                                "gorizont": 13})
    if not qatorlar:
        frappe.throw(frappe._("{0} da to'lov kelishuvi yo'q — avval "
                              "kartadagi «Qoldiq turi» ni to'ldiring")
                     .format(mijoz))
    q = qatorlar[0]
    return {
        "davr_boshi": str(q.davr_boshi), "davr_oxiri": str(q.davr_oxiri),
        "boshlangich_qarz": q.boshlangich_qarz, "davr_savdosi": q.davr_savdosi,
        "bonus": q.bonus, "qoldiq_turi": q.qoldiq_turi,
        "qolishi_mumkin": q.qolishi_mumkin, "yopish_rejasi": q.yopish_rejasi,
        "tushgan_jami": q.bergan, "yana_berishi_kerak": q.yana,
        "taklif": [{"kelishilgan_sana": str(r["sana"]), "ulush": r["ulush"],
                    "reja_summa": r["reja"]} for r in q.reja],
    }


def rejani_yangila(doc):
    """Bitta rejaning FAKT qismini GL'dan qayta o'qiydi.
    Reja summalari va kelishilgan sanalarga tegilmaydi — ular kelishuv."""
    bugun = getdate(nowdate())
    tushumlar = _tushum([doc.mijoz], doc.davr_boshi, bugun)
    havza = sum(v for _d, v in (tushumlar.get(doc.mijoz) or []) if v > 0)
    doc.tushgan_jami = _p(havza)

    for r in sorted(doc.qatorlar, key=lambda x: getdate(x.kelishilgan_sana)):
        yopildi = min(flt(r.reja_summa), havza)
        r.tushgan = _p(yopildi)
        r.qoldi = _p(flt(r.reja_summa) - yopildi)
        havza -= yopildi
        r.vada_natija = _vada_natija(r, bugun)

    doc.yana_berishi_kerak = _p(max(0.0, flt(doc.yopish_rejasi) - flt(doc.tushgan_jami)))


def _vada_natija(r, bugun):
    """Va'da natijasi — tushum bo'yicha avto. Reyting shundan chiqadi,
    shuning uchun qo'lda tahrirlanmaydi (maydon read_only)."""
    muddat = getdate(r.vada_sana or r.kelishilgan_sana)
    if muddat >= bugun:
        return "Kutilmoqda"
    if flt(r.qoldi) <= BARDOSHLIK:
        return "Bajarildi"
    return "Qisman" if flt(r.tushgan) > BARDOSHLIK else "Buzildi"


@frappe.whitelist()
def vada_reytingi(mijoz, oy_soni=6):
    """Mijozning va'da bajarish foizi (SAP/NetSuite naqshi).

    Prognozda og'irlik sifatida ishlatiladi: doim to'laydigan mijozning
    500 mln'i va yarmini to'laydiganning 500 mln'i bir xil emas.
    Yangi mijozda tarix yo'q — None qaytadi (jazolanmaydi).
    """
    chegara = get_first_day(add_months(getdate(nowdate()), -int(oy_soni)))
    satrlar = frappe.db.sql(
        """SELECT q.vada_natija, COUNT(*) FROM `tabMijoz Tolov Reja Qatori` q
           INNER JOIN `tabMijoz Tolov Rejasi` p ON p.name = q.parent
           WHERE p.mijoz = %(m)s AND p.reja_oyi >= %(f)s
             AND IFNULL(q.vada_natija, '') NOT IN ('', 'Kutilmoqda')
           GROUP BY q.vada_natija""",
        {"m": mijoz, "f": chegara})
    if not satrlar:
        return None
    ball = {"Bajarildi": 1.0, "Qisman": 0.5, "Buzildi": 0.0}
    jami = sum(n for _nat, n in satrlar)
    yigindi = sum(ball.get(nat, 0.0) * n for nat, n in satrlar)
    return round(100.0 * yigindi / jami, 1) if jami else None


def _nazorat(k, q0, savdo, reja, yana, joylashgan, sanasiz):
    """Excel «Nazorat» ustunining ekvivalenti — ma'lumot nuqsoni belgisi."""
    if k.get("kelishuv_yoq"):
        return "Kelishuv yo'q"
    if (k.qoldiq_turi or "") == "Limit" and flt(k.qoldiq_limiti) <= 0:
        return "Limit kiritilmagan"
    if not reja:
        return "To'lov kuni kelishilmagan"
    if yana > BARDOSHLIK and sanasiz > BARDOSHLIK and joylashgan <= BARDOSHLIK:
        return "Sana gorizontdan tashqarida"
    if sanasiz > BARDOSHLIK:
        return "Sana kelishilsin"
    if not savdo and q0 > BARDOSHLIK:
        return "Davrda savdo yo'q — eski qarz"
    return ""
