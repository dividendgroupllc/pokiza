# Copyright (c) 2026, Sardorbek and contributors
# For license information, please see license.txt

"""Kartochka Tahlili — Mijoz Kartochkasi bo'yicha to'liq nazorat hisoboti.

Besh ko'rinish («Кўриниш» filtri, Akt Sverka naqshi):
  * Qarz nazorati — ASOSIY: mijoz bo'yicha BITTA joriy qator — joriy
    qoldiq, kelishuv bo'yicha ruxsat etilgan qarz, oshgan summa, kechikkan
    kunlar, muddat kelmagan majburiyat, qarz yoshi, limit, GL farq.
    Tepadagi kartalar shu qatorlardan hisoblanadi.
  * To'lov intizomi — xuddi shu raqamlarning oyma-oy izohi: shu oyda
    olingan tovar, kelishuv bo'yicha yopilishi kerak qism, muddat, FIFO
    bo'yicha yopilgan va yopilmagan qism, oshgan.

    HISOB MODELI (ikki ko'rinish uchun bitta — `_intizom_shkala`):
    har mijoz uchun bitta FIFO majburiyat o'qi quriladi —
    hisob boshidagi qoldiq (muddati: hisob boshi) + har sotuv kuni uchun
    S_d x foiz/100 (muddati: keyingi oyning tolov_kuni, NAXT da faktura
    kunining o'zi) + GL bilan farq. To'lovlar eng qadimgi muddatdan
    boshlab yopiladi. Har so'm shkalada BIR MARTA turganidan oy
    qatorlarining yig'indisi mijozning umumiy oshgan summasiga teng.
    (Eski formula oy qatorlarini mustaqil hisoblab, kumulyativ GL qarzni
    har oyda qayta «oshgan» ga qo'shar — bir xil qarz takror sanalardi.)
  * Mijozlar kesimi — har kartochka bo'yicha hamma narsa: qator
    statistikasi, marja, davr ichidagi savdo, qamrov (sotilgan-u
    kartochkada yo'q SKU / kartochkada bor-u sotilmagan SKU), GL qarz,
    oshgan va kechikkan kun, limit, to'lov sharti, «oldingi tovar
    yopilmagan» (H5), joriy oy maqsadi vs fakt, oxirgi o'zgarish sanasi
    va «Muammolar» xulosasi;
  * Qatorlar kesimi — har SKU qatori: kartochka narxi/marjasi, JORIY davr
    tannarxi bilan farq (eskirganlik), oxirgi sotuv narxi bilan farq,
    Item Price sinxron holati, oxirgi narx o'zgarishi;
  * O'zgarishlar jurnali — Kartochka Ozgarish Jurnali davr bo'yicha.

MANBALAR: kartochka jadvallari, Sales Invoice (davr filtri, faqat sotuv
guruhlari), GL Entry (qarz — to_date holatiga; to'lov — SI'dan tashqari
voucher), Item Price (mijoz kesimi, pokiza.api.narx sinxronining nusxasi),
Tannarx Davri (davr_map — joriy normativ tannarx), Kartochka Ozgarish
Jurnali.

ESLATMA: qatordagi `tannarx` kartochkaga yozilgan NUSXA, «Joriy tannarx»
esa bugungi Tannarx Davridan — farqi «eskirgan tannarx» belgisi. Hisobotlar
puli schyotdagi muzlatilgan nusxadan yuradi, bu yerdagi farq faqat
kartochkani yangilash kerakligini ko'rsatadi.
"""

import bisect

import frappe
from frappe import _
from frappe.utils import (add_days, add_months, flt, get_first_day,
                          get_last_day, getdate, nowdate)

from pokiza.guruhlar import sotuv_guruhlari

# Mijoz Oylik Maqsad doctype'idagi Select bilan bir xil tartib
OYLAR = ("Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
         "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr")
TANNARX_FARQ_CHEGARA = 1  # so'm — bundan katta farq «eskirgan» hisoblanadi
BARDOSHLIK = 1000  # so'm — nazorat C2 bilan bir xil: shundan kichik farq buzish emas
PUL = 2  # pul ustunlari shu aniqlikka yaxlitlanadi (294 956 838,016 muammosi)


def _p(x):
    """Pul qiymatini yaxlitlash."""
    return flt(flt(x), PUL)


def _chegara(x):
    """BARDOSHLIK dan kichik farq nol — tiyin darajasidagi qoldiq
    «buzildi» deb ko'rinmasin (Suvonov 1 380 so'm, Zieyvuddinov 491 so'm)."""
    v = flt(x)
    return 0.0 if abs(v) <= BARDOSHLIK else _p(v)


def execute(filters=None):
    filters = frappe._dict(filters or {})
    korinish = filters.get("korinish") or "Qarz nazorati"
    if korinish == "To'lov intizomi":
        return _tolov_intizomi(filters)
    if korinish == "Mijozlar kesimi":
        return _mijozlar_kesimi(filters)
    if korinish == "Qatorlar kesimi":
        return _qatorlar_kesimi(filters)
    if korinish == "O'zgarishlar jurnali":
        return _jurnal_kesimi(filters)
    return _qarz_nazorati(filters)


# ---------------------------------------------------------------- manbalar

def _kartochkalar(filters):
    """2026-12-04: kartochka Customer ichida. «Kartochkali mijoz» ta'rifi:
    karta qatori BOR, yoki holat kiritilgan (bo'sh/qoralama kartochkalar ham
    ko'rinsin — «Aktiv qator yo'q» muammosi bilan), yoki to'lov kelishuvi
    (tolov_foiz / oldingi tovar sharti) bor Customer. name == mijoz (eski
    autoname field:mijoz ham shunday edi, hisobot ichki tuzilishi
    o'zgarmadi)."""
    shart, qiymat = ["""(
        EXISTS (SELECT 1 FROM `tabMijoz Kartochka Qatori` q
                WHERE q.parent = c.name AND q.parenttype = 'Customer'
                  AND q.parentfield = 'custom_karta_qatorlar')
        OR IFNULL(c.custom_karta_holat, '') != ''
        OR IFNULL(c.custom_tolov_foiz, 0) > 0
        OR IFNULL(c.custom_oldingi_tovar_sharti, 0) = 1)"""], {}
    if filters.get("mijoz"):
        shart.append("c.name = %(mijoz)s")
        qiymat["mijoz"] = filters.mijoz
    if filters.get("holat"):
        shart.append("c.custom_karta_holat = %(holat)s")
        qiymat["holat"] = filters.holat
    return frappe.db.sql(
        """
        SELECT c.name AS name, c.name AS mijoz,
               c.custom_karta_holat AS holat, c.custom_hudud AS hudud,
               c.custom_masul AS masul, c.custom_bonus_foiz AS bonus_foiz,
               c.custom_limit_summa AS limit_summa,
               c.custom_tolov_sharti AS tolov_sharti,
               c.custom_tolov_foiz AS tolov_foiz,
               c.custom_tolov_kuni AS tolov_kuni,
               c.custom_kartochka_sana AS kartochka_sana,
               c.custom_oldingi_tovar_sharti AS oldingi_tovar_sharti
        FROM `tabCustomer` c
        WHERE %s ORDER BY c.name
        """ % " AND ".join(shart),
        qiymat,
        as_dict=True,
    )


def _qator_map(kartochka_nomlari):
    """{mijoz: [qatorlar]} — barcha child qatorlar bitta so'rovda."""
    if not kartochka_nomlari:
        return {}
    natija = {}
    for r in frappe.db.sql(
        """
        SELECT parent, sku, sku_nomi, norma, status, amal_sana,
               sotuv_narxi, bonus_foiz, bonus_keyin_narx, tannarx,
               marja_som, marja_foiz
        FROM `tabMijoz Kartochka Qatori`
        WHERE parenttype = 'Customer' AND parentfield = 'custom_karta_qatorlar'
          AND parent IN %(k)s
        ORDER BY parent, idx
        """,
        {"k": tuple(kartochka_nomlari)},
        as_dict=True,
    ):
        natija.setdefault(r.parent, []).append(r)
    return natija


def _savdo_map(mijozlar, f, t):
    """{(mijoz, sku): {kg, summa, oxirgi_narx, oxirgi_sana}} — davr savdosi.

    Faqat sotuv guruhlari (xizmat/boshqa itemlar qamrov tahlilini
    bulg'amasin). ORDER BY DESC tufayli birinchi uchragan qator —
    oxirgi sotuv narxi (kartochka.py'dagi _tarix_qatorlari naqshi).
    """
    if not mijozlar:
        return {}
    rows = frappe.db.sql(
        """
        SELECT si.customer, sii.item_code, sii.stock_qty, sii.base_amount,
               sii.rate, si.posting_date
        FROM `tabSales Invoice` si
        JOIN `tabSales Invoice Item` sii ON sii.parent = si.name
        JOIN `tabItem` it ON it.name = sii.item_code
        WHERE si.docstatus = 1 AND si.is_return = 0
          AND si.customer IN %(m)s
          AND si.posting_date BETWEEN %(f)s AND %(t)s
          AND it.item_group IN %(g)s
        ORDER BY si.posting_date DESC, si.creation DESC
        """,
        {"m": tuple(mijozlar), "f": f, "t": t, "g": sotuv_guruhlari()},
        as_dict=True,
    )
    natija = {}
    for r in rows:
        d = natija.setdefault(
            (r.customer, r.item_code),
            {"kg": 0.0, "summa": 0.0,
             "oxirgi_narx": flt(r.rate), "oxirgi_sana": r.posting_date},
        )
        d["kg"] += flt(r.stock_qty)
        d["summa"] += flt(r.base_amount)
    return natija


def _qarz_map(mijozlar, sana):
    """{mijoz: GL qoldiq} sana holatiga (debet − kredit = bizga qarzi).
    Nazorat C2 bilan bir xil manba: GL, SI.outstanding emas."""
    if not mijozlar:
        return {}
    return {p: flt(v) for p, v in frappe.db.sql(
        """
        SELECT party, SUM(debit - credit) FROM `tabGL Entry`
        WHERE is_cancelled = 0 AND party_type = 'Customer'
          AND party IN %(m)s AND posting_date <= %(s)s
        GROUP BY party
        """,
        {"m": tuple(mijozlar), "s": sana},
    )}


def _item_price_map(mijozlar):
    """{(mijoz, sku): narx} — pokiza.api.narx sinxroni yozgan mijoz narxlari."""
    from pokiza.api.narx import PRAYS_LIST
    if not mijozlar:
        return {}
    return {(c, i): flt(n) for c, i, n in frappe.db.sql(
        """
        SELECT customer, item_code, price_list_rate FROM `tabItem Price`
        WHERE price_list = %(p)s AND customer IN %(m)s
        """,
        {"p": PRAYS_LIST, "m": tuple(mijozlar)},
    )}


def _jurnal_oxirgi(mijozlar):
    """({mijoz: oxirgi o'zgarish}, {(mijoz, sku): oxirgi narx o'zgarishi})."""
    if not mijozlar:
        return {}, {}
    umumiy = dict(frappe.db.sql(
        """
        SELECT mijoz, MAX(creation) FROM `tabKartochka Ozgarish Jurnali`
        WHERE mijoz IN %(m)s GROUP BY mijoz
        """,
        {"m": tuple(mijozlar)},
    ))
    narx = {(m, s): v for m, s, v in frappe.db.sql(
        """
        SELECT mijoz, sku, MAX(creation) FROM `tabKartochka Ozgarish Jurnali`
        WHERE mijoz IN %(m)s AND maydon = 'sotuv_narxi' GROUP BY mijoz, sku
        """,
        {"m": tuple(mijozlar)},
    )}
    return umumiy, narx


def _maqsad_map(kartochka_nomlari, sana):
    """{mijoz: (maqsad_kg, maqsad_summa)} — sana tushgan oy uchun."""
    if not kartochka_nomlari:
        return {}
    d = getdate(sana)
    return {p: (flt(kg), flt(s)) for p, kg, s in frappe.db.sql(
        """
        SELECT parent, maqsad_kg, maqsad_summa FROM `tabMijoz Oylik Maqsad`
        WHERE parenttype = 'Customer' AND parentfield = 'custom_oylik_maqsadlar'
          AND parent IN %(k)s AND yil = %(y)s AND oy = %(o)s
        """,
        {"k": tuple(kartochka_nomlari), "y": d.year, "o": OYLAR[d.month - 1]},
    )}


def _oy_fakt_map(mijozlar, sana):
    """{mijoz: (kg, summa)} — sana tushgan TO'LIQ oy savdosi (maqsad bilan
    solishtirish uchun; davr filtri oyga teng bo'lmasligi mumkin)."""
    if not mijozlar:
        return {}
    d = getdate(sana)
    return {c: (flt(kg), flt(s)) for c, kg, s in frappe.db.sql(
        """
        SELECT si.customer, SUM(sii.stock_qty), SUM(sii.base_amount)
        FROM `tabSales Invoice` si
        JOIN `tabSales Invoice Item` sii ON sii.parent = si.name
        JOIN `tabItem` it ON it.name = sii.item_code
        WHERE si.docstatus = 1 AND si.is_return = 0
          AND si.customer IN %(m)s
          AND si.posting_date BETWEEN %(f)s AND %(t)s
          AND it.item_group IN %(g)s
        GROUP BY si.customer
        """,
        {"m": tuple(mijozlar), "f": get_first_day(d), "t": get_last_day(d),
         "g": sotuv_guruhlari()},
    )}


def _si_kunlik(mijozlar, f, t):
    """{mijoz: {sana: summa}} — SI kunlik yig'indisi (C2 kabi: docstatus=1,
    is_return filtrisiz — qaytarish manfiy summa bilan o'zi kamaytiradi)."""
    if not mijozlar:
        return {}
    natija = {}
    for c, d, v in frappe.db.sql(
        """
        SELECT customer, posting_date, SUM(base_grand_total)
        FROM `tabSales Invoice`
        WHERE docstatus = 1 AND customer IN %(m)s
          AND posting_date BETWEEN %(f)s AND %(t)s
        GROUP BY customer, posting_date
        """,
        {"m": tuple(mijozlar), "f": f, "t": t},
    ):
        natija.setdefault(c, {})[getdate(d)] = flt(v)
    return natija


def _pul_kunlik(mijozlar, f, t):
    """{mijoz: {sana: to'lov}} — GL bo'yicha haqiqiy pul tushumi
    (voucher_type != 'Sales Invoice', ya'ni savdo nachisleniyasi emas)."""
    if not mijozlar:
        return {}
    natija = {}
    for c, d, v in frappe.db.sql(
        """
        SELECT party, posting_date, SUM(credit - debit)
        FROM `tabGL Entry`
        WHERE is_cancelled = 0 AND party_type = 'Customer'
          AND voucher_type != 'Sales Invoice'
          AND party IN %(m)s AND posting_date BETWEEN %(f)s AND %(t)s
        GROUP BY party, posting_date
        """,
        {"m": tuple(mijozlar), "f": f, "t": t},
    ):
        natija.setdefault(c, {})[getdate(d)] = flt(v)
    return natija


def _qarz_funksiya(mijozlar, f0, t1):
    """qarz(mijoz, sana) — GL qoldiqni istalgan sanaga beradigan funksiya.

    Har (mijoz, muddat) juftiga alohida GL so'rovi yubormaslik uchun:
    bitta so'rovda f0 dan oldingi bazaviy qoldiq, ikkinchisida f0..t1
    oralig'idagi kunlik o'zgarishlar olinadi, qoldiq prefiks-yig'indi
    (bisect) bilan topiladi."""
    if not mijozlar:
        return lambda m, s: 0.0

    baza = {p: flt(v) for p, v in frappe.db.sql(
        """
        SELECT party, SUM(debit - credit) FROM `tabGL Entry`
        WHERE is_cancelled = 0 AND party_type = 'Customer'
          AND party IN %(m)s AND posting_date < %(f)s
        GROUP BY party
        """,
        {"m": tuple(mijozlar), "f": f0},
    )}
    sanalar, yigindi = {}, {}
    for p, d, v in frappe.db.sql(
        """
        SELECT party, posting_date, SUM(debit - credit) FROM `tabGL Entry`
        WHERE is_cancelled = 0 AND party_type = 'Customer'
          AND party IN %(m)s AND posting_date BETWEEN %(f)s AND %(t)s
        GROUP BY party, posting_date ORDER BY party, posting_date
        """,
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


def _oxirgi_faktura(mijozlar, sana):
    """{mijoz: (sana, summa)} — sanagacha oxirgi fakturasi (H5 sharti uchun)."""
    if not mijozlar:
        return {}
    return {c: (d, flt(v)) for c, d, v in frappe.db.sql(
        """
        SELECT customer, posting_date, base_grand_total FROM (
            SELECT customer, posting_date, base_grand_total,
                   ROW_NUMBER() OVER (PARTITION BY customer
                                      ORDER BY posting_date DESC, creation DESC) rn
            FROM `tabSales Invoice`
            WHERE docstatus = 1 AND is_return = 0
              AND customer IN %(m)s AND posting_date <= %(s)s
        ) t WHERE rn = 1
        """,
        {"m": tuple(mijozlar), "s": sana},
    )}


# --------------------------------------------- FIFO majburiyat shkalasi

UZOQ = getdate("2999-12-31")  # muddati yo'q (kelishuvsiz) majburiyat uchun


def _oraliq(kunlik, f, t):
    return sum(v for d, v in (kunlik or {}).items() if f <= d <= t)


def _muddat_sana(sana, kuni):
    """Kelishuv bo'yicha to'lov muddati. kuni=0 (NAXT) — faktura kunining
    o'zi (oldin oy oxiriga surilardi, bu naqd shartni yumshatib yuborardi)."""
    d = getdate(sana)
    if not kuni:
        return d
    return add_days(get_first_day(add_months(d, 1)), int(kuni) - 1)


def _kelishuv_bor(k, filters):
    """Mijozda amal qiladigan to'lov kelishuvi bormi.
    «faqat_tasdiqlangan» yonganda qoralama kartochka shart sifatida
    ishlamaydi (hozir 37/37 qoralama, shuning uchun default o'chiq)."""
    if flt(k.tolov_foiz) <= 0:
        return False
    if filters.get("faqat_tasdiqlangan") and k.holat != "Tasdiqlangan":
        return False
    return True


def _nazorat_kartalari(filters):
    """Kartochkali mijozlar + («barcha_qarzdorlar» da) GL'da qoldig'i bor
    kartochkasizlar. Ikkinchisisiz hisobotning «jami qarz» ko'rsatkichi
    bosh kitob bilan hech qachon tenglashmaydi: _kartochkalar() faqat
    kartochkasi bor Customer'ni qaytaradi."""
    kartalar = _kartochkalar(filters)
    for k in kartalar:
        k.kartochka = 1
    if not filters.get("barcha_qarzdorlar") or filters.get("holat"):
        return kartalar

    bor = {k.mijoz for k in kartalar}
    shart = ["is_cancelled = 0", "party_type = 'Customer'",
             "posting_date <= %(s)s"]
    qiymat = {"s": filters.to_date, "b": BARDOSHLIK}
    if filters.get("mijoz"):
        shart.append("party = %(m)s")
        qiymat["m"] = filters.mijoz
    for p, in frappe.db.sql(
        """
        SELECT party FROM `tabGL Entry` WHERE %s
        GROUP BY party HAVING SUM(debit - credit) > %%(b)s
        """ % " AND ".join(shart),
        qiymat,
    ):
        if p in bor:
            continue
        kartalar.append(frappe._dict({
            "name": p, "mijoz": p, "kartochka": 0, "holat": None,
            "hudud": None, "masul": None, "bonus_foiz": 0,
            "limit_summa": 0, "tolov_sharti": None, "tolov_foiz": 0,
            "tolov_kuni": 0, "kartochka_sana": None,
            "oldingi_tovar_sharti": 0,
        }))
    kartalar.sort(key=lambda k: k.mijoz)
    return kartalar


def _intizom_shkala(kartalar, filters):
    """(shkala, qarz_at, T, f0) — har mijoz uchun bitta FIFO majburiyat o'qi.

    MUAMMO (eski formula): oy qatori mustaqil hisoblanardi —
    `oshgan = GL qarz(kumulyativ) − shu oy ulushi`. Eski kechikkan qarz
    har keyingi oy qatorida qayta `oshgan` ga tushib, tepadagi «Buzilgan
    summa» kartasi bir xil qarzni bir necha marta sanardi.

    YECHIM: mijozning har so'm qarzi bitta vaqt o'qiga BIR MARTA qo'yiladi,
    to'lovlar esa eng qadimgi muddatdan boshlab yopiladi.

    Hisob oynasi: `boshi` = hisob boshi, «shart_sanasidan» da
    max(hisob boshi, kartochka sanasi) — kelishuv kuchga kirgan kun.
    Undan oldingi hamma narsa BITTA ochilish qoldig'i (`qoldiq`), muddati
    oynadagi birinchi to'lov sanasi: shart eski oylarga retroaktiv
    qo'llanmaydi, lekin kelishuvga kirgan qarz yopilishi kerak.

    Majburiyat tarkibi (har sotuv kuni ikkiga bo'linadi — nazorat C2
    formulasining umumlashmasi):
      * `a` — S_d x foiz/100, muddati keyingi oyning tolov_kuni (NAXT da
        faktura kunining o'zi);
      * `b` — qolgan (100−foiz)% ulush, muddati undan keyingi muddat.
        Shu tufayli muddat D holatida talab = «oldingi oylar to'liq +
        shu oyning foiz% qismi», ya'ni ruxsat etilgan qarz = shu oyning
        (100−foiz)% qismi + muddatgacha olingan yangi tovar — C2 bilan
        aynan bir xil. Bu ulush shkalada bo'lmasa, to'lovlar havzasi
        majburiyatdan katta bo'lib, hamma narsa «yopilgan» ko'rinardi.
      * `qoldiq` — oynagacha yig'ilgan GL qoldiq (bir marta, takrorsiz);
      * `gl` — Sales Invoice'siz debet: GL to'lov kunlarining manfiy
        qoldig'i (qo'lda jurnal, hisobdan chiqarish) va GL bilan
        (qoldiq + SI − to'lov) farqi. Muddati T+1 — kelishuv buzilishi
        deb hisoblanmaydi, lekin qarzdan tushib ham qolmaydi;
      * `shartsiz` — kelishuvi yo'q mijozning qarzi. Muddati yo'q: na
        «oshgan», na «muddat kelmagan» — alohida ustunda ko'rinadi.

    Natijada qarz to'liq uchga bo'linadi va GL bilan tenglashadi:
        Joriy qarz = Oshgan + Muddat kelmagan + Kelishuvsiz.

    Qaytarish (`is_return` SI manfiy summa) to'lov emas — majburiyatni
    kamaytiradi, shuning uchun manfiy summa pul havzasiga qo'shiladi.
    """
    bugun = getdate(nowdate())
    T = min(getdate(filters.to_date), bugun)
    f0 = getdate(filters.get("hisob_boshi")
                 or get_first_day(getdate(filters.from_date)))
    if f0 > T:
        f0 = get_first_day(T)

    mijozlar = [k.mijoz for k in kartalar]
    si = _si_kunlik(mijozlar, f0, T)
    pul = _pul_kunlik(mijozlar, f0, T)
    qarz_at = _qarz_funksiya(mijozlar, f0, T)

    shkala = {}
    for k in kartalar:
        kelishuv = _kelishuv_bor(k, filters)
        kuni = int(k.tolov_kuni or 0)
        boshi = f0
        if kelishuv and filters.get("shart_sanasidan") and k.kartochka_sana:
            boshi = max(f0, getdate(k.kartochka_sana))

        kunlar = {d: v for d, v in (si.get(k.mijoz) or {}).items() if d >= boshi}
        tolovlar = {d: v for d, v in (pul.get(k.mijoz) or {}).items() if d >= boshi}
        q0 = flt(qarz_at(k.mijoz, add_days(boshi, -1)))
        qarz = flt(qarz_at(k.mijoz, T))
        si_jami = sum(kunlar.values())
        # SI'siz debet (qo'lda jurnal) to'lovni netlab yubormasin — aks holda
        # butun qarzi jurnaldan bo'lgan mijoz shkaladan tushib qolardi
        pul_jami = sum(v for v in tolovlar.values() if v > 0)
        boshqa_debet = sum(-v for v in tolovlar.values() if v < 0)
        gl_farq = qarz - (q0 + si_jami + boshqa_debet - pul_jami)

        oblig, qoshimcha_pul = [], 0.0

        def qosh(sana, oy, muddat, summa, tur):
            if abs(flt(summa)) > 0.0001:
                oblig.append({"sana": sana, "oy": oy, "muddat": muddat,
                              "summa": flt(summa), "tur": tur})

        if not kelishuv:
            # hukm qilmaymiz: butun qarz «kelishuvsiz» ustunida
            qosh(None, None, None, qarz, "shartsiz")
        else:
            if abs(q0) > BARDOSHLIK:
                qosh(None, None, _muddat_sana(add_days(boshi, -1), kuni),
                     q0, "qoldiq")
            qoshimcha = boshqa_debet + max(gl_farq, 0.0)
            if qoshimcha > BARDOSHLIK:
                qosh(None, None, add_days(T, 1), qoshimcha, "gl")
            if gl_farq < -BARDOSHLIK:
                qoshimcha_pul = -gl_farq
            for d in sorted(kunlar):
                s = flt(kunlar[d])
                if not s:
                    continue
                birinchi = s * flt(k.tolov_foiz) / 100
                qosh(d, get_first_day(d), _muddat_sana(d, kuni), birinchi, "a")
                qosh(d, get_first_day(d),
                     _muddat_sana(add_months(d, 1), kuni), s - birinchi, "b")

        # muddati borlar — muddat tartibida, muddatsizlar navbat oxirida
        oblig.sort(key=lambda o: (o["muddat"] or UZOQ,
                                  o["sana"] or (o["muddat"] or UZOQ)))
        havza = max(pul_jami + qoshimcha_pul, 0.0) if kelishuv else 0.0
        # Qaytarishlar (manfiy majburiyat) OLDIN havzaga qo'shiladi: muddat
        # tartibida oxirida qolsa, krediti sarflanmay qarz oshib ketardi
        for o in oblig:
            if o["summa"] < 0:
                havza += -o["summa"]
                o["tolangan"], o["qoldiq"] = o["summa"], 0.0
        for o in oblig:
            if o["summa"] < 0:
                continue
            t = min(o["summa"], havza)
            o["tolangan"], o["qoldiq"] = t, o["summa"] - t
            havza -= t

        oshgan = sum(o["qoldiq"] for o in oblig
                     if o["muddat"] and o["muddat"] <= T)
        kelmagan = sum(o["qoldiq"] for o in oblig
                       if o["muddat"] and o["muddat"] > T)
        shartsiz = sum(o["qoldiq"] for o in oblig if not o["muddat"])
        kechikkan = [o["muddat"] for o in oblig
                     if o["muddat"] and o["muddat"] <= T
                     and o["qoldiq"] > BARDOSHLIK]

        shkala[k.mijoz] = frappe._dict({
            "oblig": oblig, "kunlar": kunlar, "tolovlar": tolovlar,
            "boshi": boshi, "q0": q0, "qarz": qarz, "si_jami": si_jami,
            "pul_jami": pul_jami, "gl_farq": gl_farq,
            "oshgan": oshgan, "kelmagan": kelmagan, "shartsiz": shartsiz,
            "avans": havza,
            "kechikkan_kun": (T - min(kechikkan)).days if kechikkan else None,
            "qarz_yoshi": _qarz_yoshi(kunlar, q0, pul_jami, boshi, T),
            "kelishuv": kelishuv,
        })
    return shkala, qarz_at, T, f0


def _qarz_yoshi(kunlar, q0, pul_jami, f0, T):
    """Eng qadimgi yopilmagan faktura yoshi (kun) — kelishuvdan qat'i nazar.
    To'lovlar 100% FIFO bilan eski fakturalarga yopiladi (aging naqshi)."""
    navbat = ([(f0, q0)] if q0 > BARDOSHLIK else []) + \
             [(d, flt(kunlar[d])) for d in sorted(kunlar) if flt(kunlar[d]) > 0]
    havza = max(flt(pul_jami), 0.0)
    for d, s in navbat:
        if havza >= s:
            havza -= s
            continue
        return (T - d).days
    return None


def _mijoz_qatorlari(kartalar, shkala):
    """Mijoz bo'yicha BITTA joriy qator — tepadagi kartalar ham shundan."""
    qatorlar = []
    for k in kartalar:
        sh = shkala.get(k.mijoz)
        if not sh:
            continue
        oshgan = _chegara(sh.oshgan)
        kelmagan, shartsiz = _chegara(sh.kelmagan), _chegara(sh.shartsiz)
        if abs(sh.qarz) <= BARDOSHLIK and not oshgan and not kelmagan:
            continue
        limit_oshdi = flt(k.limit_summa) > 0 and sh.qarz > flt(k.limit_summa)
        holat = ("buzildi" if oshgan else
                 "to'lashi kerak" if kelmagan else
                 "kelishuv yo'q" if shartsiz else
                 "bajarildi" if sh.kelishuv else "kelishuv yo'q")
        qatorlar.append({
            "mijoz": k.mijoz,
            "kartochka": (k.holat or _("Holat yo'q")) if k.kartochka
                         else _("Kartochka yo'q"),
            "shart": k.tolov_sharti or (
                "%g%% / %s-sana" % (flt(k.tolov_foiz), k.tolov_kuni or 0)
                if sh.kelishuv else ""),
            "qarz": _p(sh.qarz),
            "ruxsat_qarz": _p(sh.qarz - oshgan),
            "oshgan": oshgan or None,
            "kechikkan_kun": sh.kechikkan_kun,
            "kelmagan": kelmagan or None,
            "shartsiz": shartsiz or None,
            "qarz_yoshi": sh.qarz_yoshi,
            "avans": _chegara(sh.avans) or None,
            "limit_summa": _p(k.limit_summa) or None,
            "limit_holat": _("LIMIT OSHDI") if limit_oshdi else "",
            "gl_farq": _chegara(sh.gl_farq) or None,
            "holat": holat,
            "masul": k.masul,
            "hudud": k.hudud,
            "_limit_oshdi": limit_oshdi,
        })
    return qatorlar


def _nazorat_xulosa(qatorlar):
    """Kartalar MIJOZ kesimidan — oy qatorlari yig'indisidan emas, shuning
    uchun bir xil qarz qayta sanalmaydi."""
    def s(maydon, qayerdan=None):
        return _p(sum(flt(r[maydon]) for r in (qayerdan or qatorlar)))

    buzgan = [r for r in qatorlar if r["holat"] == "buzildi"]
    shartsiz = [r for r in qatorlar if flt(r["shartsiz"])]
    limit = [r for r in qatorlar if r["_limit_oshdi"]]
    return [
        {"value": s("qarz"), "label": _("Jami qarz (GL)"),
         "datatype": "Currency"},
        {"value": len(qatorlar), "label": _("Qarzdor mijoz"), "datatype": "Int"},
        {"value": len(buzgan), "label": _("Buzgan mijoz"), "datatype": "Int",
         "indicator": "Red" if buzgan else "Green"},
        {"value": s("oshgan"), "label": _("Oshgan (muddati o'tgan)"),
         "datatype": "Currency", "indicator": "Red" if buzgan else "Green"},
        {"value": s("kelmagan"), "label": _("Majburiyat (muddat kelmagan)"),
         "datatype": "Currency", "indicator": "Orange"},
        {"value": s("shartsiz"),
         "label": _("Kelishuvsiz qarz ({0} mijoz)").format(len(shartsiz)),
         "datatype": "Currency", "indicator": "Orange" if shartsiz else "Green"},
        {"value": len(limit), "label": _("Limit oshgan mijoz"), "datatype": "Int",
         "indicator": "Red" if limit else "Green"},
    ]


# ---------------------------------------------------- 1. Qarz nazorati

def _qarz_nazorati(filters):
    """Mijoz bo'yicha bitta joriy qator: qoldiq, ruxsat etilgan qarz,
    oshgan summa, kechikkan kun. Takror sanash yo'q."""
    kartalar = _nazorat_kartalari(filters)
    shkala, _qarz_at, _T, _f0 = _intizom_shkala(kartalar, filters)
    barcha = _mijoz_qatorlari(kartalar, shkala)
    xulosa = _nazorat_xulosa(barcha)

    data = barcha
    if filters.get("faqat_muammoli"):
        data = [r for r in barcha
                if r["holat"] != "bajarildi" or r["_limit_oshdi"]]
    data.sort(key=lambda r: (-flt(r["oshgan"]), -flt(r["qarz"])))

    columns = [
        {"fieldname": "mijoz", "label": _("Mijoz"), "fieldtype": "Link", "options": "Customer", "width": 200},
        {"fieldname": "kartochka", "label": _("Kartochka"), "fieldtype": "Data", "width": 110},
        {"fieldname": "shart", "label": _("Kelishuv"), "fieldtype": "Data", "width": 110},
        {"fieldname": "qarz", "label": _("Joriy qarz"), "fieldtype": "Currency", "width": 130},
        {"fieldname": "ruxsat_qarz", "label": _("Ruxsat etilgan qarz"), "fieldtype": "Currency", "width": 140},
        {"fieldname": "oshgan", "label": _("Oshgan (muddati o'tgan)"), "fieldtype": "Currency", "width": 150},
        {"fieldname": "kechikkan_kun", "label": _("Kechikkan kun"), "fieldtype": "Int", "width": 100},
        {"fieldname": "kelmagan", "label": _("Muddat kelmagan"), "fieldtype": "Currency", "width": 130},
        {"fieldname": "shartsiz", "label": _("Kelishuvsiz qarz"), "fieldtype": "Currency", "width": 130},
        {"fieldname": "qarz_yoshi", "label": _("Qarz yoshi (kun)"), "fieldtype": "Int", "width": 110},
        {"fieldname": "avans", "label": _("Ortiqcha to'lov"), "fieldtype": "Currency", "width": 120},
        {"fieldname": "limit_summa", "label": _("Limit"), "fieldtype": "Currency", "width": 110},
        {"fieldname": "limit_holat", "label": _("Limit nazorati"), "fieldtype": "Data", "width": 100},
        {"fieldname": "gl_farq", "label": _("GL farq (SI'siz yozuv)"), "fieldtype": "Currency", "width": 140},
        {"fieldname": "holat", "label": _("Holat"), "fieldtype": "Data", "width": 110},
        {"fieldname": "masul", "label": _("Mas'ul"), "fieldtype": "Data", "width": 100},
        {"fieldname": "hudud", "label": _("Hudud"), "fieldtype": "Data", "width": 90},
    ]
    return columns, data, None, None, xulosa


# --------------------------------------------------- 2. To'lov intizomi

def _tolov_intizomi(filters):
    """Oyma-oy izoh: shu oyda olingan tovar majburiyati qanchasi yopilgan.

    FIFO shkalasidan oziqlanadi — «Oshgan» ustuni endi shu oy
    majburiyatidan yopilmagan qismi, shuning uchun ustun yig'indisi
    tepadagi karta bilan tenglashadi (eski kodda har oy qatori kumulyativ
    GL qarzni qayta sanardi). Hisob boshidan `from_date` gacha bo'lgan
    hamma narsa bitta «Oldingi davr» qatorida — eski qarz bir marta."""
    kartalar = _nazorat_kartalari(filters)
    shkala, qarz_at, T, f0 = _intizom_shkala(kartalar, filters)
    xulosa = _nazorat_xulosa(_mijoz_qatorlari(kartalar, shkala))

    f_oy = get_first_day(getdate(filters.from_date))
    oxirgi_oy = get_first_day(getdate(filters.to_date))
    data = []

    for k in kartalar:
        sh = shkala.get(k.mijoz)
        if not sh or (abs(sh.qarz) <= BARDOSHLIK and not sh.si_jami):
            continue
        shart = k.tolov_sharti or (
            "%g%% / %s-sana" % (flt(k.tolov_foiz), k.tolov_kuni or 0)
            if sh.kelishuv else "")
        limit_oshdi = flt(k.limit_summa) > 0 and sh.qarz > flt(k.limit_summa)

        guruh = {}
        for o in sh.oblig:
            kalit = o["oy"] if (o["oy"] and o["oy"] >= f_oy) else "oldingi"
            guruh.setdefault(kalit, []).append(o)

        def qator(kalit, oy_matn, olingan, muddat_zaxira):
            obs = guruh.get(kalit, [])
            if not obs and abs(olingan) <= BARDOSHLIK:
                return None
            oshgan = _chegara(sum(o["qoldiq"] for o in obs
                                  if o["muddat"] and o["muddat"] <= T))
            kelmagan = _chegara(sum(o["qoldiq"] for o in obs
                                    if o["muddat"] and o["muddat"] > T))
            shartsiz = _chegara(sum(o["qoldiq"] for o in obs if not o["muddat"]))
            muddatlar = [o["muddat"] for o in obs
                         if o["muddat"] and o["tur"] in ("a", "qoldiq")]
            muddat = max(muddatlar) if muddatlar else muddat_zaxira
            holat = ("buzildi" if oshgan else
                     "to'lashi kerak" if kelmagan else
                     "kelishuv yo'q" if shartsiz else
                     "bajarildi" if obs else "kelishuv yo'q")
            if filters.get("faqat_muammoli") and holat == "bajarildi" \
                    and not limit_oshdi:
                return None
            birinchi = [o for o in obs if o["tur"] in ("a", "qoldiq", "gl")]
            qolgan = [o for o in obs if o["tur"] == "b"]
            return {
                "mijoz": k.mijoz,
                "oy": oy_matn,
                "shart": shart,
                "olingan": _p(olingan),
                "yopishi_kerak": _p(sum(o["summa"] for o in birinchi)) or None,
                "muddat": muddat,
                "qolgan_qism": _p(sum(o["summa"] for o in qolgan)) or None,
                "tolangan": _p(sum(o["tolangan"] for o in obs)) if obs else None,
                "oshgan": oshgan or None,
                "kelmagan": kelmagan or None,
                "shartsiz": shartsiz or None,
                "qarz_umumiy": _p(qarz_at(k.mijoz, min(muddat, T))) if muddat else None,
                "holat": holat,
                "limit_summa": _p(k.limit_summa) or None,
                "limit_holat": _("LIMIT OSHDI") if limit_oshdi else "",
            }

        if f0 < f_oy or guruh.get("oldingi"):
            # ochilish qoldig'i kelishuv kuchga kirgan kun holatiga
            kesim = max(f_oy, sh.boshi)
            r = qator("oldingi", _("Oldingi davr ({0} gacha)").format(kesim),
                      _oraliq(sh.kunlar, f0, add_days(f_oy, -1)), f0)
            if r:
                data.append(r)

        oy = f_oy
        while oy <= oxirgi_oy:
            m_t = get_last_day(oy)
            r = qator(oy, "%s %s" % (OYLAR[oy.month - 1], oy.year),
                      _oraliq(sh.kunlar, oy, m_t),
                      _muddat_sana(m_t, k.tolov_kuni) if sh.kelishuv else None)
            if r:
                data.append(r)
            oy = add_months(oy, 1)

    columns = [
        {"fieldname": "mijoz", "label": _("Mijoz"), "fieldtype": "Link", "options": "Customer", "width": 200},
        {"fieldname": "oy", "label": _("Oy (tovar olingan)"), "fieldtype": "Data", "width": 150},
        {"fieldname": "shart", "label": _("Kelishuv"), "fieldtype": "Data", "width": 110},
        {"fieldname": "olingan", "label": _("Olingan tovar"), "fieldtype": "Currency", "width": 125},
        {"fieldname": "yopishi_kerak", "label": _("Yopilishi kerak"), "fieldtype": "Currency", "width": 125},
        {"fieldname": "muddat", "label": _("Muddat"), "fieldtype": "Date", "width": 95},
        {"fieldname": "qolgan_qism", "label": _("Qolgan qism (keyingi muddat)"), "fieldtype": "Currency", "width": 165},
        {"fieldname": "tolangan", "label": _("Yopilgan (FIFO)"), "fieldtype": "Currency", "width": 130},
        {"fieldname": "oshgan", "label": _("Oshgan (muddati o'tgan)"), "fieldtype": "Currency", "width": 150},
        {"fieldname": "kelmagan", "label": _("Muddat kelmagan"), "fieldtype": "Currency", "width": 130},
        {"fieldname": "shartsiz", "label": _("Kelishuvsiz qoldiq"), "fieldtype": "Currency", "width": 135},
        {"fieldname": "qarz_umumiy", "label": _("Umumiy qarz (muddat holatiga)"), "fieldtype": "Currency", "width": 170},
        {"fieldname": "holat", "label": _("Holat"), "fieldtype": "Data", "width": 110},
        {"fieldname": "limit_summa", "label": _("Limit"), "fieldtype": "Currency", "width": 110},
        {"fieldname": "limit_holat", "label": _("Limit nazorati"), "fieldtype": "Data", "width": 100},
    ]
    return columns, data, None, None, xulosa


# ---------------------------------------------------- 3. Mijozlar kesimi

def _mijozlar_kesimi(filters):
    from pokiza.api.tannarx import davr_map

    kartalar = _kartochkalar(filters)
    nomlar = [k.name for k in kartalar]
    mijozlar = [k.mijoz for k in kartalar]

    qatorlar = _qator_map(nomlar)
    savdo = _savdo_map(mijozlar, filters.from_date, filters.to_date)
    qarz = _qarz_map(mijozlar, filters.to_date)
    jurnal_umumiy, _narx_j = _jurnal_oxirgi(mijozlar)
    maqsad = _maqsad_map(nomlar, filters.to_date)
    oy_fakt = _oy_fakt_map(mijozlar, filters.to_date)
    davr = davr_map(filters.to_date)
    # H5: «keyingi tovardan oldin oldingisini yopadi» belgilanganlar uchun
    fakturalar = _oxirgi_faktura(
        [k.mijoz for k in kartalar if k.oldingi_tovar_sharti], filters.to_date)
    for k in kartalar:
        k.kartochka = 1
    # «Qarz nazorati» bilan bir xil FIFO shkalasi — raqamlar ikki
    # ko'rinishda ayni bo'lishi uchun formula faqat bitta joyda turadi
    shkala, _qarz_at, _T, _f0 = _intizom_shkala(kartalar, filters)

    data = []
    for k in kartalar:
        qs = qatorlar.get(k.name, [])
        aktiv = [q for q in qs if q.status == "Aktiv"]
        narxli = [q for q in aktiv if flt(q.sotuv_narxi) > 0]

        zarar = sum(1 for q in narxli if flt(q.marja_som) < 0)
        narxsiz = len(aktiv) - len(narxli)
        normasiz = sum(1 for q in aktiv if not q.norma)
        eskirgan = sum(
            1 for q in aktiv
            if q.sku in davr
            and abs(flt(davr[q.sku]["tannarx"]) - flt(q.tannarx)) > TANNARX_FARQ_CHEGARA
        )

        marjalar = [flt(q.marja_foiz) for q in narxli]
        aktiv_sku = {q.sku for q in aktiv}
        sotilgan_sku = {s for (m, s) in savdo if m == k.mijoz}
        savdo_kg = sum(savdo[(k.mijoz, s)]["kg"] for s in sotilgan_sku)
        savdo_summa = sum(savdo[(k.mijoz, s)]["summa"] for s in sotilgan_sku)

        m_kg, m_summa = maqsad.get(k.name, (0, 0))
        f_kg, f_summa = oy_fakt.get(k.mijoz, (0, 0))
        q_qoldiq = flt(qarz.get(k.mijoz))
        limit_oshdi = flt(k.limit_summa) > 0 and q_qoldiq > flt(k.limit_summa)
        sh = shkala.get(k.mijoz) or frappe._dict(
            {"oshgan": 0, "kechikkan_kun": None})
        oshgan = _chegara(sh.oshgan)

        # H5 sharti: qarz oxirgi fakturadan katta = oldingi tovar yopilmagan
        oldingi_yopilmagan = None
        if k.oldingi_tovar_sharti:
            _sana, oxirgi_f = fakturalar.get(k.mijoz, (None, 0))
            farq = q_qoldiq - oxirgi_f
            oldingi_yopilmagan = farq if farq > BARDOSHLIK else 0

        muammolar = []
        if zarar:
            muammolar.append(_("{0} zarar qator").format(zarar))
        if narxsiz:
            muammolar.append(_("{0} narxsiz").format(narxsiz))
        if normasiz:
            muammolar.append(_("{0} normasiz").format(normasiz))
        if eskirgan:
            muammolar.append(_("{0} eskirgan tannarx").format(eskirgan))
        if sotilgan_sku - aktiv_sku:
            muammolar.append(_("{0} SKU kartochkasiz sotilgan").format(
                len(sotilgan_sku - aktiv_sku)))
        if limit_oshdi:
            muammolar.append(_("limit oshdi"))
        if oshgan:
            muammolar.append(_("kelishuvdan {0} kun oshgan").format(
                sh.kechikkan_kun or 0))
        if oldingi_yopilmagan:
            muammolar.append(_("oldingi tovar yopilmagan"))
        if not aktiv:
            muammolar.append(_("Aktiv qator yo'q"))

        if filters.get("faqat_muammoli") and not muammolar:
            continue

        data.append({
            "mijoz": k.mijoz,
            "holat": k.holat,
            "hudud": k.hudud,
            "masul": k.masul,
            "bonus_foiz": flt(k.bonus_foiz),
            "aktiv_soni": len(aktiv),
            "disabled_soni": len(qs) - len(aktiv),
            "ortacha_marja": (sum(marjalar) / len(marjalar)) if marjalar else None,
            "min_marja": min(marjalar) if marjalar else None,
            "zarar_soni": zarar,
            "narxsiz_soni": narxsiz,
            "normasiz_soni": normasiz,
            "eskirgan_tannarx": eskirgan,
            "savdo_kg": flt(savdo_kg, 1),
            "savdo_summa": _p(savdo_summa),
            "kartochkasiz_sotuv": len(sotilgan_sku - aktiv_sku),
            "sotilmagan_aktiv": len(aktiv_sku - sotilgan_sku),
            "qarz": _p(q_qoldiq),
            "oshgan": oshgan or None,
            "kechikkan_kun": sh.kechikkan_kun,
            "limit_summa": _p(k.limit_summa) or None,
            "shart": k.tolov_sharti or (
                "%g%% / %s-sana" % (flt(k.tolov_foiz), k.tolov_kuni or 0)
                if flt(k.tolov_foiz) else ""),
            "oldingi_tovar": _("Ha") if k.oldingi_tovar_sharti else "",
            "oldingi_yopilmagan": _p(oldingi_yopilmagan) if oldingi_yopilmagan is not None else None,
            "maqsad_summa": _p(m_summa) or None,
            "oy_fakt_summa": _p(f_summa) or None,
            "maqsad_bajarilish": (f_summa / m_summa * 100) if m_summa else None,
            "oxirgi_ozgarish": jurnal_umumiy.get(k.mijoz),
            "muammolar": ", ".join(muammolar),
        })

    columns = [
        {"fieldname": "mijoz", "label": _("Mijoz"), "fieldtype": "Link", "options": "Customer", "width": 200},
        {"fieldname": "holat", "label": _("Holat"), "fieldtype": "Data", "width": 100},
        {"fieldname": "hudud", "label": _("Hudud"), "fieldtype": "Data", "width": 90},
        {"fieldname": "masul", "label": _("Mas'ul"), "fieldtype": "Data", "width": 100},
        {"fieldname": "bonus_foiz", "label": _("Bonus %"), "fieldtype": "Percent", "precision": 1, "width": 80},
        {"fieldname": "aktiv_soni", "label": _("Aktiv qator"), "fieldtype": "Int", "width": 85},
        {"fieldname": "disabled_soni", "label": _("Disabled"), "fieldtype": "Int", "width": 80},
        {"fieldname": "ortacha_marja", "label": _("O'rt. marja %"), "fieldtype": "Percent", "precision": 1, "width": 95},
        {"fieldname": "min_marja", "label": _("Min marja %"), "fieldtype": "Percent", "precision": 1, "width": 95},
        {"fieldname": "zarar_soni", "label": _("Zarar qator"), "fieldtype": "Int", "width": 85},
        {"fieldname": "narxsiz_soni", "label": _("Narxsiz"), "fieldtype": "Int", "width": 75},
        {"fieldname": "normasiz_soni", "label": _("Normasiz"), "fieldtype": "Int", "width": 80},
        {"fieldname": "eskirgan_tannarx", "label": _("Eskirgan tannarx"), "fieldtype": "Int", "width": 110},
        {"fieldname": "savdo_kg", "label": _("Savdo kg (davr)"), "fieldtype": "Float", "precision": 1, "width": 110},
        {"fieldname": "savdo_summa", "label": _("Savdo (davr)"), "fieldtype": "Currency", "width": 130},
        {"fieldname": "kartochkasiz_sotuv", "label": _("Kartochkasiz sotuv"), "fieldtype": "Int", "width": 120},
        {"fieldname": "sotilmagan_aktiv", "label": _("Sotilmagan Aktiv"), "fieldtype": "Int", "width": 110},
        {"fieldname": "qarz", "label": _("GL qarz"), "fieldtype": "Currency", "width": 130},
        {"fieldname": "oshgan", "label": _("Oshgan (kechikkan)"), "fieldtype": "Currency", "width": 140},
        {"fieldname": "kechikkan_kun", "label": _("Kechikkan kun"), "fieldtype": "Int", "width": 100},
        {"fieldname": "limit_summa", "label": _("Limit"), "fieldtype": "Currency", "width": 110},
        {"fieldname": "shart", "label": _("To'lov sharti"), "fieldtype": "Data", "width": 110},
        {"fieldname": "oldingi_tovar", "label": _("Oldingisini yopadi"), "fieldtype": "Data", "width": 110},
        {"fieldname": "oldingi_yopilmagan", "label": _("Oldingi tovar yopilmagan"), "fieldtype": "Currency", "width": 150},
        {"fieldname": "maqsad_summa", "label": _("Oy maqsadi"), "fieldtype": "Currency", "width": 120},
        {"fieldname": "oy_fakt_summa", "label": _("Oy fakti"), "fieldtype": "Currency", "width": 120},
        {"fieldname": "maqsad_bajarilish", "label": _("Maqsad %"), "fieldtype": "Percent", "precision": 0, "width": 85},
        {"fieldname": "oxirgi_ozgarish", "label": _("Oxirgi o'zgarish"), "fieldtype": "Datetime", "width": 140},
        {"fieldname": "muammolar", "label": _("Muammolar"), "fieldtype": "Data", "width": 280},
    ]

    xulosa = [
        {"value": len(data), "label": _("Kartochka"), "datatype": "Int"},
        {"value": sum(r["aktiv_soni"] for r in data), "label": _("Aktiv qator"), "datatype": "Int"},
        {"value": sum(r["zarar_soni"] for r in data), "label": _("Zarar qator"), "datatype": "Int",
         "indicator": "Red" if any(r["zarar_soni"] for r in data) else "Green"},
        {"value": sum(1 for r in data if r["muammolar"]), "label": _("Muammoli kartochka"), "datatype": "Int",
         "indicator": "Orange" if any(r["muammolar"] for r in data) else "Green"},
        {"value": _p(sum(r["savdo_summa"] for r in data)), "label": _("Savdo (davr)"), "datatype": "Currency"},
        {"value": _p(sum(r["qarz"] for r in data)), "label": _("GL qarz (jami)"), "datatype": "Currency"},
        {"value": _p(sum(flt(r["oshgan"]) for r in data)), "label": _("Oshgan (kechikkan)"), "datatype": "Currency",
         "indicator": "Red" if any(r["oshgan"] for r in data) else "Green"},
    ]
    return columns, data, None, None, xulosa


# ---------------------------------------------------- 4. Qatorlar kesimi

def _qatorlar_kesimi(filters):
    from pokiza.api.tannarx import davr_map

    kartalar = _kartochkalar(filters)
    nomlar = [k.name for k in kartalar]
    mijozlar = [k.mijoz for k in kartalar]
    karta_mijoz = {k.name: k.mijoz for k in kartalar}

    qatorlar = _qator_map(nomlar)
    savdo = _savdo_map(mijozlar, filters.from_date, filters.to_date)
    narxlar = _item_price_map(mijozlar)
    _umumiy_j, narx_j = _jurnal_oxirgi(mijozlar)
    davr = davr_map(filters.to_date)

    data = []
    for nom, qs in qatorlar.items():
        mijoz = karta_mijoz[nom]
        for q in qs:
            if filters.get("status") and q.status != filters.status:
                continue

            joriy = flt(davr[q.sku]["tannarx"]) if q.sku in davr else None
            t_farq = (joriy - flt(q.tannarx)) if joriy is not None else None
            s = savdo.get((mijoz, q.sku))
            n_farq = (flt(q.sotuv_narxi) - s["oxirgi_narx"]) if s else None
            ip = narxlar.get((mijoz, q.sku))

            sinxron = ""
            if q.status == "Aktiv" and flt(q.sotuv_narxi) > 0:
                if ip is None:
                    sinxron = _("yo'q")
                elif abs(ip - flt(q.sotuv_narxi)) > 0.01:
                    sinxron = _("farq!")
                else:
                    sinxron = "✓"

            muammolar = []
            if q.status == "Aktiv":
                if flt(q.sotuv_narxi) <= 0:
                    muammolar.append(_("narx yo'q"))
                elif flt(q.marja_som) < 0:
                    muammolar.append(_("zarar"))
                if not q.norma:
                    muammolar.append(_("norma yo'q"))
                if t_farq is not None and abs(t_farq) > TANNARX_FARQ_CHEGARA:
                    muammolar.append(_("tannarx eskirgan"))
                if sinxron == _("farq!") or sinxron == _("yo'q"):
                    muammolar.append(_("Item Price: {0}").format(sinxron))
                if not s:
                    muammolar.append(_("davrda sotilmagan"))

            if filters.get("faqat_muammoli") and not muammolar:
                continue

            data.append({
                "mijoz": mijoz,
                "status": q.status,
                "sku": q.sku,
                "sku_nomi": q.sku_nomi,
                "norma": q.norma,
                "amal_sana": q.amal_sana,
                "sotuv_narxi": flt(q.sotuv_narxi),
                "bonus_foiz": flt(q.bonus_foiz),
                "bonus_keyin_narx": flt(q.bonus_keyin_narx),
                "tannarx": flt(q.tannarx),
                "joriy_tannarx": joriy,
                "tannarx_farq": t_farq,
                "marja_som": flt(q.marja_som),
                "marja_foiz": flt(q.marja_foiz),
                "savdo_kg": s["kg"] if s else 0,
                "oxirgi_sotuv_narx": s["oxirgi_narx"] if s else None,
                "narx_farq": n_farq,
                "oxirgi_sotuv_sana": s["oxirgi_sana"] if s else None,
                "item_price": ip,
                "sinxron": sinxron,
                "narx_ozgargan": narx_j.get((mijoz, q.sku)),
                "muammolar": ", ".join(muammolar),
            })

    columns = [
        {"fieldname": "mijoz", "label": _("Mijoz"), "fieldtype": "Link", "options": "Customer", "width": 180},
        {"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 75},
        {"fieldname": "sku", "label": _("SKU"), "fieldtype": "Link", "options": "Item", "width": 160},
        {"fieldname": "sku_nomi", "label": _("Nomi"), "fieldtype": "Data", "width": 180},
        {"fieldname": "norma", "label": _("Norma"), "fieldtype": "Link", "options": "Item", "width": 130},
        {"fieldname": "amal_sana", "label": _("Amal sanasi"), "fieldtype": "Date", "width": 100},
        {"fieldname": "sotuv_narxi", "label": _("Kartochka narxi"), "fieldtype": "Currency", "width": 115},
        {"fieldname": "bonus_foiz", "label": _("Bonus %"), "fieldtype": "Percent", "precision": 1, "width": 75},
        {"fieldname": "bonus_keyin_narx", "label": _("Bonusdan keyin"), "fieldtype": "Currency", "width": 115},
        {"fieldname": "tannarx", "label": _("Tannarx (kartochka)"), "fieldtype": "Currency", "width": 125},
        {"fieldname": "joriy_tannarx", "label": _("Joriy tannarx (davr)"), "fieldtype": "Currency", "width": 130},
        {"fieldname": "tannarx_farq", "label": _("Tannarx farqi"), "fieldtype": "Currency", "width": 105},
        {"fieldname": "marja_som", "label": _("Marja so'm/kg"), "fieldtype": "Currency", "width": 110},
        {"fieldname": "marja_foiz", "label": _("Marja %"), "fieldtype": "Percent", "precision": 1, "width": 80},
        {"fieldname": "savdo_kg", "label": _("Savdo kg (davr)"), "fieldtype": "Float", "precision": 1, "width": 105},
        {"fieldname": "oxirgi_sotuv_narx", "label": _("Oxirgi sotuv narxi"), "fieldtype": "Currency", "width": 120},
        {"fieldname": "narx_farq", "label": _("Kartochka − sotuv"), "fieldtype": "Currency", "width": 120},
        {"fieldname": "oxirgi_sotuv_sana", "label": _("Oxirgi sotuv"), "fieldtype": "Date", "width": 100},
        {"fieldname": "item_price", "label": _("Item Price"), "fieldtype": "Currency", "width": 110},
        {"fieldname": "sinxron", "label": _("Sinxron"), "fieldtype": "Data", "width": 75},
        {"fieldname": "narx_ozgargan", "label": _("Narx o'zgargan"), "fieldtype": "Datetime", "width": 140},
        {"fieldname": "muammolar", "label": _("Muammolar"), "fieldtype": "Data", "width": 240},
    ]
    return columns, data


# ------------------------------------------------ 5. O'zgarishlar jurnali

def _jurnal_kesimi(filters):
    shart, qiymat = ["1=1"], {}
    if filters.get("mijoz"):
        shart.append("mijoz = %(mijoz)s")
        qiymat["mijoz"] = filters.mijoz
    if filters.get("from_date"):
        shart.append("DATE(creation) >= %(f)s")
        qiymat["f"] = filters.from_date
    if filters.get("to_date"):
        shart.append("DATE(creation) <= %(t)s")
        qiymat["t"] = filters.to_date

    data = frappe.db.sql(
        """
        SELECT creation, mijoz, sku, maydon, eski_qiymat, yangi_qiymat, kim
        FROM `tabKartochka Ozgarish Jurnali`
        WHERE %s ORDER BY creation DESC LIMIT 10000
        """ % " AND ".join(shart),
        qiymat,
        as_dict=True,
    )
    columns = [
        {"fieldname": "creation", "label": _("Vaqt"), "fieldtype": "Datetime", "width": 150},
        {"fieldname": "mijoz", "label": _("Mijoz"), "fieldtype": "Link", "options": "Customer", "width": 200},
        {"fieldname": "sku", "label": _("SKU"), "fieldtype": "Link", "options": "Item", "width": 180},
        {"fieldname": "maydon", "label": _("Maydon"), "fieldtype": "Data", "width": 110},
        {"fieldname": "eski_qiymat", "label": _("Eski"), "fieldtype": "Data", "width": 140},
        {"fieldname": "yangi_qiymat", "label": _("Yangi"), "fieldtype": "Data", "width": 140},
        {"fieldname": "kim", "label": _("Kim"), "fieldtype": "Data", "width": 180},
    ]
    return columns, data
