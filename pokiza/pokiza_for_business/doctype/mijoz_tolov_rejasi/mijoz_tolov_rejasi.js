// Copyright (c) 2026, Sardorbek and contributors
// For license information, please see license.txt

frappe.ui.form.on("Mijoz Tolov Rejasi", {
	refresh(frm) {
		if (frm.is_new()) return;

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
	},

	// Qo'lda tuzilayotgan reja: mijoz va oy tanlanganda sarlavha
	// raqamlari (davr, qarz, savdo, bonus, yopish rejasi) avto to'ladi.
	// Sanalar va summalarni sotuvchi o'zi kiritadi — «bo'lib to'lash».
	mijoz: (frm) => frm.trigger("kelishuvdan_toldir"),
	reja_oyi: (frm) => frm.trigger("kelishuvdan_toldir"),

	kelishuvdan_toldir(frm) {
		if (!frm.doc.mijoz || !frm.doc.reja_oyi) return;
		if (frm.doc.__islocal !== 1 && frm.doc.yopish_rejasi) return;

		frappe.call({
			method: "pokiza.api.tolov_taqvimi.reja_qiymatlari",
			args: { mijoz: frm.doc.mijoz, reja_oyi: frm.doc.reja_oyi },
			callback(r) {
				if (!r.message) return;
				const m = r.message;
				[
					"davr_boshi", "davr_oxiri", "boshlangich_qarz",
					"davr_savdosi", "bonus", "qoldiq_turi", "qolishi_mumkin",
					"yopish_rejasi", "tushgan_jami", "yana_berishi_kerak",
				].forEach((f) => frm.set_value(f, m[f]));

				if ((frm.doc.qatorlar || []).length) return;
				frappe.confirm(
					__("Kelishuv bo'yicha taklif qilingan sanalarni qo'yaymi? Keyin o'zgartirsa bo'ladi."),
					() => {
						(m.taklif || []).forEach((t) => {
							const row = frm.add_child("qatorlar");
							Object.assign(row, t, { vada_natija: "Kutilmoqda" });
						});
						frm.refresh_field("qatorlar");
					}
				);
			},
		});
	},

	vada_reytingi(frm) {
		frappe.call({
			method: "pokiza.api.tolov_taqvimi.vada_reytingi",
			args: { mijoz: frm.doc.mijoz },
			callback(r) {
				if (r.message === null || r.message === undefined) return;
				const b = r.message;
				const rang = b >= 80 ? "green" : b >= 50 ? "orange" : "red";
				frm.dashboard.add_indicator(__("Va'da bajarilishi: {0}%", [b]), rang);
			},
		});
	},
});

frappe.ui.form.on("Mijoz Tolov Reja Qatori", {
	// Qo'lda summa kiritilganda ulush avto hisoblanadi (va aksincha) —
	// «shu sanagacha 300 mln» deb yozish uchun foizni bilish shart emas.
	reja_summa(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const jami = flt(frm.doc.yopish_rejasi);
		if (jami > 0) {
			frappe.model.set_value(cdt, cdn, "ulush",
				flt((flt(row.reja_summa) / jami) * 100, 2));
		}
	},
	ulush(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const jami = flt(frm.doc.yopish_rejasi);
		if (jami > 0 && !flt(row.reja_summa)) {
			frappe.model.set_value(cdt, cdn, "reja_summa",
				flt((jami * flt(row.ulush)) / 100, 2));
		}
	},
});
