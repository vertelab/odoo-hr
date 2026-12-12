# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    'name': 'HR: Recruitment CV Link',
    'version': '18.0.1.0.0',
    'summary': 'Carry a candidate\'s CV into the employment record, and '
               'keep a consent-based talent pool.',
    'category': 'Human Resources/Recruitment',
    'description': '''
HR: Recruitment CV Link
=======================

    A CV that arrives with an application is the best CV data a company
    will ever have — and it is thrown away when the application is
    archived. This module keeps it, under consent, and carries it into the
    employment record when the candidate is hired.

    ON HIRE: the candidate's CV lines and skills are copied to the
    employee. It is a COPY, not a move — deleting the candidate's data on
    request must not destroy the employee's history. The transfer is
    idempotent: running it twice does not double the CV.

    WHERE THE DATA LIVES: on `hr.candidate`, not `hr.applicant`. A person
    who applies twice is one candidate with two applications; the CV
    belongs to the person.

    THE TALENT POOL is the part that needs care:

        no consent, no storage — enforced by a constraint, not a checkbox
        in the UI, so an import cannot bypass it;
        every entry has an expiry, and a daily cron deletes the entry when
        it passes;
        the purge is logged with a count and a date, never with names;
        a candidate who asks not to be contacted is flagged and excluded
        from searches — without being deleted, because "do not call me"
        is not "forget me";
        right to erasure and right to portability are buttons on the
        entry, not a support ticket.

    MATCHING: a job shows how many talent pool candidates list one of its
    required skills. It does not rank them — a score invites automatic
    filtering, and filtering people automatically is a decision that needs
    a human.

    Features:

        - CV lines on hr.candidate
        - Transfer to the employee on hire, with an offer
        - Talent pool with consent, expiry and purge
        - Skill matching per job position
        - GDPR: erasure and portability
    ''',
    'author': 'Vertel Sverige AB',
    'website': 'https://vertel.se/apps/odoo-hr/hr_recruitment_cv_link',
    'license': 'AGPL-3',
    'depends': [
        'hr_recruitment',
        'hr_recruitment_skills',
        'hr_skills',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron.xml',
        'views/hr_recruitment_cv_link_views.xml',
    ],
    'application': False,
    'installable': True,
    'auto_install': False,
}
