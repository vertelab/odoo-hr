# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Talent pool matching on a job position.

"Show me how many people we already know who could do this job" is the
question that makes a talent pool worth maintaining. The answer is a
count on the job, and a search that respects consent and the
do-not-contact flag.

WHAT THIS DELIBERATELY DOES NOT DO: rank candidates. hr_workstyle's design
principle applies here too — the module shows who matches, not who is
best. A score invites automatic filtering, and automatic filtering of
people is a decision that needs a human.
"""

from odoo import _, api, fields, models


class HrJob(models.Model):
    _inherit = 'hr.job'

    talent_pool_match_count = fields.Integer(
        string='Talent pool matches',
        compute='_compute_talent_pool_match_count',
        help='Candidates in the talent pool whose CV lists at least one of '
             'this position\'s required skills.')

    @api.depends('skill_ids')
    def _compute_talent_pool_match_count(self):
        Entry = self.env['hr.talent.pool.entry']
        for job in self:
            job.talent_pool_match_count = len(job._talent_pool_matches())

    def _talent_pool_matches(self):
        """Entries with at least one of the job's skills, consent valid.

        A job without skills matches nothing: "everyone" is not a match,
        and showing the whole pool for a job that has not defined its
        requirements teaches recruiters to ignore the number.
        """
        self.ensure_one()
        if not self.skill_ids:
            return self.env['hr.talent.pool.entry']
        return self.env['hr.talent.pool.entry'].search([
            ('consent', '=', True),
            ('consent_withdrawn', '=', False),
            ('not_contactable', '=', False),
            ('candidate_id.candidate_skill_ids.skill_id', 'in',
             self.skill_ids.ids),
        ])

    def action_open_talent_pool_matches(self):
        self.ensure_one()
        entries = self._talent_pool_matches()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Matchningar i talangpoolen'),
            'res_model': 'hr.talent.pool.entry',
            'view_mode': 'list,form',
            'domain': [('id', 'in', entries.ids)],
        }
