# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    'name': 'HR: CV Sweden (Svenska CV-typer)',
    'version': '18.0.1.0.0',
    'summary': 'Swedish resume line types and an education flag.',
    'category': 'Human Resources',
    'description': '''
HR: CV Sweden
=============

    Odoo's hr_skills ships three resume line types: Experience, Education
    and Social Media. A Swedish CV needs more — certifications, courses,
    assignments, volunteer work, publications — and it orders them
    differently: employment and education first.

    This module adds the types as DATA and one flag, nothing else:

        Anställning      1
        Utbildning       2   is_education
        Certifiering     3
        Kurs             4
        Uppdrag          5
        Ideellt arbete   6
        Publikationer    7

    The English types are kept. They are referenced by existing resume
    lines — including the one hr_skills creates automatically when an
    employee is created — so deleting them would break data.

    is_education on hr.resume.line.type answers "is this education?"
    without naming a specific record. Odoo's own CV report hard-codes the
    xmlid of the English Education type; a Swedish customer has
    "Utbildning", and a customer may split education into several types.

    Features:

        - Seven Swedish resume line types, seeded idempotently
        - is_education flag on hr.resume.line.type
        - The flag is editable in the resume line type list
    ''',
    'author': 'Vertel Sverige AB',
    'website': 'https://vertel.se/apps/odoo-hr/hr_cv_se',
    'license': 'AGPL-3',
    'depends': [
        'hr_skills',
    ],
    'data': [
        'data/hr_resume_line_type_data.xml',
        'views/hr_resume_line_type_views.xml',
    ],
    'application': False,
    'installable': True,
    'auto_install': False,
}
