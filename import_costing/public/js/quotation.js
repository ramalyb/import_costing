frappe.ui.form.on("Quotation", {
	refresh(frm) {
		if (frm.doc.costing_sheet) {
			frm.add_custom_button(
				__("Costing Sheet"),
				() => frappe.set_route("Form", "Costing Sheet", frm.doc.costing_sheet),
				__("View")
			);
		}
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Costing Sheet"), () => get_from_costing_sheet(frm), __("Get Items From"));
		}
	},
});

function get_from_costing_sheet(frm) {
	const filters = { docstatus: 1 };
	if (frm.doc.opportunity) filters.opportunity = frm.doc.opportunity;
	else if (frm.doc.quotation_to === "Customer" && frm.doc.party_name) filters.customer = frm.doc.party_name;

	const has_items = (frm.doc.items || []).some((d) => d.item_code);
	const d = new frappe.ui.Dialog({
		title: __("Get Prices from Costing Sheet"),
		fields: [
			{
				fieldname: "costing_sheet",
				fieldtype: "Link",
				label: __("Costing Sheet"),
				options: "Costing Sheet",
				reqd: 1,
				default: frm.doc.costing_sheet,
				get_query: () => ({ filters }),
				description: frm.doc.opportunity
					? __("Showing submitted sheets for {0}", [frm.doc.opportunity])
					: __("Showing submitted sheets for this customer"),
			},
			{
				fieldname: "mode",
				fieldtype: "Select",
				label: __("Apply"),
				options: [
					{ value: "replace", label: __("Replace all items with the costing items") },
					{ value: "update", label: __("Update prices of matching items only") },
				],
				default: has_items ? "update" : "replace",
			},
		],
		primary_action_label: __("Get"),
		primary_action(v) {
			frappe.call({
				method: "import_costing.api.costing_to_quotation",
				args: {
					source_name: v.costing_sheet,
					target_doc: frm.doc,
					replace: v.mode === "replace" ? 1 : 0,
				},
				freeze: true,
				callback(r) {
					if (!r.message) return;
					const n = r.message.__costing_rows;
					frappe.model.sync(r.message);
					frm.refresh();
					frm.dirty();
					d.hide();
					frappe.show_alert({ message: __("{0} item prices taken from {1}", [n, v.costing_sheet]), indicator: "green" });
				},
			});
		},
	});
	d.show();
}
