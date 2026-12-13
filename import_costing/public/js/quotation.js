frappe.ui.form.on("Quotation", {
	refresh(frm) {
		if (frm.doc.costing_sheet) {
			frm.add_custom_button(
				__("Costing Sheet"),
				() => frappe.set_route("Form", "Costing Sheet", frm.doc.costing_sheet),
				__("View")
			);
		}
	},
});
