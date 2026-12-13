# Copyright (c) 2026, Sardorbek and contributors
# For license information, please see license.txt

"""Mijoz To'lov Kelishuvi — MUDDATLI (amal sanasi bilan) kelishuv.

Egasi talabi (2026-12-12): «qaysidir sanagacha biror qoida, qaysidir
sanadan boshqa qoidaga bo'ysunadi». Mijoz bilan shartlar vaqti-vaqti
bilan qayta kelishiladi (70/30 dan 60/40 ga o'tish, limitni ko'tarish,
to'lov kunini surish) va O'TGAN davrlar eski qoida bo'yicha qolishi
kerak — aks holda kecha hisoblangan reja bugun o'zgarib ketadi.

Shuning uchun kelishuv kartadagi bitta to'plam emas, vaqt o'qidagi
ZANJIR: har yozuvning amal boshlanishi bor, tugashi esa keyingisidan
avto chiqadi. Taqvim har davr uchun O'SHA DAVR YOPILGAN kunda amalda
bo'lgan kelishuvni oladi.

Kartadagi maydonlar (custom_qoldiq_turi, custom_tolov_foiz, ...) saqlanib
qoladi va BUGUN amalda bo'lgan kelishuvdan avto to'ldiriladi — shunda
Kartochka Tahlili va boshqa eski hisobotlar o'zgarishsiz ishlayveradi.
Kelishuv yozuvi bo'lmagan mijozda esa eski tartib ishlaydi (kartadagi
maydonlarning o'zi).
"""

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, flt, getdate


class MijozTolovKelishuvi(Document):
	def before_naming(self):
		# Mijoz nomida qo'shtirnoq/slash bo'lishi mumkin (ООО "Jizzakh ...") —
		# docname'ga tushmasligi uchun xavfsiz kod yasaladi. `before_naming`
		# frappe tomonidan nom qo'yilishidan OLDIN chaqiriladi, shuning uchun
		# doctype'dagi `format:` qoidasi buzilmaydi.
		self.mijoz_kod = _kod(self.mijoz)

	def validate(self):
		self.mijoz_kod = _kod(self.mijoz)
		self._shartlarni_tekshir()
		self._kunlarni_tekshir()
		self._takror_tekshir()

	def on_update(self):
		# `amaldagi()` hujjatni keshdan o'qiydi; on_update paytida keshda
		# hali SAQLASHDAN OLDINGI nusxa turadi va kartaga eski qiymat
		# ko'chib ketadi (2026-12-13 da shunday bo'ldi: kelishuvda to'lov
		# kuni 15 ga o'zgardi, kartada 7 qolib ketdi). Shuning uchun shu
		# hujjatning keshi avval tozalanadi.
		frappe.clear_document_cache(self.doctype, self.name)
		zanjirni_qayta_qur(self.mijoz)

	def after_delete(self):
		zanjirni_qayta_qur(self.mijoz)

	# ------------------------------------------------------------- tekshiruv

	def _shartlarni_tekshir(self):
		self._matn_ziddiyati()

		if self.qoldiq_turi == "Foiz":
			if not 0 <= flt(self.qoladigan_foiz) <= 100:
				frappe.throw(_("Qoladigan foiz 0 dan 100 % gacha bo'lishi kerak"))
			self.qoldiq_limiti = 0
		else:
			if flt(self.qoldiq_limiti) <= 0:
				frappe.throw(_("«Limit» turida «Qoldiq limiti (so'm)» to'ldirilishi shart"))
			self.qoladigan_foiz = 0

		if self.davr_turi == "Siljuvchi davr":
			if not 1 <= int(self.davr_boshi_kuni or 0) <= 28:
				frappe.throw(_("Davr boshlanish kuni 1 dan 28 gacha bo'lishi kerak "
				               "(oy uzunligi turlicha bo'lgani uchun 29–31 emas)"))
		else:
			self.davr_boshi_kuni = 0

		if not 0 <= int(self.tolov_kuni or 0) <= 28:
			frappe.throw(_("To'lov kuni 0 dan 28 gacha bo'lishi kerak (0 = naqd)"))

		if flt(self.bonus_foiz) < 0:
			frappe.throw(_("Bonus foizi manfiy bo'lishi mumkin emas"))

	def _matn_ziddiyati(self):
		"""Shart matni va raqamli foiz mos kelmasa — OGOHLANTIRISH.

		2026-12-13: Jizzakh kartochkasida matn «50/50 7-SANA» bo'lsa-da
		raqam 70 turgan edi — kelishuv qayta kelishilganda matn
		yangilangan, raqam esa unutilgan. Hisobot raqamdan yuradi,
		shuning uchun qarz noto'g'ri chiqqan. Saqlash to'xtatilmaydi
		(matnda «NAXT», «7-SANA» kabi erkin yozuvlar ham bo'ladi), lekin
		ziddiyat ko'zga tashlanadi.
		"""
		if self.qoldiq_turi != "Foiz":
			return
		matndagi = _matn_foizi(self.tolov_sharti)
		if matndagi is None or abs(matndagi - flt(self.qoladigan_foiz)) < 0.01:
			return
		frappe.msgprint(
			_("Shart matni «{0}» <b>{1}%</b> qolishini bildiradi, raqamli "
			  "maydonda esa <b>{2}%</b> turibdi. Hisobot RAQAMDAN yuradi — "
			  "qaysi biri to'g'ri ekanini kelishuvdan aniqlab, ikkalasini "
			  "moslang.").format(
				frappe.utils.escape_html(self.tolov_sharti),
				matndagi, flt(self.qoladigan_foiz)),
			title=_("Shart matni raqamga mos emas"), indicator="orange")

	def _kunlarni_tekshir(self):
		qatorlar = self.get("tolov_kunlari") or []
		if not qatorlar:
			return
		korilgan, jami = set(), 0.0
		for r in qatorlar:
			if not 1 <= int(r.kun or 0) <= 31:
				frappe.throw(_("To'lov kunlari: kun 1 dan 31 gacha bo'lishi kerak"))
			kalit = (int(r.kun), r.oy_siljishi or "Keyingi oy")
			if kalit in korilgan:
				frappe.throw(_("To'lov kunlari: {0} ({1}) ikki marta kiritilgan")
				             .format(r.kun, kalit[1]))
			korilgan.add(kalit)
			jami += flt(r.ulush)
		if len(qatorlar) == 1 and not flt(qatorlar[0].ulush):
			qatorlar[0].ulush = 100
			return
		if abs(jami - 100.0) > 0.01:
			frappe.throw(_("To'lov kunlaridagi ulushlar yig'indisi 100 % bo'lishi "
			               "kerak (hozir {0} %)").format(flt(jami, 2)))

	def _takror_tekshir(self):
		takror = frappe.db.exists("Mijoz Tolov Kelishuvi", {
			"mijoz": self.mijoz, "amal_boshlanishi": self.amal_boshlanishi,
			"holat": ("!=", "Bekor"), "name": ("!=", self.name),
		})
		if takror:
			frappe.throw(_("{0} uchun {1} sanasida kelishuv allaqachon bor: {2}").format(
				self.mijoz, frappe.utils.formatdate(self.amal_boshlanishi),
				frappe.utils.get_link_to_form("Mijoz Tolov Kelishuvi", takror)))


def _matn_foizi(matn):
	"""«50/50 7-SANA» -> 50 (qoladigan ulush). Foiz topilmasa None."""
	m = re.search(r"(\d{1,3})\s*/\s*(\d{1,3})", matn or "")
	if not m:
		return None
	yopiladigan, qoladigan = int(m.group(1)), int(m.group(2))
	return qoladigan if yopiladigan + qoladigan == 100 else None


def _kod(mijoz):
	"""Docname uchun xavfsiz qisqa kod: harf/raqamdan boshqasi '-' ga."""
	kod = re.sub(r"[^0-9A-Za-zА-Яа-яЎўҚқҒғҲҳ]+", "-", mijoz or "").strip("-")
	return kod[:60] or "MIJOZ"


# -------------------------------------------------------------- zanjir

def zanjirni_qayta_qur(mijoz):
	"""Amal tugashi sanalarini ketma-ketlikdan qayta hisoblaydi va
	BUGUN amalda bo'lgan kelishuvni mijoz kartasiga ko'chiradi."""
	royxat = frappe.get_all(
		"Mijoz Tolov Kelishuvi",
		filters={"mijoz": mijoz, "holat": ("!=", "Bekor")},
		fields=["name", "amal_boshlanishi", "amal_tugashi"],
		order_by="amal_boshlanishi asc")

	for i, k in enumerate(royxat):
		tugashi = (add_days(getdate(royxat[i + 1].amal_boshlanishi), -1)
		           if i + 1 < len(royxat) else None)
		joriy = getdate(k.amal_tugashi) if k.amal_tugashi else None
		if joriy != tugashi:
			frappe.db.set_value("Mijoz Tolov Kelishuvi", k.name,
			                    "amal_tugashi", tugashi, update_modified=False)

	kartaga_kochir(mijoz)


def amaldagi(mijoz, sana=None):
	"""Berilgan sanada amalda bo'lgan kelishuv (dict) yoki None.

	Sana berilmasa — bugun. Taqvim har davr uchun DAVR YOPILGAN kunni
	beradi: o'tgan oy eski qoida bilan hisoblanishi kerak.
	"""
	sana = getdate(sana or frappe.utils.nowdate())
	nom = frappe.db.sql(
		"""SELECT name FROM `tabMijoz Tolov Kelishuvi`
		   WHERE mijoz = %s AND holat != 'Bekor' AND amal_boshlanishi <= %s
		   ORDER BY amal_boshlanishi DESC LIMIT 1""", (mijoz, sana))
	if not nom:
		return None
	doc = frappe.get_cached_doc("Mijoz Tolov Kelishuvi", nom[0][0])
	return {
		"name": doc.name,
		"qoldiq_turi": doc.qoldiq_turi,
		"qoladigan_foiz": flt(doc.qoladigan_foiz),
		"qoldiq_limiti": flt(doc.qoldiq_limiti),
		"bonus_foiz": flt(doc.bonus_foiz),
		"davr_turi": doc.davr_turi,
		"davr_boshi_kuni": int(doc.davr_boshi_kuni or 0),
		"ish_kuniga_surish": doc.ish_kuniga_surish,
		"sotuv_taqiq": doc.sotuv_taqiq,
		"taqiq_sabab": doc.taqiq_sabab,
		"tolov_sharti": doc.tolov_sharti,
		"tolov_kuni": int(doc.tolov_kuni or 0),
		"oldingi_tovar_sharti": doc.oldingi_tovar_sharti,
		"tolov_kunlari": [
			{"kun": r.kun, "oy_siljishi": r.oy_siljishi, "ulush": flt(r.ulush)}
			for r in (doc.tolov_kunlari or [])
		],
	}


def kartaga_kochir(mijoz):
	"""BUGUN amalda bo'lgan kelishuvni Customer maydonlariga yozadi.

	Nega kerak: Kartochka Tahlili, nazorat metrikalari va boshqa eski
	kod kartadagi maydonlardan o'qiydi. Kelishuv zanjiri paydo bo'lgach
	ular avtomatik yangilanib tursin — ikki joyda qo'lda yuritilmasin.
	`db.set_value` ishlatiladi: Customer.validate kartochka zanjirini
	qayta yurgizmasin (narx sinxroni, jurnal).
	"""
	k = amaldagi(mijoz)
	if not k:
		return
	qiymat = {
		"custom_qoldiq_turi": k["qoldiq_turi"],
		"custom_qoladigan_foiz": k["qoladigan_foiz"],
		"custom_limit_summa": k["qoldiq_limiti"],
		"custom_davr_turi": k["davr_turi"],
		"custom_davr_boshi_kuni": k["davr_boshi_kuni"],
		"custom_ish_kuniga_surish": k["ish_kuniga_surish"],
		"custom_kredit_blok": k["sotuv_taqiq"],
		"custom_taqiq_sabab": k["taqiq_sabab"],
		"custom_tolov_kuni": k["tolov_kuni"],
		"custom_oldingi_tovar_sharti": k["oldingi_tovar_sharti"],
	}
	if k.get("tolov_sharti"):
		qiymat["custom_tolov_sharti"] = k["tolov_sharti"]
	if k["qoldiq_turi"] == "Foiz":
		qiymat["custom_tolov_foiz"] = 100.0 - k["qoladigan_foiz"]
	if k["bonus_foiz"]:
		qiymat["custom_bonus_foiz"] = k["bonus_foiz"]

	joriy = frappe.db.get_value("Customer", mijoz, list(qiymat), as_dict=True) or {}
	ozgardi = {f: v for f, v in qiymat.items()
	           if str(joriy.get(f) or "") != str(v or "")}
	if not ozgardi:
		return
	frappe.db.set_value("Customer", mijoz, ozgardi, update_modified=False)
	frappe.clear_cache(doctype="Customer")
