import frappe
from frappe import _
from frappe.model.document import Document

from opero import entity


class ConsultantTaskOrder(Document):
	def autoname(self):
		self.name = entity.entity_series_name(self, "CT-.YY..MM.-.####")

	def validate(self):
		if self.task and frappe.db.get_value("Task", self.task, "project") != self.project:
			frappe.throw(_("Task {0} is not on project {1}.").format(self.task, self.project))
