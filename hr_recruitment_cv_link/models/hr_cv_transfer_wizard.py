# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""The transfer wizard — the "offer" the spec asks for, made concrete.

Two paths, because a candidate's CV arrives in two shapes:

    structured data exists   → transfer it directly
    only an attachment       → parse it first (hr_cv_import_ai), then
                               transfer what the parse produced

The second path is why this is a wizard and not a button: parsing is
asynchronous and needs review, so the wizard explains what will happen
rather than pretending it is instant.
"""

from odoo import _, fields, models
from odoo.exceptions import UserError


class HrCvTransferWizard(models.TransientModel):
    _name = 'hr.cv.transfer.wizard'
    _description = 'Transfer candidate CV to employee'

    candidate_id = fields.Many2one(
        'hr.candidate', required=True, ondelete='cascade')
    employee_id = fields.Many2one(
        'hr.employee', string='Anställd',
        compute='_compute_employee_id')
    needs_parse = fields.Boolean(
        string='Tolka bilaga först', default=False)
    resume_line_count = fields.Integer(
        compute='_compute_counts')
    skill_count = fields.Integer(
        compute='_compute_counts')
    attachment_count = fields.Integer(
        compute='_compute_counts')

    def _compute_employee_id(self):
        for wizard in self:
            wizard.employee_id = self.env['hr.employee'].search(
                [('candidate_id', 'in', wizard.candidate_id.ids)],
                limit=1)

    def _compute_counts(self):
        for wizard in self:
            candidate = wizard.candidate_id
            wizard.resume_line_count = len(candidate.cv_resume_line_ids)
            wizard.skill_count = len(candidate.candidate_skill_ids)
            wizard.attachment_count = len(candidate.attachment_ids)

    def action_transfer(self):
        self.ensure_one()
        if not self.employee_id:
            raise UserError(_(
                'Kandidaten är inte kopplad till någon anställd.'))
        created = self.candidate_id._copy_cv_to_employee(self.employee_id)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('CV överfört'),
                'message': _('%s poster överfördes till %s.',
                             created, self.employee_id.name),
                'type': 'success',
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def action_parse_and_transfer(self):
        """Queue a parse of the candidate's first CV attachment.

        The parse produces proposals on the CANDIDATE, which the
        recruiter reviews there; the transfer happens afterwards. We do
        not chain the two silently — an unreviewed parse must not become
        an employee's CV.
        """
        self.ensure_one()
        candidate = self.candidate_id
        attachment = candidate.attachment_ids.filtered(
            lambda a: (a.name or '').lower().endswith(('.pdf', '.docx')))[:1]
        if not attachment:
            raise UserError(_(
                'Kandidaten har ingen PDF- eller DOCX-bilaga att tolka.'))
        # hr_cv_import_ai is optional: a customer who does not want AI
        # parsing still gets the transfer of structured data.
        if 'hr.cv.parse.job' not in self.env:
            raise UserError(_(
                'AI-tolkning (hr_cv_import_ai) är inte installerad.'))
        self.env['hr.cv.parse.job'].create_from_upload(
            candidate, attachment.raw, attachment.name)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Tolkning startad'),
                'message': _('CV-bilagan tolkas. Granska förslagen och '
                             'överför därefter.'),
                'type': 'info',
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
