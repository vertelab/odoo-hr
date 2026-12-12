# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""CV data on hr.employee — the grouping the report and the export share.

The grouping lives on the model rather than in the report because three
consumers need the same answer to "what does this CV contain, and in what
order?":

    the QWeb report     renders it
    the JSON export     serialises it
    the portal          shows it

Duplicating the ordering rules in three places is how a CV ends up sorted
one way in the PDF and another way on the web page.

Two rules are not obvious and are therefore stated here:

    resume lines   grouped by type, types ordered by `sequence`
                   (Anställning before Utbildning before Kurs …), and
                   within a type by `date_start` descending.
    skills         grouped by `skill_type_id`, and a skill WITHOUT a
                   `skill_level_id` is excluded. A skill nobody has
                   assessed says nothing on a CV — it is a catalogue entry,
                   not a competence.
"""

from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    # ── Resume lines ───────────────────────────────────────────────────

    def _get_cv_resume_groups(self):
        """Resume lines grouped by type, in CV order.

        Returns a list of dicts (not a defaultdict keyed on a recordset):
        QWeb iterates lists predictably, and the export needs a stable
        order that does not depend on dict insertion.

        A line without a type is not dropped — it is grouped under
        "Other" at the end, because the data exists and hiding it would
        make the CV silently incomplete.
        """
        self.ensure_one()
        groups = {}
        for line in self.resume_line_ids:
            line_type = line.line_type_id
            key = line_type.id if line_type else 0
            if key not in groups:
                groups[key] = {
                    'type': line_type,
                    'name': line_type.name if line_type else None,
                    'sequence': line_type.sequence if line_type else 9999,
                    'lines': self.env['hr.resume.line'],
                }
            groups[key]['lines'] |= line

        ordered = sorted(
            groups.values(),
            key=lambda g: (g['sequence'], g['name'] or ''))
        for group in ordered:
            group['lines'] = group['lines'].sorted(
                key=lambda l: (l.date_start or fields.Date.today(),
                               l.id),
                reverse=True)
        return ordered

    # ── Skills ─────────────────────────────────────────────────────────

    def _get_cv_skill_groups(self):
        """Skills grouped by skill type, excluding unassessed skills.

        `skill_level_id` is required by hr.employee.skill, so the exclusion
        is defensive: a migration or an import can leave it empty, and a
        CV line "Python — (nothing)" is worse than no line.
        """
        self.ensure_one()
        groups = {}
        for skill in self.employee_skill_ids:
            if not skill.skill_level_id:
                continue
            skill_type = skill.skill_type_id
            key = skill_type.id if skill_type else 0
            if key not in groups:
                groups[key] = {
                    'type': skill_type,
                    'name': skill_type.name if skill_type else None,
                    'skills': self.env['hr.employee.skill'],
                }
            groups[key]['skills'] |= skill

        ordered = sorted(
            groups.values(), key=lambda g: (g['name'] or ''))
        for group in ordered:
            group['skills'] = group['skills'].sorted(
                key=lambda s: (
                    -(s.skill_level_id.level_progress or 0),
                    s.skill_id.name or ''))
        return ordered

    # ── Emptiness ──────────────────────────────────────────────────────

    def _cv_is_empty(self):
        """True when there is nothing to print.

        Used by the report to show a message instead of a blank page, and
        by the portal to explain why the page looks bare.
        """
        self.ensure_one()
        return not self.resume_line_ids and not self._get_cv_skill_groups()
