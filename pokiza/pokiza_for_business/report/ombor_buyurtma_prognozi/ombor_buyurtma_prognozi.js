// Copyright (c) 2026, Sardorbek and contributors
// For license information, please see license.txt

// Ombor buyurtma prognozi — svetofor: qizil qator darhol ko'zga tashlanadi,
// «Yetadi (kun)» yetkazish muddatidan kam bo'lsa qizil (tovar kelguncha tugaydi).

// Zakaz faqat xomashyo omboridan beriladi — tayyor mahsulot (Склад ГП) ishlab
// chiqariladi, sotib olinmaydi. Shuning uchun standart ombor va zakaz qilinadigan
// yagona ikki guruh shu yerda qotirilgan (Item Group daraxtida ular yonma-yon turadi,
// qolgani sotuv mahsulotlari va asosiy vositalar).
const XOMASHYO_OMBOR = "Склад сырьё - P";
const ZAKAZ_GURUHLARI = ["Упаковка", "Сырё"];

frappe.query_reports["Ombor Buyurtma Prognozi"] = {
	filters: [
		{
			fieldname: "warehouse",
			label: __("Ombor"),
			fieldtype: "Link",
			options: "Warehouse",
			default: XOMASHYO_OMBOR,
			get_query: () => ({ filters: { is_group: 0, disabled: 0 } }),
		},
		{
			fieldname: "item_group",
			label: __("Guruh"),
			fieldtype: "Link",
			options: "Item Group",
			get_query: () => ({ filters: { name: ["in", ZAKAZ_GURUHLARI] } }),
		},
		{
			fieldname: "faqat_zakaz",
			label: __("Faqat zakaz kerak bo'lganlar"),
			fieldtype: "Check",
			default: 1,
		},
		{
			fieldname: "davr_kun",
			label: __("Sarf tahlili davri (kun)"),
			fieldtype: "Int",
			default: 60,
		},
		{
			fieldname: "yetkazish_kun",
			label: __("Yetkazish muddati (kun, umumiy)"),
			fieldtype: "Int",
			default: 7,
		},
		{
			fieldname: "zaxira_kun",
			label: __("Xavfsizlik zaxirasi (kun)"),
			fieldtype: "Int",
			default: 3,
		},
		{
			fieldname: "qoplash_kun",
			label: __("Bir zakaz necha kunga yetsin"),
			fieldtype: "Int",
			default: 30,
		},
	],

	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!data) return value;

		const rang = {
			tugagan: "var(--red-600, #a93226)",
			shoshilinch: "var(--red-500, #c0392b)",
			zakaz: "var(--orange-500, #e67e22)",
			kuzatuv: "var(--yellow-600, #b7950b)",
		}[data.holat_kodi];

		// holat va mahsulot nomi — holat rangida, qolgan ustunlar oddiy
		if (rang && (column.fieldname === "holat" || column.fieldname === "item_code")) {
			value = `<span style="color:${rang};font-weight:600">${value}</span>`;
		}

		// tovar kelguncha tugaydi — qizil
		if (column.fieldname === "yetadi" && data.yetadi !== null && data.yetadi < data.yetkazish_kun) {
			value = `<span style="color:var(--red-500,#c0392b);font-weight:600">${value}</span>`;
		}

		// sarf o'syapti — omborchi eski o'rtachaga ishonib qolmasin
		if (column.fieldname === "tendensiya" && data.tendensiya) {
			const o = data.tendensiya > 0;
			value = `<span style="color:${o ? "var(--red-500,#c0392b)" : "var(--green-600,#27ae60)"}">
				${o ? "▲" : "▼"} ${value}</span>`;
		}

		return value;
	},
};
