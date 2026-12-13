import frappe
from frappe import _
from frappe.utils import flt, nowdate


@frappe.whitelist()
def get_costing_settings():
	"""Settings needed for the live calculation in the browser."""
	s = frappe.get_cached_doc("Costing Settings")
	return {
		"duty_percent": s.duty_percent,
		"duty_incoterms": s.duty_incoterms,
		"legalization_incoterms": s.legalization_incoterms,
		"default_markup_percent": s.default_markup_percent,
		"default_markup_mode": s.default_markup_mode,
		"legalization_slabs": [
			{"from_amount": r.from_amount, "fixed_amount": r.fixed_amount, "percent": r.percent}
			for r in s.legalization_slabs
		],
	}


@frappe.whitelist()
def get_supplier_quotation_data(names):
	"""Vendor header + item rows for the selected Supplier Quotations."""
	names = frappe.parse_json(names) or []
	out = []
	for name in names:
		sq = frappe.get_doc("Supplier Quotation", name)
		sq.check_permission("read")
		out.append(
			{
				"supplier": sq.supplier,
				"supplier_quotation": sq.name,
				"currency": sq.currency,
				"company": sq.company,
				"exchange_rate": sq.conversion_rate,  # vendor currency -> company currency
				"incoterm": sq.get("incoterm"),
				"items": [
					{
						"supplier": sq.supplier,
						"item_code": d.item_code,
						"item_name": d.item_name,
						"description": d.description,
						"uom": d.uom,
						"qty": d.qty,
						"vendor_rate": d.rate,
						"supplier_quotation": sq.name,
						"supplier_quotation_item": d.name,
					}
					for d in sq.items
				],
			}
		)
	return out


def _quotation_party(cs):
	if cs.opportunity:
		opp = frappe.db.get_value(
			"Opportunity", cs.opportunity, ["opportunity_from", "party_name"], as_dict=True
		)
		if opp and opp.party_name:
			return opp.opportunity_from, opp.party_name
	if cs.customer:
		return "Customer", cs.customer
	frappe.throw(_("Set a Customer or an Opportunity on the Costing Sheet first."))


def _set_items(qtn, cs):
	missing = [str(i.idx) for i in cs.items if not i.item_code]
	if missing:
		frappe.throw(_("Item code is missing on Costing Sheet item rows: {0}").format(", ".join(missing)))
	qtn.set("items", [])
	for i in cs.items:
		qtn.append(
			"items",
			{
				"item_code": i.item_code,
				"item_name": i.item_name,
				"description": i.description,
				"qty": i.qty,
				"uom": i.uom,
				"price_list_rate": i.selling_rate,
				"rate": i.selling_rate,
				"costing_sheet_item": i.name,
			},
		)


def _get_sheet(name):
	cs = frappe.get_doc("Costing Sheet", name)
	cs.check_permission("read")
	if cs.docstatus != 1:
		frappe.throw(_("Submit the Costing Sheet before creating or updating the Quotation."))
	return cs


@frappe.whitelist()
def make_quotation(source_name):
	"""Return an unsaved Quotation built from a submitted Costing Sheet."""
	from erpnext.setup.utils import get_exchange_rate

	cs = _get_sheet(source_name)
	if cs.quotation and frappe.db.get_value("Quotation", cs.quotation, "docstatus") in (0, 1):
		frappe.throw(
			_("Quotation {0} is already linked. Use 'Update Quotation' instead.").format(cs.quotation)
		)

	quotation_to, party = _quotation_party(cs)
	company_currency = frappe.get_cached_value("Company", cs.company, "default_currency")

	qtn = frappe.new_doc("Quotation")
	qtn.update(
		{
			"quotation_to": quotation_to,
			"party_name": party,
			"company": cs.company,
			"transaction_date": nowdate(),
			"opportunity": cs.opportunity,
			"costing_sheet": cs.name,
			"currency": cs.currency,
			"conversion_rate": 1
			if cs.currency == company_currency
			else get_exchange_rate(cs.currency, company_currency, nowdate()),
			"ignore_pricing_rule": 1,
		}
	)
	_set_items(qtn, cs)
	qtn.run_method("set_missing_values")
	# keep the costing prices even if a price list rate was fetched
	for row, src in zip(qtn.items, cs.items):
		row.price_list_rate = src.selling_rate
		row.rate = src.selling_rate
		row.discount_percentage = 0
		row.margin_rate_or_amount = 0
	qtn.run_method("calculate_taxes_and_totals")
	return qtn


@frappe.whitelist()
def update_quotation(costing_sheet):
	"""Replace the items of the linked draft Quotation with this sheet's prices."""
	cs = _get_sheet(costing_sheet)
	if not cs.quotation:
		frappe.throw(_("No Quotation is linked to this Costing Sheet."))
	qtn = frappe.get_doc("Quotation", cs.quotation)
	qtn.check_permission("write")
	if qtn.docstatus != 0:
		frappe.throw(
			_("Quotation {0} is submitted or cancelled. Amend the Quotation, then create it again.").format(qtn.name)
		)
	qtn.costing_sheet = cs.name
	qtn.ignore_pricing_rule = 1
	_set_items(qtn, cs)
	qtn.run_method("set_missing_values")
	for row, src in zip(qtn.items, cs.items):
		row.price_list_rate = src.selling_rate
		row.rate = src.selling_rate
		row.discount_percentage = 0
		row.margin_rate_or_amount = 0
	qtn.save()
	return qtn.name


# ---------------------------------------------------------------- Quotation doc_events


def quotation_after_insert(doc, method=None):
	if doc.get("costing_sheet"):
		frappe.db.set_value("Costing Sheet", doc.costing_sheet, "quotation", doc.name, update_modified=False)


def quotation_validate(doc, method=None):
	"""Warn when a quoted rate is below the landed cost from the Costing Sheet."""
	refs = [d.costing_sheet_item for d in doc.items if d.get("costing_sheet_item")]
	if not refs:
		return
	landed = dict(
		frappe.get_all(
			"Costing Sheet Item", filters={"name": ["in", refs]}, fields=["name", "landed_rate"], as_list=True
		)
	)
	below = [
		f"{d.idx}: {d.item_code}"
		for d in doc.items
		if d.get("costing_sheet_item") in landed and flt(d.rate) < flt(landed[d.costing_sheet_item])
	]
	if below:
		frappe.msgprint(
			_("Rate is below landed cost for rows {0}").format(", ".join(below)),
			title=_("Below Cost"),
			indicator="orange",
		)


def quotation_on_trash(doc, method=None):
	if doc.get("costing_sheet"):
		frappe.db.set_value(
			"Costing Sheet",
			{"quotation": doc.name},
			"quotation",
			None,
			update_modified=False,
		)
