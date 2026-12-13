// Live costing calculation — same logic as import_costing/costing/calc.py.
// The server recalculates on save, so this only gives instant feedback.
(function (root) {
	const f = (v) => parseFloat(v) || 0;
	const r = (v, d = 2) => {
		const p = Math.pow(10, d);
		return Math.round((v + Number.EPSILON) * p) / p;
	};
	const terms = (t) =>
		new Set(
			(t || "")
				.replace(/\n/g, ",")
				.split(",")
				.map((s) => s.trim().toUpperCase())
				.filter(Boolean)
		);

	function legalization(offer, slabs) {
		let chosen = null;
		[...(slabs || [])]
			.sort((a, b) => f(a.from_amount) - f(b.from_amount))
			.forEach((s) => {
				if (f(s.from_amount) <= offer) chosen = s;
			});
		return chosen ? f(chosen.fixed_amount) + (offer * f(chosen.percent)) / 100 : 0;
	}

	function markup(cost, pct, mode) {
		const m = f(pct) / 100;
		if ((mode || "Multiply") === "Divide") return m >= 1 ? 0 : cost / (1 - m);
		return cost * (1 + m);
	}

	function calculate(doc, settings) {
		const dutyTerms = terms(settings.duty_incoterms);
		const legalTerms = terms(settings.legalization_incoterms);
		const dutyPct = f(settings.duty_percent);
		const vendors = {};
		const vt = {};
		(doc.vendors || []).forEach((v) => {
			vendors[v.supplier] = v;
			vt[v.supplier] = 0;
		});
		(doc.items || []).forEach((it) => {
			const v = vendors[it.supplier];
			const amt = f(it.qty) * f(it.vendor_rate);
			it.vendor_amount = r(amt);
			if (v) {
				it.vendor_currency = v.currency;
				vt[it.supplier] += amt;
			}
		});
		const tot = { offer: 0, local: 0, cost: 0, selling: 0 };
		const factors = {};
		Object.keys(vendors).forEach((sup) => {
			const v = vendors[sup];
			const total = vt[sup];
			const term = (v.incoterm || "").toUpperCase();
			const offer = total * f(v.exchange_rate);
			const duty = dutyTerms.has(term) ? (offer * dutyPct) / 100 : 0;
			const legal = legalTerms.has(term) ? legalization(offer, settings.legalization_slabs) : 0;
			const local = duty + legal + f(v.freight) + f(v.other_charges);
			const cost = offer + local;
			const selling = markup(cost, v.markup_percent, v.markup_mode);
			const lf = total ? cost / total : 0;
			const sf = total ? selling / total : 0;
			factors[sup] = [lf, sf];
			Object.assign(v, {
				vendor_total: r(total),
				offer_value: r(offer),
				duty: r(duty),
				legalization: r(legal),
				local_charges: r(local),
				cost_before_markup: r(cost),
				selling_total: r(selling),
				landed_factor: r(lf, 9),
				selling_factor: r(sf, 9),
			});
			tot.offer += offer;
			tot.local += local;
			tot.cost += cost;
			tot.selling += selling;
		});
		(doc.items || []).forEach((it) => {
			const [lf, sf] = factors[it.supplier] || [0, 0];
			const vr = f(it.vendor_rate);
			const q = f(it.qty);
			Object.assign(it, {
				landed_rate: r(vr * lf),
				landed_amount: r(vr * lf * q),
				selling_rate: r(vr * sf),
				selling_amount: r(vr * sf * q),
			});
		});
		const margin = tot.selling - tot.cost;
		Object.assign(doc, {
			total_vendor_offer: r(tot.offer),
			total_local_charges: r(tot.local),
			total_cost: r(tot.cost),
			total_selling: r(tot.selling),
			total_margin: r(margin),
			margin_percent: r(tot.selling ? (margin / tot.selling) * 100 : 0),
		});
		return doc;
	}

	root.import_costing_calc = calculate;
	if (typeof module !== "undefined" && module.exports) module.exports = calculate;
})(typeof window !== "undefined" ? window : globalThis);
