"""Costing calculation, kept free of Frappe imports so it can be unit tested.

Implements a typical import costing sheet, per vendor offer:

    vendor_total        = Σ qty × vendor_rate                    (vendor currency)
    offer_value         = vendor_total × exchange_rate           (quoting currency)
    duty                = offer_value × duty%       if incoterm attracts duty (DDP)
    legalization        = slab(offer_value)         if incoterm attracts legalization (DDP)
    local_charges       = duty + legalization + freight + other_charges
    cost_before_markup  = offer_value + local_charges
    selling_total       = cost × (1 + m)   (Multiply)   |   cost ÷ (1 − m)   (Divide)
    landed_factor       = cost_before_markup / vendor_total
    selling_factor      = selling_total / vendor_total
    item landed_rate    = vendor_rate × landed_factor
    item selling_rate   = vendor_rate × selling_factor

Local charges and mark-up are therefore spread over the items in proportion to
their value, the same "factor" method used in spreadsheet costing.

The top legalization slab is a percentage of the offer value.
"""


class CostingError(ValueError):
	pass


def _f(v):
	try:
		return float(v or 0)
	except (TypeError, ValueError):
		return 0.0


def _r(v, digits=2):
	return round(v + 0.0, digits)


def get(obj, key, default=None):
	if isinstance(obj, dict):
		return obj.get(key, default)
	return getattr(obj, key, default)


def put(obj, key, value):
	if isinstance(obj, dict):
		obj[key] = value
	else:
		setattr(obj, key, value)


def parse_incoterms(text):
	return {s.strip().upper() for s in (text or "").replace("\n", ",").split(",") if s.strip()}


def legalization_charge(offer_value, slabs):
	"""Highest slab whose from_amount <= offer_value."""
	chosen = None
	for s in sorted(slabs or [], key=lambda s: _f(get(s, "from_amount"))):
		if _f(get(s, "from_amount")) <= offer_value:
			chosen = s
	if not chosen:
		return 0.0
	return _f(get(chosen, "fixed_amount")) + offer_value * _f(get(chosen, "percent")) / 100.0


def apply_markup(cost, percent, mode):
	m = _f(percent) / 100.0
	if (mode or "Multiply") == "Divide":
		if m >= 1:
			raise CostingError("Mark-up must be below 100% when mode is Divide (margin on selling price).")
		return cost / (1 - m)
	return cost * (1 + m)


def calculate(sheet, settings):
	"""Calculate a costing sheet in place.

	sheet:    has .vendors, .items, .default_markup_percent, .default_markup_mode
	settings: has .duty_percent, .duty_incoterms, .legalization_incoterms, .legalization_slabs
	Works with Frappe documents or plain dicts.
	"""
	duty_terms = parse_incoterms(get(settings, "duty_incoterms"))
	legal_terms = parse_incoterms(get(settings, "legalization_incoterms"))
	duty_pct = _f(get(settings, "duty_percent"))
	slabs = get(settings, "legalization_slabs") or []

	vendors = get(sheet, "vendors") or []
	items = get(sheet, "items") or []

	by_supplier = {}
	for v in vendors:
		sup = get(v, "supplier")
		if sup in by_supplier:
			raise CostingError(f"Supplier {sup} is listed twice in Vendor Offers. Use one row per supplier.")
		by_supplier[sup] = v
		if not get(v, "markup_mode"):
			put(v, "markup_mode", get(sheet, "default_markup_mode") or "Multiply")
			if get(v, "markup_percent") in (None, ""):
				put(v, "markup_percent", _f(get(sheet, "default_markup_percent")))

	vendor_totals = {s: 0.0 for s in by_supplier}
	for it in items:
		sup = get(it, "supplier")
		if sup not in by_supplier:
			raise CostingError(
				f"Item row {get(it, 'idx', '?')}: supplier {sup or '(blank)'} has no row in Vendor Offers."
			)
		amt = _f(get(it, "qty")) * _f(get(it, "vendor_rate"))
		put(it, "vendor_currency", get(by_supplier[sup], "currency"))
		put(it, "vendor_amount", _r(amt))
		vendor_totals[sup] += amt

	totals = dict(total_vendor_offer=0.0, total_local_charges=0.0, total_cost=0.0, total_selling=0.0)
	factors = {}
	for sup, v in by_supplier.items():
		vt = vendor_totals[sup]
		rate = _f(get(v, "exchange_rate"))
		if rate <= 0:
			raise CostingError(f"Exchange rate is missing for supplier {sup}.")
		term = (get(v, "incoterm") or "").upper()
		offer = vt * rate
		duty = offer * duty_pct / 100.0 if term in duty_terms else 0.0
		legal = legalization_charge(offer, slabs) if term in legal_terms else 0.0
		local = duty + legal + _f(get(v, "freight")) + _f(get(v, "other_charges"))
		cost = offer + local
		selling = apply_markup(cost, get(v, "markup_percent"), get(v, "markup_mode"))
		lf = cost / vt if vt else 0.0
		sf = selling / vt if vt else 0.0
		factors[sup] = (lf, sf)

		put(v, "vendor_total", _r(vt))
		put(v, "offer_value", _r(offer))
		put(v, "duty", _r(duty))
		put(v, "legalization", _r(legal))
		put(v, "local_charges", _r(local))
		put(v, "cost_before_markup", _r(cost))
		put(v, "selling_total", _r(selling))
		put(v, "landed_factor", _r(lf, 9))
		put(v, "selling_factor", _r(sf, 9))

		totals["total_vendor_offer"] += offer
		totals["total_local_charges"] += local
		totals["total_cost"] += cost
		totals["total_selling"] += selling

	for it in items:
		lf, sf = factors[get(it, "supplier")]
		vr, qty = _f(get(it, "vendor_rate")), _f(get(it, "qty"))
		put(it, "landed_rate", _r(vr * lf))
		put(it, "landed_amount", _r(vr * lf * qty))
		put(it, "selling_rate", _r(vr * sf))
		put(it, "selling_amount", _r(vr * sf * qty))

	for k, val in totals.items():
		put(sheet, k, _r(val))
	margin = totals["total_selling"] - totals["total_cost"]
	put(sheet, "total_margin", _r(margin))
	put(sheet, "margin_percent", _r(margin / totals["total_selling"] * 100.0 if totals["total_selling"] else 0.0))
	return sheet


DEFAULT_SLABS = [
	# from_amount, fixed_amount, percent  (defaults; edit in Costing Settings)
	(0, 0, 0),
	(2000, 650, 0),
	(15000, 1150, 0),
	(100001, 2650, 0),
	(250001, 5150, 0),
	(1000001, 0, 0.6),
]
