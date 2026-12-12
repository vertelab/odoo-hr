# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""hr.evaluation.skill → hr.employee.skill — assessed vs registered level.

THE PROBLEM THIS SOLVES: an evaluation records what a manager and the
employee think ("current_level_manager = 3, Advanced"). The CV records
what is registered on the employee ("hr.employee.skill.skill_level_id").
The two are stored in different places with different scales, so a
development plan could not answer the only question that matters: is the
registered level the one we agreed on?

WHY A COMPUTED COMPARISON AND NOT A SYNC: writing the assessed level into
hr.employee.skill would make the evaluation silently change the CV — and a
manager's opinion is not the same as a registered competence. The
comparison is shown; updating the CV is a deliberate action
(`action_apply_to_cv`).

THE SCALES DO NOT MATCH. hr.evaluation.skill uses a five-step selection
(0–4), hr.skill.level an arbitrary catalogue with `level_progress` 0–100.
The mapping is therefore by PROGRESS, not by name: 0 → 0 %, 1 → 25 %,
2 → 50 %, 3 → 75 %, 4 → 100 %. A customer with three levels gets the
closest one, which is the honest answer — not a failure.
"""

from odoo import _, api, fields, models

# Assessed level (0–4) → the progress it represents.
LEVEL_TO_PROGRESS = {
    '0': 0,
    '1': 25,
    '2': 50,
    '3': 75,
    '4': 100,
}


class HrEvaluationSkill(models.Model):
    _inherit = 'hr.evaluation.skill'

    employee_skill_id = fields.Many2one(
        'hr.employee.skill', string='Registered skill',
        compute='_compute_employee_skill_id', store=True,
        help='The employee\'s registered skill for this catalogue entry. '
             'Empty when the skill is not registered on the employee.')
    registered_level_id = fields.Many2one(
        'hr.skill.level', string='Registered level',
        compute='_compute_gap', store=True)
    level_gap = fields.Selection([
        ('match', 'Match'),
        ('below', 'Below assessed'),
        ('above', 'Above assessed'),
        ('missing', 'Not registered'),
    ], string='Gap', compute='_compute_gap', store=True,
        help='Registered level compared with the level the manager '
             'assessed. "Not registered" means the employee has no '
             'hr.employee.skill row for this skill.')

    @api.depends('evaluation_id.employee_id', 'skill_id')
    def _compute_employee_skill_id(self):
        for line in self:
            employee = line.evaluation_id.employee_id
            if not employee or not line.skill_id:
                line.employee_skill_id = False
                continue
            line.employee_skill_id = employee.employee_skill_ids.filtered(
                lambda s: s.skill_id == line.skill_id)[:1]

    @api.depends('employee_skill_id.skill_level_id', 'current_level_manager')
    def _compute_gap(self):
        for line in self:
            registered = line.employee_skill_id.skill_level_id
            line.registered_level_id = registered
            if not registered:
                line.level_gap = 'missing'
                continue
            assessed = LEVEL_TO_PROGRESS.get(
                line.current_level_manager or '')
            if assessed is None:
                line.level_gap = False
                continue
            registered_progress = registered.level_progress or 0
            if registered_progress == assessed:
                line.level_gap = 'match'
            elif registered_progress < assessed:
                line.level_gap = 'below'
            else:
                line.level_gap = 'above'

    def action_apply_to_cv(self):
        """Write the assessed level to the employee's CV.

        Deliberate, per row: the manager's assessment becomes the
        registered level only when someone says so. A skill that is not
        registered at all is created.
        """
        for line in self:
            employee = line.evaluation_id.employee_id
            if not employee or not line.skill_id:
                continue
            level = line._level_for_assessed()
            if not level:
                continue
            if line.employee_skill_id:
                line.employee_skill_id.skill_level_id = level
                continue
            self.env['hr.employee.skill'].create({
                'employee_id': employee.id,
                'skill_id': line.skill_id.id,
                'skill_level_id': level.id,
                'skill_type_id': line.skill_id.skill_type_id.id,
            })
        return True

    def _level_for_assessed(self):
        """The catalogue level closest to the assessed progress."""
        self.ensure_one()
        assessed = LEVEL_TO_PROGRESS.get(self.current_level_manager or '')
        if assessed is None:
            return self.env['hr.skill.level']
        levels = self.skill_id.skill_type_id.skill_level_ids
        if not levels:
            return self.env['hr.skill.level']
        return levels.sorted(
            key=lambda l: abs((l.level_progress or 0) - assessed))[:1]
