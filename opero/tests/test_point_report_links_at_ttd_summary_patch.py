import frappe
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_4.point_report_links_at_ttd_summary import execute

OLD_QUERY = (
	"SELECT CONCAT('<a href=\"/app/query-report/Task Time Distribution Report?personnel=', e.name, "
	"'&month=Jan&year=', %(year)s, '&apply_filters=1\">') FROM `tabEmployee` e"
)


class TestPointReportLinksAtTtdSummary(FrappeTestCase):
	def test_month_links_open_ttd_summary(self):
		report = frappe.get_doc(
			doctype="Report",
			report_name="Test Month Links Report",
			ref_doctype="Monthly Time Allocation",
			report_type="Query Report",
			is_standard="No",
			query="SELECT name FROM `tabEmployee`",
		).insert(ignore_permissions=True)
		frappe.db.set_value("Report", report.name, "query", OLD_QUERY)

		execute()

		self.assertEqual(
			frappe.db.get_value("Report", report.name, "query"),
			OLD_QUERY.replace("Task Time Distribution Report", "TTD Summary"),
		)
