"""Sales Invoice doc_events: narxsiz sotuvni bloklash.

Schyot qatoridagi tovar "Сотув махсулотлари" guruhidan bo'lsa va shu
qatordagi narxi (rate) 0 bo'lsa, schyot submit bo'lmaydi. Schyotning
o'zida narx qo'yilsa — bemalol o'tadi.
"""

import frappe
from frappe import _
from frappe.utils import flt

from pokiza.guruhlar import sotuv_guruhlari  # noqa: E402


def _return_tannarx_tekshir(doc) -> None:
    """QAYTARISH (возврат) bloklanishining sababini tushunarli qilish
    (2026-10-08): qaytgan tovar omborga KIRADI, ERPNext esa uning
    tannarxini bilishi shart. Tannarx manbai — shu mahsulotning o'sha
    ombordagi oldingi harakati (SLE). Hech qachon omborda bo'lmagan
    mahsulotda ERPNext «Valuation Rate Missing» (ruscha «курс оценки»)
    degan tushunarsiz xato beradi — uning o'rniga nima qilish kerakligini
    aniq yozamiz.

    Asl schyotdan qilingan qaytarishda (return_against) tannarx o'sha
    sotuvdan olinadi — bu yo'l doim ishlaydi va to'g'ri hisob beradi.
    """
    if not doc.get("is_return") or not doc.get("update_stock"):
        return

    muammo = []
    for row in doc.get("items") or []:
        if not row.item_code:
            continue
        if not frappe.get_cached_value("Item", row.item_code, "is_stock_item"):
            continue
        if not row.warehouse:
            continue
        # tannarx manbai: shu (mahsulot, ombor) bo'yicha bekor qilinmagan
        # istalgan ombor harakati
        if frappe.db.exists("Stock Ledger Entry", {
            "item_code": row.item_code,
            "warehouse": row.warehouse,
            "is_cancelled": 0,
        }):
            continue
        muammo.append((row.item_name or row.item_code, row.warehouse))

    if not muammo:
        return

    royxat = "".join(
        f"<li><b>{frappe.utils.escape_html(nom)}</b> — «{frappe.utils.escape_html(wh)}»</li>"
        for nom, wh in muammo
    )
    frappe.throw(
        _("Quyidagi mahsulot(lar) shu omborda hech qachon harakat qilmagan, "
          "shuning uchun tizim qaytayotgan tovarning TANNARXINI bilmaydi:")
        + f"<ul>{royxat}</ul>"
        + _("Yechim (biri):")
        + "<ol>"
        + "<li>" + _("Qaytarishni ASL SCHYOTDAN qiling: o'sha schyotni ochib "
                     "«Return / Credit Note» tugmasini bosing — tannarx sotuvdan "
                     "olinadi (eng to'g'ri yo'l).") + "</li>"
        + "<li>" + _("Yoki bu qaytarishda «Update Stock» belgisini olib tashlang — "
                     "faqat pul qaytadi, ombor tegilmaydi.") + "</li>"
        + "<li>" + _("Yoki avval shu mahsulotning ombor kirimini yozing "
                     "(ishlab chiqarish yoki boshlang'ich qoldiq), keyin qaytaring.") + "</li>"
        + "</ol>",
        title=_("Qaytarish: tannarx aniqlanmadi"),
    )


def _qoldiq_yangila(doc) -> None:
    """Qoralamada har qatorning «Қолдиқ» ustuni (custom_qoldiq) — ombordagi
    joriy qoldiq (2026-12-08). ERPNext buni faqat update_stock=1 da
    yangilaydi; bu yerda har doim. Tasdiqlangan schyotga tegilmaydi."""
    if doc.docstatus != 0:
        return
    for row in doc.get("items") or []:
        if row.item_code and row.warehouse:
            row.custom_qoldiq = flt(frappe.db.get_value(
                "Bin", {"item_code": row.item_code, "warehouse": row.warehouse}, "actual_qty"))


def _kartochka_cheklov(doc) -> None:
    """Faqat mijoz kartochkasidagi Aktiv SKU sotiladi (egasi qarori
    2026-12-08). Kartochkada yo'q yoki Disabled tovar bo'lsa schyot
    saqlanmaydi ham, tasdiqlanmaydi ham. Qaytarish (возврат) va ommaviy
    qayta kiritish (flags.asl_muzlatish — asl schyot aynan ko'chiriladi)
    bundan mustasno."""
    if doc.docstatus == 2 or doc.flags.get("asl_muzlatish") or not doc.customer:
        return
    from pokiza.api.kartochka import aktiv_map

    karta = aktiv_map(doc.customer)
    mijoz = frappe.utils.escape_html(doc.customer_name or doc.customer)
    tovarlar = [r for r in doc.get("items") or [] if r.item_code]
    if not tovarlar:
        return
    if not karta:
        frappe.throw(
            _("<b>{0}</b> mijozining kartochkasida Aktiv tovar yo'q — sotib bo'lmaydi. "
              "Avval Customer formasidagi «Kartochka» bo'limiga tovarlarni qo'shing.").format(mijoz),
            title=_("Mijoz kartochkasi yo'q"),
        )
    yoq = []
    for r in tovarlar:
        if r.item_code not in karta and r.item_code not in yoq:
            yoq.append(r.item_code)
    if yoq:
        royxat = "".join(
            f"<li>{r.idx}-qator: <b>{frappe.utils.escape_html(r.item_name or r.item_code)}</b></li>"
            for r in tovarlar if r.item_code in yoq
        )
        frappe.throw(
            _("Quyidagi tovar(lar) <b>{0}</b> kartochkasida yo'q (yoki Disabled) — "
              "bu mijozga sotib bo'lmaydi:").format(mijoz)
            + f"<ul>{royxat}</ul>"
            + _("Qatorni o'chiring yoki avval tovarni mijoz kartochkasiga Aktiv qilib qo'shing."),
            title=_("Kartochkada yo'q tovar"),
        )


def before_validate(doc, method=None) -> None:
    """Zakaz ↔ tarozi fakt sinxroni (egasi talabi 2026-09-30).

    Schyot qatori zakazdan (Sales Order) kelgan bo'lsa:
      * custom_zakaz_kg = zakazda so'ralgan kg — sotuvchi qaysi zakaz
        uchun qancha so'ralganini ko'radi;
      * tarozichi fakt yozgan bo'lsa (SO Item.custom_fakt_kg) qator soni
        MAJBURIY faktga tenglashtiriladi — mijozga tarozida tortilgan
        son bilan sotiladi. Sinxron har saqlash/tasdiqlashda ishlaydi,
        shuning uchun fakt keyin o'zgarsa ham schyot chetlab o'tolmaydi.
    """
    _return_tannarx_tekshir(doc)
    _qoldiq_yangila(doc)

    if doc.get("is_return"):
        return
    _kartochka_cheklov(doc)
    detallar = [r.so_detail for r in doc.get("items") or [] if r.get("so_detail")]
    if not detallar:
        return

    so_map = {
        d.name: d
        for d in frappe.get_all(
            "Sales Order Item",
            filters={"name": ["in", detallar]},
            fields=["name", "qty", "custom_fakt_kg"],
        )
    }

    ozgardi = []
    for row in doc.get("items") or []:
        so_row = so_map.get(row.get("so_detail"))
        if not so_row:
            continue
        row.custom_zakaz_kg = flt(so_row.qty)
        fakt = flt(so_row.custom_fakt_kg)
        if fakt > 0 and abs(flt(row.qty) - fakt) > 0.0005:
            ozgardi.append(
                f"<li><b>{frappe.utils.escape_html(row.item_name or row.item_code)}</b>: "
                f"{flt(row.qty, 1)} → <b>{flt(fakt, 1)} kg</b></li>"
            )
            row.qty = fakt

    if ozgardi:
        frappe.msgprint(
            _("Qator soni tarozi FAKTI bilan yangilandi:")
            + "<ul>" + "".join(ozgardi) + "</ul>",
            indicator="blue",
            alert=True,
        )


def before_submit(doc, method=None) -> None:
    """'Сотув махсулотлари' guruhidagi tovar narxi 0 bo'lsa submit'ni to'xtatish."""
    narxsiz = []
    for row in doc.get("items") or []:
        if not row.item_code or flt(row.rate):
            continue
        item_group = frappe.get_cached_value("Item", row.item_code, "item_group")
        if item_group in sotuv_guruhlari():
            narxsiz.append(row.item_code)

    if narxsiz:
        royxat = "".join(f"<li><b>{frappe.utils.escape_html(i)}</b></li>"
                         for i in sorted(set(narxsiz)))
        frappe.throw(
            _("Quyidagi tovarlarning narxi 0 — schyotni tasdiqlab bo'lmaydi. "
              "Avval qatordagi narxni kiriting:")
            + f"<ul>{royxat}</ul>",
            title=_("Narx kiritilmagan"),
        )

    _kartochka_muzlat_va_stop(doc)


def _kartochka_muzlat_va_stop(doc) -> None:
    """Faza 3 (2026-09-24): submit oldidan har qatorga kartochka qiymatlarini
    MUZLATISH + partiya rejimidagi SKU'larda STOP tekshiruvi.

    Muzlatish (kartochkali mijozning har qatori): custom_norma,
    custom_tannarx_kg, custom_bonus_foiz_qator — keyin kartochka o'zgarsa
    ham tarixiy hisobot buzilmaydi.

    STOP (faqat partiya rejimidagi — has_batch_no yoqilgan SKU'lar):
    mijoz kartochkasidagi norma partiyasida yetarli qoldiq bo'lmasa schyot
    tasdiqlanMAYDI — omborda boshqa normadan tog' bo'lsa ham. Yetarli
    bo'lsa qatorga partiya avtomatik qo'yiladi (xodim partiya tanlamaydi,
    «ko'z aldansa ham dastur aldanmaydi»).
    """
    from pokiza.api.kartochka import aktiv_map
    from pokiza.api.tannarx import davr_map, joriy_tannarx
    from pokiza.api.partiya import (
        asosiy_ombor, norma_qoldiqlar, partiya_ol, partiya_qoldiq,
        partiya_rejimda, stock_rejimda,
    )

    # SODDA REJIM (2026-10-02): ombor yuritadigan sotuv mahsuloti DOIM
    # tayyor (ГП) skladdan sotiladi — Stock Settings'dagi umumiy default
    # (сырьё) set_warehouse orqali qatorni bosib ketmasin. Bu kartochkaga
    # bog'liq emas, har qanday mijozga amal qiladi.
    gp_sklad = None
    for row in doc.get("items") or []:
        if row.item_code and stock_rejimda(row.item_code) and \
                frappe.get_cached_value("Item", row.item_code, "item_group") in sotuv_guruhlari():
            gp_sklad = gp_sklad or asosiy_ombor()
            row.warehouse = gp_sklad

    karta = aktiv_map(doc.customer)
    if not karta:
        return

    davr = davr_map(doc.posting_date)

    talab = {}      # batch -> jami so'ralgan kg (bir SKU 2 qatorda bo'lsa)
    xatolar = []

    for row in doc.get("items") or []:
        k = karta.get(row.item_code)
        # Ommaviy bekor qilib qayta kiritishda (doc.flags.asl_muzlatish) asl schyotdagi muzlatilgan
        # norma / tannarx / bonus saqlanadi — bugungi kartochka bilan qayta yozilmaydi
        asl_saqla = doc.flags.get("asl_muzlatish") and (
            row.get("custom_norma") or flt(row.get("custom_tannarx_kg")) or row.get("custom_bonus_foiz_qator") is not None)
        if k and not asl_saqla:
            # --- muzlatish (marja hisoboti uchun)
            row.custom_norma = k.norma
            # TANNARX MANBAI (2026-10-28): kartochkadagi nusxa EMAS, balki
            # schyot sanasiga tegishli muzlatilgan davr (Tannarx Davri).
            # Kartochkadagi nusxa har saqlashda boshqa vaqtda hisoblanib
            # qolar edi — shuning uchun bir SKU bir nechta xil tannarx
            # bilan sotilib ketardi. Endi sotuv kuni qaysi davr amal
            # qilsa, hamma mijozga aynan o'sha raqam muzlatiladi.
            row.custom_tannarx_kg = flt(davr.get(row.item_code, {}).get("tannarx")) \
                or flt(joriy_tannarx(row.item_code, doc.posting_date, k.norma)["tannarx"])
            row.custom_bonus_foiz_qator = flt(
                k.bonus_foiz if flt(k.bonus_foiz) else k.umumiy_bonus
            )

        if not partiya_rejimda(row.item_code):
            continue

        # --- partiya rejimi: kartochka va norma majburiy
        if not k or not k.norma:
            xatolar.append(_(
                "<b>{0}</b> — {1} kartochkasida yo'q yoki normasi kiritilmagan. "
                "Partiya rejimidagi mahsulot kartochkasiz sotilmaydi."
            ).format(row.item_name or row.item_code, doc.customer_name or doc.customer))
            continue

        batch = partiya_ol(row.item_code, k.norma)
        row.use_serial_batch_fields = 1
        row.batch_no = batch
        if not doc.is_return:
            talab[(row.item_code, k.norma, batch)] = (
                talab.get((row.item_code, k.norma, batch), 0.0) + flt(row.stock_qty or row.qty)
            )

    for (item_code, norma, batch), kg in talab.items():
        qoldiq, _b = partiya_qoldiq(item_code, norma)
        if kg > qoldiq + 0.005:
            boshqa = norma_qoldiqlar(item_code)
            boshqa.pop(norma, None)
            boshqa_txt = (
                _("Omborda boshqa normadan bor: {0} — lekin bu mijozning normasi emas.")
                .format(", ".join(f"{n}: {flt(q, 1)} kg" for n, q in boshqa.items()))
                if boshqa else _("Omborda bu SKU'dan boshqa normada ham qoldiq yo'q.")
            )
            xatolar.append(_(
                "🔴 YETARLI QOLDIQ MAVJUD EMAS<br>"
                "<b>{0}</b> uchun <b>{1} / {2}</b> qoldig'i: <b>{3} kg</b>, "
                "so'ralgan: {4} kg.<br>{5}"
            ).format(
                doc.customer_name or doc.customer,
                frappe.utils.escape_html(item_code), frappe.utils.escape_html(norma),
                flt(qoldiq, 1), flt(kg, 1), boshqa_txt,
            ))

    if xatolar:
        frappe.throw(
            "<br><br>".join(xatolar),
            title=_("Pechat bloklandi — norma qoldig'i"),
        )


BONUS_REMARK = "Avto bonus"


def on_submit(doc, method=None) -> None:
    """Schyot tasdiqlanganda mijoz bonusini Journal Entry qilib avto yozish.

    Kartochkali mijoz (2026-09-24, Faza 3): summa = Σ(qator summasi ×
    qatorning MUZLATILGAN bonus foizi) — har SKU'ga o'z foizi.
    Kartochkasiz mijoz (eski usul): Customer.custom_bonus_foiz × schyot
    umumiy summasi.

    ARALASH schyot (2026-10-04 tuzatish): karta foizi muzlagan qatorlar
    yonida foizsiz (0 muzlagan) qatorlar bo'lsa, ularga mijozning umumiy
    foizi qo'llanadi — avval bunday qatorlar bonussiz tushib qolardi
    (sentyabrda 3 schyotda 2.56 mln yo'qolgan edi). «Ataylab 0%» holati
    bo'lmaydi: muzlatish qator foizi bo'sh bo'lsa baribir karta umumiy
    foizini yozadi.

    Dt «Бонус» (rasxod) / Kt Debtors (mijoz, schyotga bog'langan) —
    mijoz qarzi bonus summasiga kamayadi. Manfiy foiz = ustama (teskari
    yozuv, qarz oshadi). JE avto submit bo'ladi.

    Ommaviy bekor qilib qayta kiritishda (doc.flags.asl_bonus) bonus QAYTA HISOBLANMAYDI: asl schyotda
    amalda turgan bonus summasi (ishorasi bilan; 0 — bonus yo'q yoki qo'lda bekor qilingan) aynan ko'chiriladi.
    """
    asl_bonus = doc.flags.get("asl_bonus")
    if asl_bonus is not None:
        summa = flt(asl_bonus, 2)
        if summa:
            _bonus_je(doc, summa, "asl")
        return
    qatorlik = [
        r for r in (doc.get("items") or [])
        if r.get("custom_bonus_foiz_qator") is not None and flt(r.custom_bonus_foiz_qator)
    ]
    if qatorlik:
        summa = flt(sum(
            flt(r.base_amount) * flt(r.custom_bonus_foiz_qator) / 100
            for r in qatorlik
        ), 2)
        # foizsiz qolgan qatorlar — mijoz umumiy foizida
        umumiy = flt(frappe.get_cached_value(
            "Customer", doc.customer, "custom_bonus_foiz"))
        if umumiy:
            summa += flt(sum(
                flt(r.base_amount) * umumiy / 100
                for r in (doc.get("items") or [])
                if not flt(r.get("custom_bonus_foiz_qator"))
            ), 2)
        bonus = "qatorlik"
    else:
        bonus = flt(frappe.get_cached_value("Customer", doc.customer, "custom_bonus_foiz"))
        summa = flt(doc.base_grand_total * bonus / 100, 2)
    if not summa:
        return
    _bonus_je(doc, summa, bonus)


def _bonus_je(doc, summa, bonus) -> None:
    """Bonus (summa > 0) yoki ustama (summa < 0) Journal Entry'si — schyotga cheque_no orqali bog'langan."""
    bonus_account = frappe.db.get_value(
        "Account", {"account_name": "Бонус", "company": doc.company, "is_group": 0}
    )
    if not bonus_account:
        frappe.throw(
            _("«Бонус» nomli rasxod accounti topilmadi ({0}). "
              "Avval Chart of Accounts'da yarating.").format(doc.company),
            title=_("Bonus accounti yo'q"),
        )

    debtors_qator = {
        "account": doc.debit_to,
        "party_type": "Customer",
        "party": doc.customer,
    }
    if summa > 0:
        # Bonus: mijoz qarzi kamayadi, schyotga to'lov sifatida bog'lanadi
        debtors_qator.update({
            "credit_in_account_currency": summa,
            "reference_type": "Sales Invoice",
            "reference_name": doc.name,
        })
        bonus_qator = {"account": bonus_account, "debit_in_account_currency": summa}
    else:
        # Ustama (manfiy foiz): mijoz qarzi oshadi.
        # ERPNext debit qatorni Sales Invoice'ga bog'lashga ruxsat bermaydi —
        # bog'liqlik cheque_no (Reference No) orqali saqlanadi.
        debtors_qator["debit_in_account_currency"] = -summa
        bonus_qator = {"account": bonus_account, "credit_in_account_currency": -summa}

    je = frappe.get_doc({
        "doctype": "Journal Entry",
        "voucher_type": "Journal Entry",
        "company": doc.company,
        "posting_date": doc.posting_date,
        "cheque_no": doc.name,
        "cheque_date": doc.posting_date,
        "user_remark": (
            f"{BONUS_REMARK} (kartochka, SKU bo'yicha) — {doc.name}, {doc.customer_name or doc.customer}"
            if bonus == "qatorlik"
            else f"{BONUS_REMARK} (asl schyotdan: {doc.amended_from}) — {doc.name}, {doc.customer_name or doc.customer}"
            if bonus == "asl"
            else f"{BONUS_REMARK} {bonus}% — {doc.name}, {doc.customer_name or doc.customer}"
        ),
        "accounts": [debtors_qator, bonus_qator],
    })
    je.flags.ignore_permissions = True
    je.insert()
    je.submit()
    frappe.msgprint(
        _("Bonus {0} — {1} avto yozildi: {2}").format(
            _("(kartochka)") if bonus == "qatorlik" else _("(asl schyotdan)") if bonus == "asl" else f"{bonus}%",
            frappe.format_value(abs(summa), {"fieldtype": "Currency"}),
            frappe.utils.get_link_to_form("Journal Entry", je.name),
        ),
        alert=True, indicator="green",
    )


def before_cancel(doc, method=None) -> None:
    """Schyot bekor qilinsa, unga avto yozilgan bonus JE ham bekor bo'ladi."""
    je_lar = frappe.get_all(
        "Journal Entry",
        filters={
            "cheque_no": doc.name,
            "docstatus": 1,
            "user_remark": ["like", f"{BONUS_REMARK}%"],
        },
        pluck="name",
    )
    for nomi in je_lar:
        je = frappe.get_doc("Journal Entry", nomi)
        je.flags.ignore_permissions = True
        je.cancel()
