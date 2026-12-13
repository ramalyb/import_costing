app_name = "import_costing"
app_title = "Import Costing"
app_publisher = "Import Costing Contributors"
app_description = "Import costing sheet (duty, legalization, freight, mark-up) linked to Opportunity and Quotation"
app_email = "dev@example.com"
app_license = "mit"
required_apps = ["erpnext"]

app_include_js = ["/assets/import_costing/js/costing_calc.js"]

doctype_js = {
	"Opportunity": "public/js/opportunity.js",
	"Quotation": "public/js/quotation.js",
}

doc_events = {
	"Quotation": {
		"after_insert": "import_costing.api.quotation_after_insert",
		"validate": "import_costing.api.quotation_validate",
		"on_trash": "import_costing.api.quotation_on_trash",
	}
}

override_doctype_dashboards = {
	"Opportunity": "import_costing.overrides.opportunity_dashboard",
}

after_install = "import_costing.install.after_install"
after_migrate = "import_costing.install.after_migrate"
