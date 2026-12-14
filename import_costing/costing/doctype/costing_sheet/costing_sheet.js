frappe.ui.form.on("Costing Sheet", {
	setup(frm) {
		frm.set_query("supplier", "items", () => ({
			filters: { name: ["in", (frm.doc.vendors || []).map((v) => v.supplier).filter(Boolean)] },
		}));
		frm.set_query("supplier_quotation", "vendors", () => ({
			filters: Object.assign(
				{ docstatus: 1 },
				frm.doc.opportunity && frappe.meta.has_field("Supplier Quotation", "opportunity")
					? { opportunity: frm.doc.opportunity }
					: {}
			),
		}));
	},

	onload(frm) {
		frappe
			.call("import_costing.api.get_costing_settings")
			.then((r) => {
				frm._costing_settings = r.message;
				if (frm.is_new() && !frm.doc.default_markup_mode) {
					frm.set_value("default_markup_mode", r.message.default_markup_mode || "Multiply");
					frm.set_value("default_markup_percent", r.message.default_markup_percent);
				}
			});
		if (frm.is_new() && frm.doc.company && !frm.doc.currency) {
			frm.set_value(
				"currency",
				frappe.get_doc(":Company", frm.doc.company)?.default_currency || frappe.defaults.get_default("currency")
			);
		}
	},

	refresh(frm) {
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Supplier Quotation"), () => get_supplier_quotations(frm), __("Get Items From"));
		}
		if (frm.doc.docstatus === 1) {
			if (!frm.doc.quotation) {
				frm.add_custom_button(
					__("Quotation"),
					() =>
						frappe.call({
							method: "import_costing.api.make_quotation",
							args: { source_name: frm.doc.name },
							freeze: true,
							callback(r) {
								const doc = frappe.model.sync(r.message)[0];
								frappe.set_route("Form", doc.doctype, doc.name);
							},
						}),
					__("Create")
				);
			} else {
				frm.add_custom_button(__("Update Quotation"), () =>
					frappe.confirm(
						__("Replace all items and rates in {0} with this costing?", [frm.doc.quotation]),
						() =>
							frappe
								.call({
									method: "import_costing.api.update_quotation",
									args: { costing_sheet: frm.doc.name },
									freeze: true,
								})
								.then((r) => {
									frappe.show_alert({ message: __("{0} updated", [r.message]), indicator: "green" });
									frappe.set_route("Form", "Quotation", r.message);
								})
					)
				);
			}
		}
		if (frm.doc.opportunity) {
			frm.add_custom_button(__("Opportunity"), () => frappe.set_route("Form", "Opportunity", frm.doc.opportunity), __("View"));
		}
	},

	company(frm) {
		if (frm.doc.company) {
			frappe.db.get_value("Company", frm.doc.company, "default_currency").then((r) => {
				if (!frm.doc.currency) frm.set_value("currency", r.message.default_currency);
			});
		}
	},

	currency(frm) {
		(frm.doc.vendors || []).forEach((v) => set_exchange_rate(frm, v.doctype, v.name));
	},

	posting_date(frm) {
		recalc(frm);
	},
});

frappe.ui.form.on("Costing Sheet Vendor", {
	vendors_add(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		row.markup_percent = frm.doc.default_markup_percent;
		row.markup_mode = frm.doc.default_markup_mode || "Multiply";
		row.incoterm = row.incoterm || "DDP";
		frm.refresh_field("vendors");
	},
	vendors_remove: recalc,
	supplier(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.supplier && !row.currency) {
			frappe.db.get_value("Supplier", row.supplier, "default_currency").then((r) => {
				if (r.message.default_currency) frappe.model.set_value(cdt, cdn, "currency", r.message.default_currency);
			});
		}
		recalc(frm);
	},
	currency(frm, cdt, cdn) {
		set_exchange_rate(frm, cdt, cdn);
	},
	exchange_rate: recalc,
	incoterm: recalc,
	freight: recalc,
	other_charges: recalc,
	markup_percent: recalc,
	markup_mode: recalc,
});

frappe.ui.form.on("Costing Sheet Item", {
	items_remove: recalc,
	supplier: recalc,
	qty: recalc,
	vendor_rate: recalc,
});

function set_exchange_rate(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!row.currency || !frm.doc.currency) return;
	if (row.currency === frm.doc.currency) {
		frappe.model.set_value(cdt, cdn, "exchange_rate", 1);
		return;
	}
	frappe
		.call({
			method: "erpnext.setup.utils.get_exchange_rate",
			args: {
				from_currency: row.currency,
				to_currency: frm.doc.currency,
				transaction_date: frm.doc.posting_date,
			},
		})
		.then((r) => frappe.model.set_value(cdt, cdn, "exchange_rate", r.message || 0));
}

function recalc(frm) {
	if (!frm._costing_settings || frm.doc.docstatus !== 0) return;
	window.import_costing_calc(frm.doc, frm._costing_settings);
	frm.refresh_field("vendors");
	frm.refresh_field("items");
	[
		"total_vendor_offer",
		"total_local_charges",
		"total_cost",
		"total_selling",
		"total_margin",
		"margin_percent",
	].forEach((f) => frm.refresh_field(f));
}

function get_supplier_quotations(frm) {
	const filters = { docstatus: 1 };
	if (frm.doc.opportunity && frappe.meta.has_field("Supplier Quotation", "opportunity")) {
		filters.opportunity = frm.doc.opportunity;
	}
	new frappe.ui.form.MultiSelectDialog({
		doctype: "Supplier Quotation",
		target: frm,
		setters: { supplier: null },
		get_query() {
			return { filters };
		},
		action(selections) {
			if (!selections || !selections.length) return;
			this.dialog.hide();
			frappe
				.call({
					method: "import_costing.api.get_supplier_quotation_data",
					args: { names: selections },
					freeze: true,
				})
				.then((r) => {
					// drop the empty rows a new form starts with
					frm.doc.vendors = (frm.doc.vendors || []).filter((v) => v.supplier);
					frm.doc.items = (frm.doc.items || []).filter((i) => i.supplier || i.item_code || i.vendor_rate);
					const company_currency = frappe.get_doc(":Company", frm.doc.company)?.default_currency;
					(r.message || []).forEach((sq) => {
						let v = (frm.doc.vendors || []).find((x) => x.supplier === sq.supplier);
						if (!v) {
							v = frm.add_child("vendors", {
								supplier: sq.supplier,
								markup_percent: frm.doc.default_markup_percent,
								markup_mode: frm.doc.default_markup_mode || "Multiply",
								incoterm: "DDP",
							});
						}
						v.supplier_quotation = sq.supplier_quotation;
						v.currency = sq.currency;
						if (sq.incoterm) v.incoterm = sq.incoterm;
						if (sq.currency === frm.doc.currency) v.exchange_rate = 1;
						else if (frm.doc.currency === company_currency) v.exchange_rate = sq.exchange_rate;
						else set_exchange_rate(frm, v.doctype, v.name);
						// replace earlier lines from the same supplier quotation
						frm.doc.items = (frm.doc.items || []).filter(
							(i) => i.supplier_quotation !== sq.supplier_quotation
						);
						sq.items.forEach((d) => frm.add_child("items", d));
					});
					(frm.doc.items || []).forEach((d, i) => (d.idx = i + 1));
					(frm.doc.vendors || []).forEach((d, i) => (d.idx = i + 1));
					recalc(frm);
					frm.dirty();
				});
		},
	});
}
