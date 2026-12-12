# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    'name': 'HR: CV Import AI',
    'version': '18.0.1.0.0',
    'summary': 'Extract resume lines and skills from an uploaded CV — '
               'with human review before anything is written.',
    'category': 'Human Resources',
    'description': '''
HR: CV Import AI
================

    Filling in a CV by hand for every employee is not realistic — and a
    recruiter who receives a CV as a PDF has the data in the wrong shape.
    This module reads the document and proposes CV entries.

    THE REVIEW STEP IS THE MODULE. Nothing the AI produced reaches
    hr.resume.line or hr.employee.skill until a human accepts it, row by
    row. Each proposal can be edited before it is accepted, and rows that
    duplicate existing data are flagged and not pre-selected.

    What is extracted:

        resume lines    employer/school/course, type, period, description
        skills          matched against hr.skill, with a suggested level
                        when the document states one

    What is not:

        a scanned PDF with no text layer. It fails with an explanation
        instead of an empty parse — an AI given an empty document invents
        a CV.

    Provenance: every created row records that it came from AI parsing and
    which document it came from, so a claim can be traced back to its
    source.

    GDPR: the source document is stored on the employee and deleted with
    them. An optional retention period purges old documents; the cron is
    inactive until a customer enables it and sets a period.

    Features:

        - Upload PDF/DOCX on the employee form
        - AI extraction via the company's default coworker
        - Per-row review: accept, edit, reject
        - Duplicate detection against existing CV data
        - Provenance on created rows
        - Asynchronous via queue_job, with inline fallback
        - Configurable retention for source documents
    ''',
    'author': 'Vertel Sverige AB',
    'website': 'https://vertel.se/apps/odoo-hr/hr_cv_import_ai',
    'license': 'AGPL-3',
    'depends': [
        'hr_skills',
        'ai_agent_core',
        'queue_job',
        # Optional: when installed, extracted skills get their ESCO code
        # at creation. Not a hard dependency — a customer without ESCO
        # requirements should not be forced to install the taxonomy.
        'hr_skill_esco',
    ],
    'external_dependencies': {
        'python': ['pdfminer'],
    },
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron.xml',
        'views/hr_cv_import_ai_views.xml',
    ],
    'application': False,
    'installable': True,
    'auto_install': False,
}
