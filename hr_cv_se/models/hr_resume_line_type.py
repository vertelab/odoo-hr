# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class HrResumeLineType(models.Model):
    """Flag education entries so reports and statistics can filter them.

    Odoo's own CV report hard-codes the xmlid
    `hr_skills.resume_type_education` to know what counts as education. That
    works as long as the customer uses the English default types — but a
    Swedish customer has "Utbildning", and a customer may split education
    into several types ("Grundutbildning", "Yrkesutbildning"). A flag on the
    type answers "is this education?" without naming a specific record.

    The flag defaults to False: a type created by a user is not education
    until someone says it is.
    """

    _inherit = 'hr.resume.line.type'

    is_education = fields.Boolean(
        string='Is Education',
        default=False,
        help='Marks this type as education, so CV reports and statistics '
             'can pick out education entries without depending on a '
             'specific type name.',
    )
