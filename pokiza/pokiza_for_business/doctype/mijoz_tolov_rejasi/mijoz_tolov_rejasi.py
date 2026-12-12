# Copyright (c) 2026, Sardorbek and contributors
# For license information, please see license.txt

"""Mijoz To'lov Rejasi — oylik kelishuvning MUZLATILGAN nusxasi.

Nega alohida hujjat (hisobot yetarli emas): kelishuv oy boshida
qotiriladi va o'sha holicha qoladi — kartadagi foiz keyin o'zgarsa ham
o'tgan oy rejasi buzilmaydi. Fakt (tushum, qoldiq, muddati o'tgan) esa
doim GL'dan jonli hisoblanadi, shuning uchun hujjatda saqlanmaydi,
`yangila()` chaqirilganda qayta yoziladi.

Qatorlar ERPNext `Payment Schedule` bilan bir xil ma'noda: kelishilgan
sana + ulush + reja summasi + tushgan + qolgan. Ustiga SAP/NetSuite
naqshidagi VA'DA maydonlari qo'shilgan: mijoz og'zaki aytgan sana va
summa alohida yuritiladi, natijasi avto belgilanadi va shundan
mijozning «va'da bajarish reytingi» chiqadi.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, get_first_day


class MijozTolovRejasi(Document):
	def validate(self):
		self.reja_oyi = get_first_day(getdate(self.reja_oyi))
		self._takror_tekshir()
		self._ulushlarni_tekshir()

	def _takror_tekshir(self):
		mavjud = frappe.db.exists("Mijoz Tolov Rejasi", {
			"mijoz": self.mijoz, "reja_oyi": self.reja_oyi,
			"name": ("!=", self.name),
		})
		if mavjud:
			frappe.throw(_("{0} uchun {1} oyida reja allaqachon bor: {2}").format(
				self.mijoz, getdate(self.reja_oyi).strftime("%m.%Y"),
				frappe.utils.get_link_to_form("Mijoz Tolov Rejasi", mavjud)))

	def _ulushlarni_tekshir(self):
		if not self.qatorlar:
			return
		jami = sum(flt(r.reja_summa) for r in self.qatorlar)
		if flt(self.yopish_rejasi) and jami - flt(self.yopish_rejasi) > 1:
			frappe.throw(_("To'lov sanalaridagi summa yopish rejasidan katta: "
			               "{0} > {1}").format(flt(jami, 2), flt(self.yopish_rejasi, 2)))

	@frappe.whitelist()
	def yangila(self):
		"""Faktni GL'dan qayta o'qiydi (reja summalari o'zgarmaydi)."""
		from pokiza.api.tolov_taqvimi import rejani_yangila

		rejani_yangila(self)
		self.save()
		frappe.msgprint(_("Fakt yangilandi"), indicator="green", alert=True)
