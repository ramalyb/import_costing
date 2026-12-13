from frappe.model.document import Document
from frappe.utils import flt


class CostingSettings(Document):
	def validate(self):
		self.legalization_slabs.sort(key=lambda s: flt(s.from_amount))
		for i, s in enumerate(self.legalization_slabs, start=1):
			s.idx = i
