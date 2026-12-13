def opportunity_dashboard(data):
	"""Show Costing Sheets under the Opportunity's Connections tab."""
	data.setdefault("transactions", []).append({"label": "Costing", "items": ["Costing Sheet"]})
	return data
