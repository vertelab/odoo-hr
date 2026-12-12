# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Structured CV data on hr.candidate — and the transfer to hr.employee.

WHY THE CANDIDATE AND NOT THE APPLICANT: in Odoo 18 a person is
`hr.candidate`; `hr.applicant` is one application for one job. A candidate
who applies twice is one person with two applications, and their CV
belongs to the person. Storing it on the applicant would duplicate it per
application and lose it when the application is archived.

THE TRANSFER IS A COPY, NOT A MOVE. Deleting the candidate's data on
request (GDPR) must not destroy the employee's history — so the hire
copies the rows and the candidate keeps its own until retention removes
them.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class HrCandidate(models.Model):
    _inherit = 'hr.candidate'

    cv_resume_line_ids = fields.One2many(
        'hr.candidate.resume.line', 'candidate_id',
        string='CV resume lines')
    cv_resume_line_count = fields.Integer(
        compute='_compute_cv_counts')
    cv_skill_count = fields.Integer(
        compute='_compute_cv_counts')
    cv_structured = fields.Boolean(
        compute='_compute_cv_counts',
        help='True when the candidate has structured CV data — either '
             'entered by hand or from an accepted AI parse.')

    @api.depends('cv_resume_line_ids', 'candidate_skill_ids')
    def _compute_cv_counts(self):
        for candidate in self:
            candidate.cv_resume_line_count = len(candidate.cv_resume_line_ids)
            candidate.cv_skill_count = len(candidate.candidate_skill_ids)
            candidate.cv_structured = bool(
                candidate.cv_resume_line_ids or candidate.candidate_skill_ids)

    def _has_cv_attachment(self):
        """Is there a document that could be parsed?

        Attachments on a candidate are CVs, diplomas and cover letters
        alike; we accept any PDF/DOCX and let the parser fail on a
        document that is not a CV. Guessing from the filename is worse.
        """
        self.ensure_one()
        return bool(self.attachment_ids.filtered(
            lambda a: (a.name or '').lower().endswith(('.pdf', '.docx'))))

    def action_transfer_cv_to_employee(self):
        """Copy this candidate's CV to the linked employee.

        Called from the candidate form and from the hire flow. Returns a
        notification rather than a window: the user's next step is the
        employee record, which the hire flow already opened.
        """
        self.ensure_one()
        employee = self.env['hr.employee'].search(
            [('candidate_id', 'in', self.ids)], limit=1)
        if not employee:
            raise UserError(_(
                'Kandidaten är inte kopplad till någon anställd. Anställ '
                'kandidaten först.'))
        created = self._copy_cv_to_employee(employee)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('CV överfört'),
                'message': _('%s poster överfördes till %s.',
                             created, employee.name),
                'type': 'success',
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def _copy_cv_to_employee(self, employee):
        """Copy resume lines and skills; skip what already exists.

        Idempotent on purpose: running the transfer twice (a user clicks
        twice, or the hire flow and the button both fire) must not double
        the CV.
        """
        self.ensure_one()
        created = 0
        ResumeLine = self.env['hr.resume.line']
        for line in self.cv_resume_line_ids:
            exists = employee.resume_line_ids.filtered(
                lambda l: (l.name or '').strip().lower()
                == (line.name or '').strip().lower()
                and l.date_start == line.date_start)
            if exists:
                continue
            ResumeLine.create({
                'employee_id': employee.id,
                'name': line.name,
                'line_type_id': line.line_type_id.id,
                'date_start': line.date_start,
                'date_end': line.date_end,
                'description': line.description,
            })
            created += 1

        EmployeeSkill = self.env['hr.employee.skill']
        for skill in self.candidate_skill_ids:
            exists = employee.employee_skill_ids.filtered(
                lambda s: s.skill_id == skill.skill_id)
            if exists:
                continue
            EmployeeSkill.create({
                'employee_id': employee.id,
                'skill_id': skill.skill_id.id,
                'skill_level_id': skill.skill_level_id.id,
                'skill_type_id': skill.skill_type_id.id,
            })
            created += 1
        return created

    def _get_employee_create_vals(self):
        """Carry the candidate's CV into the employee on hire.

        hr_recruitment_skills already copies SKILLS this way; we extend
        the same hook with resume lines so the hire does not need a second
        step. The candidate keeps its data (see the module docstring).
        """
        vals = super()._get_employee_create_vals()
        vals['resume_line_ids'] = [(0, 0, {
            'name': line.name,
            'line_type_id': line.line_type_id.id,
            'date_start': line.date_start,
            'date_end': line.date_end,
            'description': line.description,
        }) for line in self.cv_resume_line_ids]
        return vals


class HrCandidateResumeLine(models.Model):
    """A resume line on a candidate.

    Deliberately a separate model rather than a reuse of hr.resume.line:
    hr.resume.line requires an employee, and a candidate is not one. The
    fields mirror it so the copy is a field-for-field transfer.
    """

    _name = 'hr.candidate.resume.line'
    _description = 'Candidate CV line'
    _order = 'line_type_id, date_start desc'
    _rec_name = 'name'

    candidate_id = fields.Many2one(
        'hr.candidate', required=True, ondelete='cascade', index=True)
    name = fields.Char(required=True)
    line_type_id = fields.Many2one(
        'hr.resume.line.type', string='Type')
    date_start = fields.Date(required=True)
    date_end = fields.Date()
    description = fields.Text()

    _sql_constraints = [
        ('date_check',
         'CHECK ((date_start <= date_end OR date_end IS NULL))',
         'The start date must be anterior to the end date.'),
    ]
