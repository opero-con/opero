import frappe
from frappe import _
from frappe.model.document import Document


class ConsultantTaskOrder(Document):
	def validate(self):
		if self.task and frappe.db.get_value("Task", self.task, "project") != self.project:
			frappe.throw(_("Task {0} is not on project {1}.").format(self.task, self.project))
