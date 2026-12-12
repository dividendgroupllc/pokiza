// Copyright (c) 2026, Sardorbek and contributors
// For license information, please see license.txt

frappe.query_reports["Kartochka Tahlili"] = {
	filters: [
		{
			fieldname: "korinish",
			label: __("Кўриниш"),
			fieldtype: "Select",
			options: "Qarz nazorati\nTo'lov intizomi\nMijozlar kesimi\nQatorlar kesimi\nO'zgarishlar jurnali",
			default: "Qarz nazorati",
			reqd: 1,
		},
		{
			fieldname: "from_date",
			label: __("Davr boshi (savdo/jurnal)"),
			fieldtype: "Date",
			default: frappe.datetime.add_days(frappe.datetime.get_today(), -90),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("Davr oxiri"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{
			// Majburiyat shkalasi shu sanadan quriladi: undan oldingi GL
			// qoldiq bitta «Oldingi davr» qatoriga tushadi. Keng olingani
			// yaxshi — tor oynada eski qarz butunlay «muddati o'tgan»
			// bo'lib ko'rinadi.
			fieldname: "hisob_boshi",
			label: __("Hisob boshi (majburiyat shkalasi)"),
			fieldtype: "Date",
			default: frappe.datetime.year_start(),
			depends_on: "eval:['Qarz nazorati', \"To'lov intizomi\", 'Mijozlar kesimi'].includes(doc.korinish)",
		},
		{
			fieldname: "mijoz",
			label: __("Mijoz"),
			fieldtype: "Link",
			options: "Customer",
		},
		{
			fieldname: "holat",
			label: __("Kartochka holati"),
			fieldtype: "Select",
			options: "\nQoralama\nTasdiqlangan",
			depends_on: "eval:doc.korinish != \"O'zgarishlar jurnali\"",
		},
		{
			fieldname: "status",
			label: __("Qator statusi"),
			fieldtype: "Select",
			options: "\nAktiv\nDisabled",
			depends_on: "eval:doc.korinish == 'Qatorlar kesimi'",
		},
		{
			fieldname: "barcha_qarzdorlar",
			label: __("Kartochkasiz qarzdorlar ham"),
			fieldtype: "Check",
			default: 1,
			depends_on: "eval:['Qarz nazorati', \"To'lov intizomi\"].includes(doc.korinish)",
		},
		{
			fieldname: "shart_sanasidan",
			label: __("Shart faqat kartochka sanasidan"),
			fieldtype: "Check",
			default: 1,
			depends_on: "eval:['Qarz nazorati', \"To'lov intizomi\", 'Mijozlar kesimi'].includes(doc.korinish)",
		},
		{
			fieldname: "faqat_tasdiqlangan",
			label: __("Faqat tasdiqlangan kartochka sharti"),
			fieldtype: "Check",
			default: 0,
			depends_on: "eval:['Qarz nazorati', \"To'lov intizomi\", 'Mijozlar kesimi'].includes(doc.korinish)",
		},
		{
			fieldname: "faqat_muammoli",
			label: __("Faqat muammolilar"),
			fieldtype: "Check",
			depends_on: "eval:doc.korinish != \"O'zgarishlar jurnali\"",
		},
	],

	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!data) return value;

		const manfiy_qizil = [
			"marja_som", "marja_foiz", "min_marja", "ortacha_marja", "qarz",
		];
		if (manfiy_qizil.includes(column.fieldname) && flt(data[column.fieldname]) < 0) {
			value = `<span style="color:var(--red-500)">${value}</span>`;
		}
		// farq ustunlari: nolmas qiymat e'tibor talab qiladi
		if (["tannarx_farq", "narx_farq"].includes(column.fieldname)
			&& Math.abs(flt(data[column.fieldname])) > 1) {
			value = `<span style="color:var(--orange-500)">${value}</span>`;
		}
		if (column.fieldname === "muammolar" && data.muammolar) {
			value = `<span style="color:var(--red-500)">${value}</span>`;
		}
		if (column.fieldname === "sinxron" && data.sinxron && data.sinxron !== "✓") {
			value = `<span style="color:var(--orange-500)">${value}</span>`;
		}
		if (column.fieldname === "holat") {
			if (["Qoralama", "to'lashi kerak", "kelishuv yo'q"].includes(data.holat)) {
				value = `<span style="color:var(--orange-500)">${value}</span>`;
			} else if (data.holat === "buzildi") {
				value = `<span style="color:var(--red-500);font-weight:600">${value}</span>`;
			} else if (["bajarildi", "yaxshi"].includes(data.holat)) {
				value = `<span style="color:var(--green-600)">${value}</span>`;
			}
		}
		if (column.fieldname === "oshgan" && flt(data.oshgan) > 0) {
			value = `<span style="color:var(--red-500);font-weight:600">${value}</span>`;
		}
		if (column.fieldname === "kechikkan_kun" && flt(data.kechikkan_kun) > 0) {
			const r = flt(data.kechikkan_kun) > 30 ? "red" : "orange";
			value = `<span style="color:var(--${r}-500)">${value}</span>`;
		}
		if (column.fieldname === "shartsiz" && flt(data.shartsiz) > 0) {
			value = `<span style="color:var(--orange-500)">${value}</span>`;
		}
		if (column.fieldname === "kelmagan" && flt(data.kelmagan) > 0) {
			value = `<span style="color:var(--orange-500)">${value}</span>`;
		}
		// GL farq nolmas = GL'da Sales Invoice'siz debet bor (qo'lda jurnal)
		if (column.fieldname === "gl_farq" && Math.abs(flt(data.gl_farq)) > 0) {
			value = `<span style="color:var(--orange-500)">${value}</span>`;
		}
		if (column.fieldname === "kartochka" && data.kartochka !== "Tasdiqlangan") {
			value = `<span style="color:var(--orange-500)">${value}</span>`;
		}
		if (column.fieldname === "limit_holat" && data.limit_holat) {
			value = `<span style="color:var(--red-500);font-weight:600">${value}</span>`;
		}
		if (column.fieldname === "oldingi_yopilmagan" && flt(data.oldingi_yopilmagan) > 0) {
			value = `<span style="color:var(--red-500)">${value}</span>`;
		}
		return value;
	},
};
