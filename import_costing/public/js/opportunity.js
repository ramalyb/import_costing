frappe.ui.form.on("Opportunity", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.status === "Lost") return;
		frm.add_custom_button(
			__("Costing Sheet"),
			() => {
				frappe.model.with_doctype("Costing Sheet", () => {
					const cs = frappe.model.get_new_doc("Costing Sheet");
					cs.opportunity = frm.doc.name;
					cs.company = frm.doc.company;
					if (frm.doc.opportunity_from === "Customer") cs.customer = frm.doc.party_name;
					frappe.set_route("Form", "Costing Sheet", cs.name);
				});
			},
			__("Create")
		);
	},
});
