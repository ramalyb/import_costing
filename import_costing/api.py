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


def _get_sheet(name):
	cs = frappe.get_doc("Costing Sheet", name)
	cs.check_permission("read")
	if cs.docstatus != 1:
		frappe.throw(_("Submit Costing Sheet {0} before using its prices.").format(name))
	return cs


def apply_costing(qtn, cs, replace=True):
	"""Put the costing sheet's selling prices on a Quotation (saved or not).

	replace=True : Quotation items become exactly the costing items.
	replace=False: only rows whose item code is on the costing sheet get the costing rate.
	"""
	missing = [str(i.idx) for i in cs.items if not i.item_code]
	if missing:
		frappe.throw(_("Item code is missing on Costing Sheet {0}, rows: {1}").format(cs.name, ", ".join(missing)))

	qtn.costing_sheet = cs.name
	qtn.ignore_pricing_rule = 1
	if qtn.currency and qtn.currency != cs.currency:
		frappe.throw(
			_("Quotation currency {0} differs from Costing Sheet currency {1}.").format(qtn.currency, cs.currency)
		)
	qtn.currency = cs.currency

	pairs = []
	if replace:
		qtn.set("items", [])
		for i in cs.items:
			row = qtn.append(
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
			pairs.append((row, i))
	else:
		by_code = {}
		for i in cs.items:
			by_code.setdefault(i.item_code, i)
		for row in qtn.items:
			src = by_code.get(row.item_code)
			if src:
				row.costing_sheet_item = src.name
				pairs.append((row, src))
		if not pairs:
			frappe.throw(_("None of the Quotation items are on Costing Sheet {0}.").format(cs.name))

	qtn.run_method("set_missing_values")
	for row, src in pairs:  # costing price wins over any price list rate fetched above
		row.price_list_rate = src.selling_rate
		row.rate = src.selling_rate
		row.discount_percentage = 0
		row.discount_amount = 0
		row.margin_type = ""
		row.margin_rate_or_amount = 0
	qtn.run_method("calculate_taxes_and_totals")
	return len(pairs)


def _apply_field_map(qtn, opportunity):
	rows = frappe.get_cached_doc("Costing Settings").get("quotation_field_map") or []
	if not rows or not opportunity:
		return
	opp = frappe.get_doc("Opportunity", opportunity)
	for r in rows:
		if opp.meta.has_field(r.opportunity_field) and qtn.meta.has_field(r.quotation_field):
			qtn.set(r.quotation_field, opp.get(r.opportunity_field))


def _new_quotation(cs):
	"""Start from ERPNext's own Opportunity → Quotation mapping when possible, so customer,
	contact, address, CRM reference and same-named custom fields all carry over."""
	if cs.opportunity:
		from erpnext.crm.doctype.opportunity.opportunity import make_quotation as opp_make_quotation

		qtn = opp_make_quotation(cs.opportunity)
		_apply_field_map(qtn, cs.opportunity)
	else:
		if not cs.customer:
			frappe.throw(_("Set a Customer or an Opportunity on the Costing Sheet first."))
		qtn = frappe.new_doc("Quotation")
		qtn.update({"quotation_to": "Customer", "party_name": cs.customer})
	qtn.company = cs.company
	qtn.transaction_date = nowdate()
	if qtn.currency != cs.currency:
		from erpnext.setup.utils import get_exchange_rate

		company_currency = frappe.get_cached_value("Company", cs.company, "default_currency")
		qtn.currency = cs.currency
		qtn.conversion_rate = (
			1 if cs.currency == company_currency else get_exchange_rate(cs.currency, company_currency, nowdate())
		)
		qtn.price_list_currency = None
		qtn.plc_conversion_rate = None
	return qtn


@frappe.whitelist()
def make_quotation(source_name):
	"""Return an unsaved Quotation built from a submitted Costing Sheet."""
	cs = _get_sheet(source_name)
	if cs.quotation and frappe.db.get_value("Quotation", cs.quotation, "docstatus") in (0, 1):
		frappe.throw(
			_("Quotation {0} is already linked. Use 'Update Quotation' instead.").format(cs.quotation)
		)
	qtn = _new_quotation(cs)
	apply_costing(qtn, cs, replace=True)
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
			_("Quotation {0} is submitted or cancelled. Amend the Quotation, then use Get Items From ▸ Costing Sheet on it.").format(qtn.name)
		)
	apply_costing(qtn, cs, replace=True)
	qtn.save()
	return qtn.name


@frappe.whitelist()
def costing_to_quotation(source_name, target_doc, replace=1):
	"""Used by Quotation ▸ Get Items From ▸ Costing Sheet (works on unsaved Quotations)."""
	cs = _get_sheet(source_name)
	qtn = frappe.get_doc(frappe.parse_json(target_doc))
	qtn.check_permission("write" if not qtn.is_new() else "create")
	if qtn.docstatus != 0:
		frappe.throw(_("Only a draft Quotation can take prices from a Costing Sheet."))
	if not qtn.opportunity and cs.opportunity:
		qtn.opportunity = cs.opportunity
	count = apply_costing(qtn, cs, replace=frappe.utils.cint(replace))
	# give new rows client-side names so the open form can take them
	for t in qtn.get_all_children():
		if not t.name:
			t.name = f"new-{frappe.scrub(t.doctype).replace('_', '-')}-{frappe.generate_hash(length=10)}"
			t.set("__islocal", 1)
	qtn.set("__unsaved", 1)
	out = qtn.as_dict()
	out["__costing_rows"] = count
	return out


# ---------------------------------------------------------------- Quotation doc_events


def quotation_on_update(doc, method=None):
	"""Keep Costing Sheet.quotation pointing at the Quotation that uses it."""
	if not doc.get("costing_sheet"):
		return
	if frappe.db.get_value("Costing Sheet", doc.costing_sheet, "quotation") != doc.name:
		frappe.db.set_value("Costing Sheet", doc.costing_sheet, "quotation", doc.name, update_modified=False)
	# a Quotation that switched to another sheet releases the old one
	frappe.db.sql(
		"""update `tabCosting Sheet` set quotation = NULL
		where quotation = %s and name != %s""",
		(doc.name, doc.costing_sheet),
	)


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
