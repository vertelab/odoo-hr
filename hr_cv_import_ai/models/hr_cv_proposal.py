# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""A proposed CV entry — the review step between AI output and CV data.

THE RULE THIS MODEL EXISTS TO ENFORCE: nothing the AI produced reaches
`hr.resume.line` or `hr.employee.skill` until a human accepts it. The
proposal is a separate table with its own state, so "has this been
reviewed?" is a query, not a convention.

Accepting is per row, not per job: a CV with five entries where three are
right must not force an all-or-nothing choice. Editing before accepting
is also per row — an accepted row is written from the proposal's CURRENT
values, so an edit made in the review form is what lands.
"""

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class HrCvProposal(models.Model):
    _name = 'hr.cv.proposal'
    _description = 'CV Proposal from AI Parsing'
    _order = 'job_id, proposal_type desc, id'

    job_id = fields.Many2one(
        'hr.cv.parse.job', required=True, ondelete='cascade', index=True)
    employee_id = fields.Many2one(
        related='job_id.employee_id', store=True, index=True)

    proposal_type = fields.Selection([
        ('resume_line', 'Resume line'),
        ('skill', 'Skill'),
    ], required=True, default='resume_line')

    state = fields.Selection([
        ('pending', 'Pending review'),
        ('accepted', 'Accepted'),
        ('rejected', 'Rejected'),
    ], default='pending', required=True, index=True)

    # ── Resume line fields ─────────────────────────────────────────────
    name = fields.Char(required=True)
    line_type_id = fields.Many2one('hr.resume.line.type', string='Type')
    date_start = fields.Date()
    date_end = fields.Date()
    description = fields.Text()

    # ── Skill fields ───────────────────────────────────────────────────
    skill_id = fields.Many2one('hr.skill', string='Matched skill')
    is_new_skill = fields.Boolean(
        string='Not in catalogue', readonly=True,
        help='The AI found a skill that does not exist in hr.skill. '
             'Accepting it creates the catalogue entry first.')
    level_hint = fields.Char(
        string='Suggested level', readonly=True,
        help='What the document said or implied — "expert", "5 years". '
             'The level itself is chosen by the reviewer.')
    skill_level_id = fields.Many2one(
        'hr.skill.level', string='Level',
        help='Level to write when the proposal is accepted. Pre-filled '
             'from the hint when a matching level exists.')
    evidence = fields.Char(
        string='Evidence', readonly=True,
        help='The phrase in the document the skill was read from.')

    # ── Review aids ────────────────────────────────────────────────────
    is_duplicate = fields.Boolean(
        string='Possible duplicate', readonly=True,
        help='A matching entry already exists on the employee. Not '
             'pre-selected for acceptance.')
    existing_level = fields.Char(
        string='Existing level', readonly=True)
    needs_classification = fields.Boolean(
        string='Needs classification', readonly=True,
        help='The AI could not match the entry to a resume line type.')

    def _default_for_review(self):
        """Pre-select everything except duplicates and unclassified rows.

        A duplicate is not wrong — it is unverified. Pre-selecting it
        means a re-parse of an unchanged CV silently doubles the data.
        """
        return not self.is_duplicate and not self.needs_classification

    # ── Actions ────────────────────────────────────────────────────────

    def action_accept(self):
        """Write the accepted rows to the employee's CV.

        Only pending rows are touched: accepting twice must not create the
        record twice.
        """
        for proposal in self.filtered(lambda p: p.state == 'pending'):
            if proposal.proposal_type == 'resume_line':
                proposal._accept_resume_line()
            else:
                proposal._accept_skill()
            proposal.state = 'accepted'
        return True

    def action_reject(self):
        self.filtered(lambda p: p.state == 'pending').write(
            {'state': 'rejected'})
        return True

    def _accept_resume_line(self):
        self.ensure_one()
        if not self.date_start:
            raise UserError(_(
                'Raden "%s" saknar startdatum. Fyll i det innan du '
                'godkänner.') % self.name)
        self.env['hr.resume.line'].create({
            'employee_id': self.employee_id.id,
            'name': self.name,
            'line_type_id': self.line_type_id.id or False,
            'date_start': self.date_start,
            'date_end': self.date_end or False,
            'description': self.description or False,
            'ai_origin': True,
            'ai_source_attachment_id': self.job_id.attachment_id.id,
        })

    def _accept_skill(self):
        self.ensure_one()
        skill = self.skill_id
        if not skill:
            skill = self._create_catalogue_skill()
            self.skill_id = skill.id

        level = self.skill_level_id or skill.skill_type_id.skill_level_ids[:1]
        if not level:
            raise UserError(_(
                'Färdighetstypen "%s" har inga nivåer. Lägg till nivåer '
                'innan färdigheten kan godkännas.')
                % skill.skill_type_id.name)

        existing = self.employee_id.employee_skill_ids.filtered(
            lambda s: s.skill_id == skill)
        if existing:
            existing[:1].write({'skill_level_id': level.id})
            return
        self.env['hr.employee.skill'].create({
            'employee_id': self.employee_id.id,
            'skill_id': skill.id,
            'skill_level_id': level.id,
            'skill_type_id': skill.skill_type_id.id,
        })

    def _create_catalogue_skill(self):
        """Create the missing catalogue entry.

        The type is taken from the level the reviewer chose — the levels
        belong to a type, so choosing a level IS choosing a type. Falling
        back to "the first type in the catalogue" would put every new
        skill in whatever type happens to sort first, which is how a
        catalogue becomes useless.

        When ESCO is installed and the skill can be matched, the ESCO code
        is set on creation — the spec's "map at the point of entry".
        """
        self.ensure_one()
        skill_type = self.skill_level_id.skill_type_id
        if not skill_type:
            raise UserError(_(
                'Välj en nivå för färdigheten innan du godkänner — nivån '
                'avgör vilken färdighetstyp färdigheten hamnar i.'))
        values = {
            'name': self.name,
            'skill_type_id': skill_type.id,
        }
        esco_code = self._match_esco_code()
        if esco_code:
            values['esco'] = esco_code
        return self.env['hr.skill'].create(values)

    def _match_esco_code(self):
        """Look up the skill name among imported ESCO skills.

        Only an EXACT name match is accepted. A fuzzy match on a taxonomy
        code is a guess about someone's competence, and a wrong ESCO code
        is worse than none — it travels into reports.
        """
        self.ensure_one()
        if 'esco' not in self.env['hr.skill']._fields:
            return False
        match = self.env['hr.skill'].search([
            ('name', '=ilike', self.name),
            ('esco', '!=', False),
        ], limit=1)
        return match.esco or False

    def action_accept_all(self):
        return self.filtered(self._default_for_review).action_accept()

    @api.model
    def _default_skill_level(self, level_hint, skill_type):
        """Map a textual level hint to a catalogue level, or nothing.

        "expert" → the level with the highest progress; "basic" → the
        lowest. Anything else stays empty and the reviewer chooses — a
        guess about someone's competence is worse than no guess.
        """
        if not level_hint or not skill_type:
            return self.env['hr.skill.level']
        levels = skill_type.skill_level_ids.sorted(
            key=lambda l: l.level_progress or 0)
        if not levels:
            return self.env['hr.skill.level']
        hint = level_hint.lower()
        if hint in ('expert', 'advanced', 'high', 'expert/advanced'):
            return levels[-1]
        if hint in ('basic', 'beginner', 'low', 'novice'):
            return levels[0]
        if hint in ('good', 'intermediate', 'medium'):
            return levels[len(levels) // 2]
        return self.env['hr.skill.level']
