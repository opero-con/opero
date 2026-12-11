"""Install hooks."""

from __future__ import annotations

from opero.patches.v0_2 import add_travel_request_custom_fields
from opero.patches.v0_3 import add_company_display_name
from opero.patches.v0_4 import (
	add_employee_pps_number,
	add_employee_website_fields,
	add_project_budget_unit,
	add_time_allocation_manager_role,
	adopt_publish_statuses,
	make_rate_factors_project_owned,
	split_stakeholder_types_into_roles,
	use_alternative_personnel_image,
)


def after_install():
	"""Create schema that patches add on upgrade.

	A fresh install marks every patch as done without running it, so fields the
	code reads unconditionally must also be created here.
	"""
	add_travel_request_custom_fields.execute()
	add_company_display_name.execute()
	add_employee_website_fields.execute()
	use_alternative_personnel_image.execute()
	adopt_publish_statuses.update_employee_fields()
	add_employee_pps_number.execute()
	add_project_budget_unit.execute()
	make_rate_factors_project_owned.execute()
	add_time_allocation_manager_role.execute()
	split_stakeholder_types_into_roles.ensure_website_roles()
