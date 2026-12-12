"""To'lov taqvimining rejali ishlari: oylik reja va kunlik eskalatsiya.

Ikki vazifa:
  * `oylik_reja()` — har oyning 1-sanasi 07:00 da kelishuvni muzlatib
    «Mijoz Tolov Rejasi» hujjatlarini yaratadi (egasining talabi: «har
    oyning 1-sanasida moliya va savdo kim qancha berishini ko'rsin»).
    Hisobotdan OLDIN ishlaydi — 08:00 dagi oylik xabarda reja tayyor
    turadi.
  * `kunlik_eskalatsiya()` — muddati o'tgan to'lovlar ro'yxatini
    darajalarga bo'lib yuboradi (Odoo follow-up levels / ERPNext
    Dunning g'oyasi, jarimasiz: faqat kim bilan gaplashish kerakligi).

Yuborish `jadval.yubor_bir()` orqali — claim jurnali bir xil xabarni
ikki marta yubormaydi (scheduler qayta ishga tushsa ham).
"""

import frappe
from frappe.utils import flt, getdate, nowdate

from pokiza.nazorat.jadval import qabul_qiluvchilar, yubor_bir
from pokiza.nazorat.tg import config

# Shu darajadan boshlab xabar yuboriladi (1-daraja = 3 kun). Undan
# kichik kechikish kundalik shovqin bo'lib qolmasin.
ENG_KICHIK_KUN = 3


def oylik_reja():
    """1-sana 07:00 — oylik to'lov rejalarini yaratish."""
    from pokiza.api.tolov_taqvimi import oylik_rejalarni_yarat

    try:
        natija = oylik_rejalarni_yarat()
    except Exception:
        frappe.log_error(title="To'lov taqvimi: oylik reja yaratilmadi")
        return None
    return natija


def _prostrochka_satrlari():
    """[(mijoz, sana, kun, qoldi, daraja)] — kechikkanlar, kattadan kichikka."""
    from pokiza.api.tolov_taqvimi import BARDOSHLIK, daraja, hisobla

    bugun = getdate(nowdate())
    qatorlar, _hafta = hisobla({"reja_oyi": bugun, "gorizont": 1})
    satrlar = []
    for q in qatorlar:
        for r in q.reja:
            if r["qoldi"] <= BARDOSHLIK or r["sana"] >= bugun:
                continue
            kun = (bugun - r["sana"]).days
            if kun < ENG_KICHIK_KUN:
                continue
            satrlar.append((q.mijoz, r["sana"], kun, r["qoldi"], daraja(kun)))
    satrlar.sort(key=lambda s: (-s[2], -s[3]))
    return satrlar


def kunlik_eskalatsiya():
    """09:30 — muddati o'tgan to'lovlar bo'yicha kunlik signal."""
    if not config.faol():
        return
    from pokiza.nazorat.tg.format import esc

    try:
        satrlar = _prostrochka_satrlari()
    except Exception:
        frappe.log_error(title="To'lov taqvimi: eskalatsiya hisobi")
        return
    if not satrlar:
        return

    bugun = getdate(nowdate())
    jami = sum(s[3] for s in satrlar)
    lines = [
        "<b>⏰ Muddati o'tgan to'lovlar</b>",
        f"<i>{bugun.strftime('%d.%m.%Y')} holatiga</i>",
        "",
        f"Jami: <b>{_pul(jami)}</b> so'm — {len(satrlar)} ta to'lov, "
        f"{len({s[0] for s in satrlar})} mijoz",
        "",
    ]
    for mijoz, sana, kun, qoldi, drj in satrlar[:15]:
        belgi = "🔴" if drj.startswith("3-") else "🟠" if drj.startswith("2-") else "🟡"
        lines.append(
            f"{belgi} <b>{esc(mijoz)}</b> — {_pul(qoldi)} so'm, "
            f"{kun} kun ({esc(sana.strftime('%d.%m'))})"
        )
    if len(satrlar) > 15:
        lines.append(f"<i>… va yana {len(satrlar) - 15} ta</i>")
    lines += ["", "<i>🔴 15+ kun — yangi yuk to'xtatilsin · 🟠 7+ kun — "
              "mas'ul sotuvchiga · 🟡 3+ kun — eslatma</i>"]
    matn = "\n".join(lines)

    kalit_sana = bugun.strftime("%Y-%m-%d")
    for chat_id, _bolim in qabul_qiluvchilar():
        yubor_bir(f"taqvim_prostrochka:{kalit_sana}:{chat_id}",
                  "kunlik", chat_id, matn)


def _pul(x):
    """1 234 567 ko'rinishi — Telegramda o'qilishi uchun."""
    return f"{flt(x):,.0f}".replace(",", " ")
