from __future__ import annotations

import re
from secrets import randbelow

import frappe

PARTNER_ID_PATTERN = re.compile(r"^P\d{5}$")


def make_partner_name() -> str:
	for _attempt in range(50):
		name = f"P{randbelow(100_000):05d}"
		if not frappe.db.exists("Partner", name):
			return name
	frappe.throw("Could not allocate a unique Partner ID.")


def execute():
	if not frappe.db.exists("DocType", "Partner"):
		return

	for old_name in frappe.get_all("Partner", pluck="name"):
		if PARTNER_ID_PATTERN.fullmatch(old_name):
			continue
		frappe.rename_doc("Partner", old_name, make_partner_name(), force=True)
