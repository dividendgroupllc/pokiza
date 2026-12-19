// Mijozlar ro'yxati: «Bonus foizi (%)» ustuni RAQAM bo'lib ko'rinsin (egasi 2026-12-19).
//
// Frappe `Percent` turidagi maydonni ro'yxatda progress-bar qilib chizadi — bonus
// foizi uchun bu noqulay: 2% va 3% bir xil ko'rinadi, aniq qiymat o'qilmaydi.
// Maydon turini o'zgartirish mumkin emas (formada ham, hisob-kitoblarda ham Percent
// bo'lib qolishi kerak), shuning uchun faqat RO'YXATDAGI chizilishi almashtiriladi:
// `listview_settings.formatters` ustun HTML'ini to'liq o'z qo'liga oladi.
//
// ERPNext'ning o'z customer_list.js'i ham shu obyektni to'ldiradi (add_fields),
// shuning uchun almashtirilmaydi — bom_list.js'dagi kabi ustiga qo'shiladi.

frappe.listview_settings["Customer"] = frappe.listview_settings["Customer"] || {};

(function (s) {
	s.add_fields = [...new Set([...(s.add_fields || []), "custom_bonus_foiz"])];

	s.formatters = Object.assign({}, s.formatters, {
		custom_bonus_foiz(value) {
			const v = parseFloat(value);
			// 0 va bo'sh — ustun toza qolsin, nol bilan to'lib ketmasin
			if (!v) {
				return "";
			}
			// butun bo'lsa kasrsiz: 3% (3.00% emas), aks holda 2 xona: 2.5%
			const matn = Number.isInteger(v) ? v : v.toFixed(2).replace(/0+$/, "").replace(/\.$/, "");
			return `<span class="text-right">${matn}%</span>`;
		},
	});
})(frappe.listview_settings["Customer"]);
