# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    'name': 'HR: CV Report',
    'version': '18.0.1.0.0',
    'summary': 'Swedish CV PDF, portal editing and JSON export.',
    'category': 'Human Resources',
    'description': '''
HR: CV Report
=============

    hr_skills has the data model for a CV and one report. The model is
    good; the report is not a Swedish CV:

        it orders resume lines by the type NAME, not by `sequence`, so
        "Anställning" and "Certifiering" come out alphabetically;
        it prints the COMPANY's email and phone in the side panel instead
        of the employee's;
        it prints the English word "Present" rather than "nuvarande";
        it renders empty sections as empty headings.

    This module adds what is missing, without touching hr_skills:

        a PDF report with the employee's own contact details, resume lines
        grouped by type in `sequence` order and sorted by date, skills
        grouped by skill type, empty sections omitted and a message when
        the CV is empty;

        a "Skriv ut CV" button on the employee form;

        a portal page "Mitt CV" where the employee edits their own resume
        lines and skills — and only their own. No route takes an employee
        id, so there is nothing to manipulate in the URL;

        a JSON export for integration. HR users may export anyone's CV;
        everyone else only their own.

    Features:

        - CV PDF report, Swedish layout
        - Print button on the employee form
        - Portal "Mitt CV" with in-place editing
        - JSON export with access rules
    ''',
    'author': 'Vertel Sverige AB',
    'website': 'https://vertel.se/apps/odoo-hr/hr_cv_report',
    'license': 'AGPL-3',
    'depends': [
        'hr_skills',
        'portal',
        'web',
    ],
    'data': [
        'report/hr_cv_report_actions.xml',
        'report/hr_cv_report_templates.xml',
        'views/hr_employee_views.xml',
        'views/portal_templates.xml',
    ],
    'application': False,
    'installable': True,
    'auto_install': False,
}
