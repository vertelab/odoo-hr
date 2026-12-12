# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""CV upload on hr.employee, and the state of the last parse.

The upload button starts a job; the form shows the job's state and, on
failure, why. Both live on the employee because that is where the user
is when they wonder "did it work?".
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .cv_extract import SUPPORTED_EXTENSIONS


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    cv_parse_job_ids = fields.One2many(
        'hr.cv.parse.job', 'employee_id', string='CV Parses')
    cv_parse_job_count = fields.Integer(
        compute='_compute_cv_parse_job_count')

    cv_parse_state = fields.Selection(
        related='cv_parse_job_ids.state', string='CV parse state',
        readonly=True)
    cv_parse_error = fields.Text(
        related='cv_parse_job_ids.error_message', string='CV parse error',
        readonly=True)
    cv_pending_proposal_count = fields.Integer(
        compute='_compute_cv_pending_proposal_count',
        string='CV proposals to review')

    @api.depends('cv_parse_job_ids')
    def _compute_cv_parse_job_count(self):
        for employee in self:
            employee.cv_parse_job_count = len(employee.cv_parse_job_ids)

    @api.depends('cv_parse_job_ids.proposal_ids.state')
    def _compute_cv_pending_proposal_count(self):
        for employee in self:
            employee.cv_pending_proposal_count = self.env[
                'hr.cv.proposal'].search_count([
                    ('employee_id', '=', employee.id),
                    ('state', '=', 'pending')])

    # ── The upload wizard ──────────────────────────────────────────────

    def action_upload_cv(self):
        """Open the upload wizard for this employee."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Ladda upp CV'),
            'res_model': 'hr.cv.upload.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_employee_id': self.id},
        }

    def action_open_cv_proposals(self):
        self.ensure_one()
        latest = self.cv_parse_job_ids[:1]
        if not latest:
            raise UserError(_('Det finns ingen CV-tolkning för den här '
                              'anställda.'))
        return latest.action_open_proposals()


class HrCvUploadWizard(models.TransientModel):
    _name = 'hr.cv.upload.wizard'
    _description = 'Upload CV for AI parsing'

    employee_id = fields.Many2one(
        'hr.employee', required=True, ondelete='cascade')
    upload = fields.Binary(string='CV (PDF eller DOCX)', required=True)
    filename = fields.Char(string='Filnamn', required=True)

    def action_parse(self):
        self.ensure_one()
        extension = (self.filename or '').rsplit('.', 1)[-1].lower()
        if extension not in SUPPORTED_EXTENSIONS:
            raise UserError(_(
                'Filtypen "%(ext)s" stöds inte. Ladda upp PDF eller DOCX.',
                ext=extension or _('okänd')))
        job = self.env['hr.cv.parse.job'].create_from_upload(
            self.employee_id, self.upload, self.filename)
        return job.action_open_proposals()
