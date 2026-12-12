# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Provenance on CV data — which entries came from an AI parse.

Why a flag and a source link, rather than a log line: a recruiter
reviewing an employee's CV a year later needs to know which claims were
typed by a human and which were extracted from a document that may since
have been deleted. The link is to the attachment, not to the job, because
the job is disposable (it is deleted by retention) and the document is the
source of truth.

Manual entries are untouched: the flags default to False, and nothing in
this module sets them except the accept action.
"""

from odoo import fields, models


class HrResumeLine(models.Model):
    _inherit = 'hr.resume.line'

    ai_origin = fields.Boolean(
        string='From AI parsing', readonly=True, copy=False,
        help='Created from an accepted AI proposal. The source document '
             'is recorded on the line.')
    ai_source_attachment_id = fields.Many2one(
        'ir.attachment', string='Source document', readonly=True,
        ondelete='set null', copy=False)


class HrEmployeeSkill(models.Model):
    _inherit = 'hr.employee.skill'

    ai_origin = fields.Boolean(
        string='From AI parsing', readonly=True, copy=False,
        help='Created or levelled from an accepted AI proposal.')
