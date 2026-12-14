import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, nowdate

from import_costing.costing.calc import CostingError, calculate


class CostingSheet(Document):
	def validate(self):
		self.remove_blank_rows()
		self.set_defaults()
		self.fill_exchange_rates()
		try:
			calculate(self, frappe.get_cached_doc("Costing Settings"))
		except CostingError as e:
			frappe.throw(str(e))
		self.validate_vendor_usage()
		self.title = self.customer_name or self.customer or self.opportunity or _("Costing")

	def remove_blank_rows(self):
		self.vendors = [v for v in self.vendors if v.supplier]
		self.items = [i for i in self.items if i.supplier or i.item_code or flt(i.vendor_rate)]
		for t in (self.vendors, self.items):
			for idx, row in enumerate(t, start=1):
				row.idx = idx

	def set_defaults(self):
		if not self.currency and self.company:
			self.currency = frappe.get_cached_value("Company", self.company, "default_currency")
		if not self.default_markup_mode:
			settings = frappe.get_cached_doc("Costing Settings")
			self.default_markup_mode = settings.default_markup_mode or "Multiply"
			if not self.default_markup_percent:
				self.default_markup_percent = settings.default_markup_percent
		if self.opportunity and not self.customer:
			opp = frappe.db.get_value("Opportunity", self.opportunity, ["opportunity_from", "party_name"], as_dict=True)
			if opp and opp.opportunity_from == "Customer":
				self.customer = opp.party_name

	def fill_exchange_rates(self):
		from erpnext.setup.utils import get_exchange_rate

		for v in self.vendors:
			if v.currency == self.currency:
				v.exchange_rate = 1
			elif not flt(v.exchange_rate):
				v.exchange_rate = get_exchange_rate(v.currency, self.currency, self.posting_date or nowdate())

	def validate_vendor_usage(self):
		used = {i.supplier for i in self.items}
		unused = [v.supplier for v in self.vendors if v.supplier not in used]
		if unused:
			frappe.msgprint(
				_("These vendors have no items: {0}").format(", ".join(unused)),
				indicator="orange",
				alert=True,
			)

	def on_submit(self):
		if not self.vendors or not self.items:
			frappe.throw(_("Add at least one vendor offer and one item."))
		# Keep the link to a draft Quotation when this is an amendment
		if self.amended_from and not self.quotation:
			q = frappe.db.get_value("Costing Sheet", self.amended_from, "quotation")
			if q and frappe.db.get_value("Quotation", q, "docstatus") == 0:
				self.db_set("quotation", q)

	def before_cancel(self):
		# Allow cancel → amend while a Quotation still points here; the amended
		# sheet then refreshes that Quotation with "Update Quotation".
		self.ignore_linked_doctypes = ("Quotation",)
