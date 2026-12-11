"""Set Timesheet starts at to 08:30 where it is empty; an empty value placed every entry at midnight."""

from opero.patches.v0_4 import add_hr_work_day_start


def execute():
	add_hr_work_day_start.execute()
