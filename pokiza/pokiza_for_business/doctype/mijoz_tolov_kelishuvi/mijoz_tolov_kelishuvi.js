// Copyright (c) 2026, Sardorbek and contributors
// For license information, please see license.txt

// «50/50 7-SANA» -> 50 (qoladigan ulush). Serverdagi _matn_foizi() ning
// nusxasi — ikkisi bir xil qoidaga ko'ra ishlashi shart.
function matn_foizi(matn) {
	const m = String(matn || "").match(/(\d{1,3})\s*\/\s*(\d{1,3})/);
	if (!m) return null;
	const yopiladigan = parseInt(m[1], 10);
	const qoladigan = parseInt(m[2], 10);
	return yopiladigan + qoladigan === 100 ? qoladigan : null;
}

function ziddiyatni_korsat(frm) {
	const tugma = __("Matndagi foizni qo'llash");
	const matndagi = frm.doc.qoldiq_turi === "Foiz"
		? matn_foizi(frm.doc.tolov_sharti)
		: null;
	const zid = matndagi !== null
		&& Math.abs(matndagi - flt(frm.doc.qoladigan_foiz)) >= 0.01;

	if (!zid) {
		// tugma faqat ziddiyat bor paytda tursin
		if (frm.custom_buttons[tugma]) {
			frm.custom_buttons[tugma].remove();
			delete frm.custom_buttons[tugma];
		}
		return false;
	}

	frm.dashboard.set_headline(
		__("⚠ Shart matni «{0}» <b>{1}%</b> qolishini bildiradi, raqamli maydonda esa <b>{2}%</b> turibdi. Hisobot RAQAMDAN yuradi.",
			[frappe.utils.escape_html(frm.doc.tolov_sharti), matndagi,
			 flt(frm.doc.qoladigan_foiz)]),
		"orange"
	);

	// bir xil nomli tugma qayta qo'shilmasin (har maydon o'zgarishida
	// shu funksiya chaqiriladi)
	if (!frm.custom_buttons[tugma]) {
		frm.add_custom_button(tugma, () => {
			const yangi_foiz = matn_foizi(frm.doc.tolov_sharti);
			if (yangi_foiz === null) return;
			frappe.confirm(
				__("Qoladigan foiz {0}% dan {1}% ga o'zgaradi.<br><br>Bu SHU KELISHUV amal qilgan BARCHA davrlarning hisobini o'zgartiradi. Agar yangi shart ma'lum bir sanadan kuchga kirgan bo'lsa — buning o'rniga <b>yangi kelishuv</b> oching, shunda o'tgan davrlar eski qoidada qoladi.",
					[flt(frm.doc.qoladigan_foiz), yangi_foiz]),
				() => {
					frm.set_value("qoladigan_foiz", yangi_foiz);
					frappe.show_alert({
						message: __("Qo'llandi — saqlashni unutmang"),
						indicator: "green",
					});
				}
			);
		});
	}
	return true;
}

frappe.ui.form.on("Mijoz Tolov Kelishuvi", {
	// Matn va raqam zid bo'lsa — ko'zga tashlanadigan ogohlantirish va
	// bir bosishli tuzatish. Raqam matndan O'ZI o'zgarmaydi: matn erkin
	// yoziladi, raqam esa pulni hisoblaydi — bitta xato yozuvdan mijozning
	// butun qarzi jimgina siljib ketmasligi kerak. Qaysi biri to'g'riligini
	// odam hal qiladi, tizim faqat ko'rsatadi va qo'llashni osonlashtiradi.
	tolov_sharti: (frm) => ziddiyatni_korsat(frm),
	qoladigan_foiz: (frm) => ziddiyatni_korsat(frm),
	qoldiq_turi: (frm) => ziddiyatni_korsat(frm),

	refresh(frm) {
		frm.dashboard.clear_headline();
		const zid = ziddiyatni_korsat(frm);
		if (frm.is_new()) return;
		frm.add_custom_button(__("Mijoz kartasi"), () =>
			frappe.set_route("Form", "Customer", frm.doc.mijoz)
		);
		frm.add_custom_button(__("Taqvimda ko'rish"), () =>
			frappe.set_route("query-report", "Tolov Taqvimi", {
				mijoz: frm.doc.mijoz, korinish: "Oylik nazorat", faqat_qarzdor: 0,
			})
		);
		if (zid) {
			// ziddiyat ogohlantirishi muhimroq — amal davri sarlavhasi bosmasin
		} else if (frm.doc.amal_tugashi) {
			frm.dashboard.set_headline(
				__("Amal qilgan davri: {0} — {1}", [
					frappe.datetime.str_to_user(frm.doc.amal_boshlanishi),
					frappe.datetime.str_to_user(frm.doc.amal_tugashi),
				])
			);
		} else {
			frm.dashboard.set_headline(
				__("{0} dan buyon amalda (joriy kelishuv)", [
					frappe.datetime.str_to_user(frm.doc.amal_boshlanishi),
				])
			);
		}
	},

	mijoz(frm) {
		// Yangi kelishuv — oldingisining shartlari bilan to'ldiriladi,
		// odatda bitta-ikkita band o'zgaradi (70/30 -> 60/40 kabi)
		if (!frm.doc.mijoz || !frm.is_new()) return;
		if (frm.doc.qoladigan_foiz || frm.doc.qoldiq_limiti) return;
		frappe.db
			.get_list("Mijoz Tolov Kelishuvi", {
				filters: { mijoz: frm.doc.mijoz, holat: ["!=", "Bekor"] },
				fields: ["name"],
				order_by: "amal_boshlanishi desc",
				limit: 1,
			})
			.then((r) => {
				if (!r.length) return;
				frappe.db.get_doc("Mijoz Tolov Kelishuvi", r[0].name).then((d) => {
					["qoldiq_turi", "qoladigan_foiz", "qoldiq_limiti", "bonus_foiz",
					 "davr_turi", "davr_boshi_kuni", "ish_kuniga_surish"
					].forEach((f) => frm.set_value(f, d[f]));
					(d.tolov_kunlari || []).forEach((k) => {
						const row = frm.add_child("tolov_kunlari");
						Object.assign(row, { kun: k.kun, oy_siljishi: k.oy_siljishi, ulush: k.ulush });
					});
					frm.refresh_field("tolov_kunlari");
					frappe.show_alert({
						message: __("Oldingi kelishuv shartlari ko'chirildi — o'zgartirgan bandingizni to'g'rilang"),
						indicator: "blue",
					});
				});
			});
	},
});
