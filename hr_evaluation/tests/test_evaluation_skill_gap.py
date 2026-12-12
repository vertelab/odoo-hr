# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestEvaluationSkillGap(TransactionCase):
    """Assessed level (evaluation) vs registered level (CV)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.skill_type = cls.env['hr.skill.type'].create({
            'name': 'Programmering',
            'skill_level_ids': [
                (0, 0, {'name': 'Nybörjare', 'level_progress': 25}),
                (0, 0, {'name': 'God', 'level_progress': 50}),
                (0, 0, {'name': 'Avancerad', 'level_progress': 75}),
                (0, 0, {'name': 'Expert', 'level_progress': 100}),
            ],
        })
        cls.skill = cls.env['hr.skill'].create({
            'name': 'Python', 'skill_type_id': cls.skill_type.id})
        cls.employee = cls.env['hr.employee'].create({'name': 'Anställd'})
        cls.evaluation = cls.env['hr.evaluation'].create({
            'employee_id': cls.employee.id,
        })

    def _assessment(self, manager_level):
        return self.env['hr.evaluation.skill'].create({
            'evaluation_id': self.evaluation.id,
            'skill_id': self.skill.id,
            'current_level_manager': manager_level,
        })

    def test_missing_when_not_registered(self):
        assessment = self._assessment('3')
        self.assertEqual(assessment.level_gap, 'missing')
        self.assertFalse(assessment.employee_skill_id)

    def test_match(self):
        level = self.skill_type.skill_level_ids.filtered(
            lambda l: l.level_progress == 75)
        self.env['hr.employee.skill'].create({
            'employee_id': self.employee.id,
            'skill_id': self.skill.id,
            'skill_level_id': level.id,
            'skill_type_id': self.skill_type.id,
        })
        assessment = self._assessment('3')
        self.assertEqual(assessment.level_gap, 'match')

    def test_below_and_above(self):
        low = self.skill_type.skill_level_ids.filtered(
            lambda l: l.level_progress == 25)
        registered = self.env['hr.employee.skill'].create({
            'employee_id': self.employee.id,
            'skill_id': self.skill.id,
            'skill_level_id': low.id,
            'skill_type_id': self.skill_type.id,
        })
        assessment = self._assessment('3')
        self.assertEqual(assessment.level_gap, 'below')
        assessment.current_level_manager = '1'
        self.assertEqual(assessment.level_gap, 'match')

    def test_apply_to_cv_writes_level(self):
        assessment = self._assessment('4')
        assessment.action_apply_to_cv()
        registered = self.employee.employee_skill_ids.filtered(
            lambda s: s.skill_id == self.skill)
        self.assertEqual(registered.skill_level_id.level_progress, 100)
        self.assertEqual(assessment.level_gap, 'match')

    def test_apply_does_not_happen_implicitly(self):
        """Assessing a level must not change the CV by itself."""
        self._assessment('4')
        self.assertFalse(self.employee.employee_skill_ids)
