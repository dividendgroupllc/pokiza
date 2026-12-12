// Copyright (c) 2026, Sardorbek and contributors
// For license information, please see license.txt

frappe.ui.form.on("Mijoz Tolov Rejasi", {
	refresh(frm) {
		if (!frm.is_new()) {
			// Fakt (tushum/qoldiq) GL'dan jonli, reja summalari tegilmaydi
			frm.add_custom_button(__("Faktni yangilash"), () =>
				frm.call("yangila").then(() => frm.reload_doc())
			);
			frm.add_custom_button(__("Taqvimda ochish"), () =>
				frappe.set_route("query-report", "Tolov Taqvimi", {
					mijoz: frm.doc.mijoz,
					reja_oyi: frm.doc.reja_oyi,
					korinish: "Oylik nazorat",
					faqat_qarzdor: 0,
				})
			);
			frm.trigger("vada_reytingi");
		}
	},

	vada_reytingi(frm) {
		frappe.call({
			method: "pokiza.api.tolov_taqvimi.vada_reytingi",
			args: { mijoz: frm.doc.mijoz },
			callback(r) {
				if (r.message === null || r.message === undefined) return;
				const b = r.message;
				const rang = b >= 80 ? "green" : b >= 50 ? "orange" : "red";
				frm.dashboard.add_indicator(
					__("Va'da bajarilishi: {0}%", [b]),
					rang
				);
			},
		});
	},
});
