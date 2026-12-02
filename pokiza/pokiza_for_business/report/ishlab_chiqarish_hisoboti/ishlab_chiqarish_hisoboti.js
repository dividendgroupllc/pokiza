// Ishlab Chiqarish Hisoboti — ВЫДАНО / ПОЛУЧЕНО / БАЛАНС bloklari (Business dasturi ko'rinishida).
// Ko'rinishlar: Накладной бўйича / Кунлик / Давр жами. Filtrlar ko'p tanlovli.
(function () {
    const M = "pokiza.pokiza_for_business.report.ishlab_chiqarish_hisoboti.ishlab_chiqarish_hisoboti";
    const link = (doctype, filters) => (txt) => frappe.db.get_link_options(doctype, txt, filters);
    // fon bo'yalmaydi — faqat yozuv va sonlar qalin va rangli
    const RANG = { "ВЫДАНО": "#b42318", "ПОЛУЧЕНО": "#1e7b4f", "БАЛАНС": "#9a6a00" };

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

        formatter(value, row, column, data, default_formatter) {
            const SON = ["qty", "rate", "summa", "balans", "jami_balans", "chiqish", "kg_tannarx"];
            if (data && SON.includes(column.fieldname) && (data[column.fieldname] === null || data[column.fieldname] === undefined)) {
                value = "";  // bo'sh katakda "0,00" chiqmasin
            } else {
                value = default_formatter(value, row, column, data);
            }
            if (!data) return value;
            if (column.fieldname === "pe" && data.pe) {
                return `<a href="/app/production-entry/${encodeURIComponent(data.pe)}">${frappe.utils.escape_html(data.pe)}</a>`;
            }
            if (data.is_head) {
                // Накладной ko'rinishida hujjat raqami Номи'ning o'zida bosiladi (o'ngdagi ustunga aylantirmasdan)
                if (column.fieldname === "nomi" && data.hujjat) {
                    const pe = data.pe ? ` · <a href="/app/production-entry/${encodeURIComponent(data.pe)}">${frappe.utils.escape_html(data.pe)}</a>` : "";
                    return `<b><a href="/app/stock-entry/${encodeURIComponent(data.hujjat)}">№ ${frappe.utils.escape_html(data.hujjat)}</a></b>${pe}`;
                }
                return `<b>${value}</b>`;
            }
            if (data.is_section) {
                if (value === "" || value === null || value === undefined) return "";
                // faqat nom va sonlar rangli; sana / hujjat odatiy ko'rinishda
                if (column.fieldname !== "nomi" && !SON.includes(column.fieldname)) return value;
                return `<span style="font-weight:700; color:${RANG[data.is_section]}">${value}</span>`;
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
