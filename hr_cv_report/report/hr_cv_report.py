# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""The CV report — a thin wrapper around the grouping on hr.employee.

Why a separate AbstractModel at all, when hr_skills already has
`report.hr_skills.report_employee_cv`? Because that report is not what a
Swedish CV looks like:

    it orders resume lines by the type NAME (a defaultdict key), not by
    `sequence`, so "Anställning" and "Certifiering" come out alphabetically;
    it prints the COMPANY's email and phone in the side panel, not the
    employee's;
    it has no "nuvarande" handling — it prints the word "Present";
    it does not omit empty sections, so an employee with skills but no
    resume lines gets an empty heading.

Replacing it would break the hr_skills wizard (which passes colours and
flags through /print/cv). So this report is additive: same model, own
report_name, own button.
"""

from odoo import _, models


class ReportEmployeeCv(models.AbstractModel):
    _name = 'report.hr_cv_report.report_employee_cv'
    _description = 'Employee CV (Swedish layout)'

    def _get_report_values(self, docids, data=None):
        employees = self.env['hr.employee'].browse(docids)
        return {
            'doc_ids': docids,
            'doc_model': 'hr.employee',
            'docs': employees,
            'resume_groups': {
                employee: employee._get_cv_resume_groups()
                for employee in employees
            },
            'skill_groups': {
                employee: employee._get_cv_skill_groups()
                for employee in employees
            },
            'is_empty': {
                employee: employee._cv_is_empty()
                for employee in employees
            },
            'present_label': _('nuvarande'),
        }
