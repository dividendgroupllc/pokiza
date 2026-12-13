// Copyright (c) 2026, Sardorbek and contributors
// For license information, please see license.txt

frappe.query_reports["Tolov Taqvimi"] = {
	filters: [
		{
			fieldname: "korinish",
			label: __("Кўриниш"),
			fieldtype: "Select",
			options: "Oylik nazorat\nHaftalik kalendar\nMuddati o'tgan",
			default: "Oylik nazorat",
			reqd: 1,
		},
		{
			// Pul tushadigan oy. Davr esa shundan OLDIN yopilgan davr —
			// mijoz kartasidagi «Hisob davri» qanday bo'lsa shunday.
			fieldname: "reja_oyi",
			label: __("Reja oyi (pul tushadigan oy)"),
			fieldtype: "Date",
			default: frappe.datetime.month_start(),
			reqd: 1,
		},
		{
			// 1 = Exceldagi 4 ustun (1–7, 8–14, 15–21, 22–oy oxiri).
			// Kattasi = 7 kunlik aylanma oyna: «keyingi oyning 5-si»
			// kabi kelishuvlar ham ko'rinadi (Excel buni qila olmaydi).
			fieldname: "gorizont",
			label: __("Gorizont (hafta)"),
			fieldtype: "Select",
			options: [
				{ value: 1, label: __("Joriy oy — 4 hafta") },
				{ value: 8, label: __("8 hafta") },
				{ value: 13, label: __("13 hafta") },
			],
			default: 1,
		},
		{
			fieldname: "mijoz",
			label: __("Mijoz"),
			fieldtype: "Link",
			options: "Customer",
		},
		{
			fieldname: "masul",
			label: __("Mas'ul"),
			fieldtype: "Data",
		},
		{
			fieldname: "hudud",
			label: __("Hudud"),
			fieldtype: "Data",
		},
		{
			// Kelishuvi yo'q, lekin GL'da qarzi bor mijozlar ham chiqsin —
			// ularsiz hisobotning jami qarzi bosh kitob bilan tenglashmaydi.
			// Kelishilgan sanasi bo'lmagani uchun «Sanasiz qism» da turadi.
			fieldname: "barcha_qarzdorlar",
			label: __("Kelishuvsiz qarzdorlar ham"),
			fieldtype: "Check",
			default: 0,
		},
		{
			fieldname: "faqat_qarzdor",
			label: __("Faqat yana berishi kerak bo'lganlar"),
			fieldtype: "Check",
			default: 1,
			depends_on: "eval:doc.korinish=='Oylik nazorat'",
		},
	],

	formatter(value, row, column, data, default_formatter) {
		const html = default_formatter(value, row, column, data);
		if (!data) return html;

		// Muddati o'tgan — qizil, sanasiz qism — sariq (Excel rang kodi)
		if (column.fieldname === "muddati_otgan" && flt(value) > 0) {
			return `<span style="color:var(--red-500);font-weight:600">${html}</span>`;
		}
		if (column.fieldname === "sanasiz" && flt(value) > 0) {
			return `<span style="color:var(--orange-500)">${html}</span>`;
		}
		if (column.fieldname === "nazorat" && value) {
			return `<span style="color:var(--orange-600)">${html}</span>`;
		}
		if (column.fieldname === "daraja" && value) {
			const rang = String(value).startsWith("3-")
				? "var(--red-600)"
				: String(value).startsWith("2-")
					? "var(--orange-600)"
					: "var(--text-muted)";
			return `<span style="color:${rang};font-weight:600">${html}</span>`;
		}
		return html;
	},
};
