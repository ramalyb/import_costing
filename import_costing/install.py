import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from import_costing.costing.calc import DEFAULT_SLABS

CUSTOM_FIELDS = {
	"Quotation": [
		{
			"fieldname": "costing_sheet",
			"label": "Costing Sheet",
			"fieldtype": "Link",
			"options": "Costing Sheet",
			"insert_after": "order_type",
			"read_only": 1,
			"no_copy": 1,
			"allow_on_submit": 1,
		}
	],
	"Quotation Item": [
		{
			"fieldname": "costing_sheet_item",
			"label": "Costing Sheet Item",
			"fieldtype": "Data",
			"insert_after": "item_name",
			"read_only": 1,
			"hidden": 1,
			"no_copy": 1,
		}
	],
}


def after_install():
	after_migrate()
	settings = frappe.get_single("Costing Settings")
	settings.duty_percent = 6
	settings.duty_incoterms = "DDP"
	settings.legalization_incoterms = "DDP"
	settings.default_markup_percent = 20
	settings.default_markup_mode = "Multiply"
	settings.set("legalization_slabs", [])
	for frm, fixed, pct in DEFAULT_SLABS:
		settings.append("legalization_slabs", {"from_amount": frm, "fixed_amount": fixed, "percent": pct})
	settings.save(ignore_permissions=True)


def after_migrate():
	create_custom_fields(CUSTOM_FIELDS, update=True)
