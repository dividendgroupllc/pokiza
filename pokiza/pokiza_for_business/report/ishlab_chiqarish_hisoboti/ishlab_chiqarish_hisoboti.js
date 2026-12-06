// Ishlab Chiqarish Hisoboti — ВЫДАНО / ПОЛУЧЕНО / БАЛАНС bloklari (Business dasturi ko'rinishida).
// Ko'rinishlar: Накладной бўйича / Кунлик / Давр жами. Filtrlar ko'p tanlovli.
(function () {
    const M = "pokiza.pokiza_for_business.report.ishlab_chiqarish_hisoboti.ishlab_chiqarish_hisoboti";
    const link = (doctype, filters) => (txt) => frappe.db.get_link_options(doctype, txt, filters);
    // fon bo'yalmaydi — faqat yozuv va sonlar qalin va rangli
    const RANG = { "ВЫДАНО": "#b42318", "ПОЛУЧЕНО": "#1e7b4f", "БАЛАНС": "#9a6a00" };
    const TAHLIL = ["balans", "jami_balans", "chiqish", "kg_tannarx"];
    // xulosa kartochkalari jadval OSTIDA (kerak bo'lsa pastdan ko'riladi; jadval tepadan boshlanadi).
    // Ma'lumot bo'lmaganda jadval chizilmaydi — shuning uchun onload'da ham chaqiriladi
    const kartochka_pastga = (qr) => {
        if (qr && qr.$summary && qr.$report && qr.$summary.prev()[0] !== qr.$report[0]) qr.$summary.insertAfter(qr.$report);
        tozalash_ulash();
    };
    // boshqa hisobotga o'tilganda: yashirish uslubi o'sha hisobot ustunlariga tushmasin, kartochkalar tepaga qaytsin
    const tozalash_ulash = () => {
        if (window.__ich_hisobot_tozalash) return;
        window.__ich_hisobot_tozalash = true;
        frappe.router.on("change", () => {
            const route = frappe.get_route() || [];
            if (route[0] === "query-report" && route[1] === "Ishlab Chiqarish Hisoboti") return;
            const st = document.getElementById("ich-hisobot-yigiq");
            if (st) st.textContent = "";
            // kartochkalar joyi Frappe'da barcha hisobotlarga umumiy — boshqa hisobotda odatiy joyiga (tepaga) qaytadi
            const q = frappe.query_report;
            if (q && q.$summary && q.$chart) q.$summary.insertBefore(q.$chart);
            $(".ich-hisobot").removeClass("ich-hisobot");
        });
    };
    const uslub = () => {
        let el = document.getElementById("ich-hisobot-yigiq");
        if (!el) {
            el = document.createElement("style");
            el.id = "ich-hisobot-yigiq";
            document.head.appendChild(el);
        }
        return el;
    };

    frappe.query_reports["Ishlab Chiqarish Hisoboti"] = {
        tree: true,
        name_field: "row_id",
        parent_field: "parent_row_id",
        initial_depth: 0,

        filters: [
            {
                fieldname: "from_date",
                label: __("Сана дан"),
                fieldtype: "Date",
                default: frappe.datetime.add_days(frappe.datetime.get_today(), -7),
                reqd: 1
            },
            {
                fieldname: "to_date",
                label: __("Сана гача"),
                fieldtype: "Date",
                default: frappe.datetime.get_today(),
                reqd: 1
            },
            {
                // standart — ikkalasi ham: qoralamalar ham ko'rinib tursin (egasi 2026-12-06)
                fieldname: "holat",
                label: __("Ҳолат"),
                fieldtype: "MultiSelectList",
                default: ["Тасдиқланган", "Қоралама"],
                get_data: () => ["Тасдиқланган", "Қоралама"].map((v) => ({ value: v, description: "" }))
            },
            {
                fieldname: "korinish",
                label: __("Кўриниш"),
                fieldtype: "Select",
                options: ["Накладной бўйича", "Кунлик", "Давр жами"].join("\n"),
                default: "Накладной бўйича"
            },
            {
                fieldname: "tur",
                label: __("Ҳужжат тури"),
                fieldtype: "MultiSelectList",
                get_data: () => ["Фарш ишлаб чиқариш", "Қадоқлаш", "Тушёнка", "Пересорт"].map((v) => ({ value: v, description: "" }))
            },
            {
                fieldname: "item_group",
                label: __("Тип (чиққан маҳсулот)"),
                fieldtype: "MultiSelectList",
                get_data: link("Item Group")
            },
            {
                fieldname: "mahsulot",
                label: __("Чиққан маҳсулот"),
                fieldtype: "MultiSelectList",
                get_data: link("Item")
            },
            {
                fieldname: "xomashyo",
                label: __("Сарфланган товар"),
                fieldtype: "MultiSelectList",
                get_data: link("Item")
            }
        ],

        onload(report) {
            kartochka_pastga(report);
            report.page.add_inner_button(__("Excel юклаш"), () => {
                frappe.dom.freeze(__("Excel тайёрланмоқда..."));
                frappe.call({
                    method: M + ".excel_yukla",
                    args: { filters: frappe.query_report.get_values() },
                    timeout: 300,
                    callback(r) {
                        frappe.dom.unfreeze();
                        if (!r.message) return;
                        const bin = atob(r.message);
                        const arr = new Uint8Array(bin.length);
                        for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
                        const f = frappe.query_report.get_values();
                        const a = document.createElement("a");
                        a.href = URL.createObjectURL(new Blob([arr], {
                            type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                        }));
                        a.download = `Ishlab_chiqarish_${f.from_date}_${f.to_date}.xlsx`;
                        document.body.appendChild(a);
                        a.click();
                        a.remove();
                    },
                    error: () => frappe.dom.unfreeze()
                });
            });
        },

        // Баланс / Жами баланс / Чиқиш % / 1 кг таннархи — doim kerak emas: odatda yig'iq, "＋" bosilsa ochiladi,
        // "−" bosilsa yana yopiladi. Holat sahifa yangilansa ham saqlanadi (localStorage).
        after_datatable_render(datatable) {
            const KALIT = "pokiza_ich_tahlil_ochiq";
            const cols = datatable.getColumns();
            const tugma = cols.find((c) => c.id === "ochish");
            const idx = cols.filter((c) => TAHLIL.includes(c.id)).map((c) => c.colIndex);
            if (!tugma) return;
            const $r = frappe.query_report.$report;
            $r.addClass("ich-hisobot");

            const qoy = () => {
                const ochiq = localStorage.getItem(KALIT) === "1";
                const el = uslub();
                el.textContent = ochiq ? "" : idx.map((i) => `.ich-hisobot .dt-cell--col-${i} { display: none !important; }`).join("\n");
                const $h = $r.find(`.dt-cell--header-${tugma.colIndex} .dt-cell__content`);
                $h.html(`<span class="ich-tugma" title="${ochiq ? __("Баланс устунларини йиғиш") : __("Баланс, жами баланс, чиқиш %, 1 кг таннархини очиш")}"
                    style="cursor:pointer; font-weight:700; font-size:16px; color:#1e7b4f; display:block; text-align:center;">${ochiq ? "−" : "＋"}</span>`);
            };
            kartochka_pastga(frappe.query_report);

            $r.off("click.ichtahlil").on("click.ichtahlil", ".ich-tugma", (e) => {
                e.stopPropagation();
                localStorage.setItem(KALIT, localStorage.getItem(KALIT) === "1" ? "0" : "1");
                qoy();
            });
            qoy();

        },

        formatter(value, row, column, data, default_formatter) {
            if (column.fieldname === "ochish") return "";
            if (column.fieldname === "bom") {
                if (!data || !data.bom) return "";
                // kunlik / davrda bir nechta BOM bo'lishi mumkin — ro'yxatdan (nomning o'zida vergul bor, matn bo'linmaydi)
                return (data.bomlar || [data.bom]).map((b) =>
                    `<a href="/app/bom/${encodeURIComponent(b)}" style="color:#1e7b4f">${frappe.utils.escape_html(b)}</a>`).join("; ");
            }
            const SON = ["qty", "rate", "summa", "balans", "jami_balans", "chiqish", "kg_tannarx"];
            if (data && SON.includes(column.fieldname) && (data[column.fieldname] === null || data[column.fieldname] === undefined)) {
                value = "";  // bo'sh katakda "0,00" chiqmasin
            } else {
                value = default_formatter(value, row, column, data);
            }
            if (!data) return value;
            if (column.fieldname === "holat" && data.holat === "Қоралама") {
                return `<span style="color:#b45309; font-weight:600;">${value}</span>`;
            }
            if (column.fieldname === "pe" && data.pe) {
                return `<a href="/app/production-entry/${encodeURIComponent(data.pe)}">${frappe.utils.escape_html(data.pe)}</a>`;
            }
            if (data.is_head) {
                // Накладной ko'rinishida hujjat raqami Номи'ning o'zida bosiladi (o'ngdagi ustunga aylantirmasdan)
                if (column.fieldname === "nomi" && data.hujjat) {
                    return `<b><a href="/app/stock-entry/${encodeURIComponent(data.hujjat)}">№ ${frappe.utils.escape_html(data.hujjat)}</a></b>`;  // PE — alohida ustunda
                }
                return `<b>${value}</b>`;
            }
            if (data.is_section) {
                if (value === "" || value === null || value === undefined) return "";
                // faqat nom va sonlar rangli; sana / hujjat odatiy ko'rinishda
                if (column.fieldname !== "nomi" && !SON.includes(column.fieldname)) return value;
                return `<span style="font-weight:700; color:${RANG[data.is_section]}">${value}</span>`;
            }
            if (data.is_item && (column.fieldname === "nomi" || column.fieldname === "tip")) {
                // tovar qatori daraxtda bo'lim bilan bir darajada (alohida yig'ilmasin) — ichkarilik faqat ko'rinishda
                return `<span style="padding-left:18px">${value}</span>`;
            }
            if (column.fieldname === "balans" || column.fieldname === "jami_balans") {
                const v = data[column.fieldname];
                if (v && Math.abs(v) >= 1) {
                    return `<span style="color:${v < 0 ? "#b71c1c" : "#1b5e20"}">${value}</span>`;
                }
            }
            return value;
        }
    };
})();
