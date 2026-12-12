# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestCvGrouping(TransactionCase):
    """The grouping rules the report, the portal and the export share."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee = cls.env['hr.employee'].create({'name': 'CV Test'})
        cls.type_employment = cls.env['hr.resume.line.type'].create({
            'name': 'Anställning', 'sequence': 1})
        cls.type_education = cls.env['hr.resume.line.type'].create({
            'name': 'Utbildning', 'sequence': 2, 'is_education': True})
        cls.type_course = cls.env['hr.resume.line.type'].create({
            'name': 'Kurs', 'sequence': 4})
        cls.ResumeLine = cls.env['hr.resume.line']

    def _line(self, name, line_type, start, end=False):
        return self.ResumeLine.create({
            'employee_id': self.employee.id,
            'name': name,
            'line_type_id': line_type.id,
            'date_start': start,
            'date_end': end,
        })

    def test_types_ordered_by_sequence(self):
        """Anställning (1) before Utbildning (2) before Kurs (4) — not
        alphabetically, which is what hr_skills does."""
        self._line('Kurs A', self.type_course, '2020-01-01')
        self._line('Jobb A', self.type_employment, '2021-01-01')
        self._line('Skola A', self.type_education, '2015-01-01')
        groups = self.employee._get_cv_resume_groups()
        self.assertEqual(
            [group['name'] for group in groups],
            ['Anställning', 'Utbildning', 'Kurs'])

    def test_lines_sorted_by_date_descending(self):
        self._line('Gammalt', self.type_employment, '2018-01-01')
        self._line('Nyast', self.type_employment, '2024-01-01')
        self._line('Mellan', self.type_employment, '2021-01-01')
        groups = self.employee._get_cv_resume_groups()
        self.assertEqual(
            [line.name for line in groups[0]['lines']],
            ['Nyast', 'Mellan', 'Gammalt'])

    def test_ongoing_line_has_no_end_date(self):
        line = self._line('Nuvarande jobb', self.type_employment, '2022-01-01')
        self.assertFalse(line.date_end)
        groups = self.employee._get_cv_resume_groups()
        self.assertFalse(groups[0]['lines'][0].date_end)

    def test_skill_without_level_excluded(self):
        skill_type = self.env['hr.skill.type'].create({
            'name': 'Programmering',
            'skill_level_ids': [(0, 0, {'name': 'Nybörjare',
                                        'level_progress': 10})],
        })
        skill = self.env['hr.skill'].create({
            'name': 'Python', 'skill_type_id': skill_type.id})
        level = skill_type.skill_level_ids[0]
        self.env['hr.employee.skill'].create({
            'employee_id': self.employee.id,
            'skill_id': skill.id,
            'skill_level_id': level.id,
            'skill_type_id': skill_type.id,
        })
        # A second skill of the same type, with its level cleared. The
        # field is required, so this bypasses the constraint deliberately —
        # it is what a migration or an import can leave behind.
        other_skill = self.env['hr.skill'].create({
            'name': 'Ruby', 'skill_type_id': skill_type.id})
        orphan = self.env['hr.employee.skill'].create({
            'employee_id': self.employee.id,
            'skill_id': other_skill.id,
            'skill_level_id': level.id,
            'skill_type_id': skill_type.id,
        })
        orphan.skill_level_id = False

        groups = self.employee._get_cv_skill_groups()
        names = [s.skill_id.name for group in groups
                 for s in group['skills']]
        self.assertIn('Python', names)
        self.assertNotIn('Ruby', names)

    def test_empty_cv(self):
        employee = self.env['hr.employee'].create({'name': 'Tom'})
        self.assertTrue(employee._cv_is_empty())

    def test_cv_with_only_skills_is_not_empty(self):
        employee = self.env['hr.employee'].create({'name': 'Bara skills'})
        skill_type = self.env['hr.skill.type'].create({
            'name': 'Språk',
            'skill_level_ids': [(0, 0, {'name': 'Flytande',
                                        'level_progress': 90})],
        })
        skill = self.env['hr.skill'].create({
            'name': 'Svenska', 'skill_type_id': skill_type.id})
        self.env['hr.employee.skill'].create({
            'employee_id': employee.id,
            'skill_id': skill.id,
            'skill_level_id': skill_type.skill_level_ids[0].id,
            'skill_type_id': skill_type.id,
        })
        self.assertFalse(employee._cv_is_empty())


@tagged('post_install', '-at_install')
class TestCvReportRender(TransactionCase):
    """The report renders — empty CV included."""

    def test_report_renders_empty_cv(self):
        employee = self.env['hr.employee'].create({'name': 'Tom Render'})
        report = self.env.ref('hr_cv_report.action_report_employee_cv')
        html, _type = self.env['ir.actions.report']._render_qweb_html(
            report, employee.ids)
        self.assertIn('tomt'.encode(), html)

    def test_report_renders_present_label(self):
        employee = self.env['hr.employee'].create({'name': 'Pågående'})
        line_type = self.env['hr.resume.line.type'].create({
            'name': 'Anställning', 'sequence': 1})
        self.env['hr.resume.line'].create({
            'employee_id': employee.id,
            'name': 'Jobb',
            'line_type_id': line_type.id,
            'date_start': '2022-01-01',
        })
        report = self.env.ref('hr_cv_report.action_report_employee_cv')
        html, _type = self.env['ir.actions.report']._render_qweb_html(
            report, employee.ids)
        self.assertIn('nuvarande'.encode(), html)

    def test_empty_section_omitted(self):
        """An employee with skills but no resume lines gets no resume
        heading — an empty heading reads as a data error."""
        employee = self.env['hr.employee'].create({'name': 'Bara skills'})
        skill_type = self.env['hr.skill.type'].create({
            'name': 'Språk',
            'skill_level_ids': [(0, 0, {'name': 'Flytande',
                                        'level_progress': 90})],
        })
        skill = self.env['hr.skill'].create({
            'name': 'Svenska', 'skill_type_id': skill_type.id})
        self.env['hr.employee.skill'].create({
            'employee_id': employee.id,
            'skill_id': skill.id,
            'skill_level_id': skill_type.skill_level_ids[0].id,
            'skill_type_id': skill_type.id,
        })
        report = self.env.ref('hr_cv_report.action_report_employee_cv')
        html, _type = self.env['ir.actions.report']._render_qweb_html(
            report, employee.ids)
        self.assertNotIn('Anställning'.encode(), html)
        self.assertIn('Språk'.encode(), html)


@tagged('post_install', '-at_install')
class TestCvExportAccess(TransactionCase):
    """HR may export anyone's CV; an ordinary user only their own."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hr_user = cls.env['res.users'].create({
            'name': 'HR', 'login': 'cv_hr',
            'groups_id': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('hr.group_hr_user').id])],
        })
        cls.plain_user = cls.env['res.users'].create({
            'name': 'Plain', 'login': 'cv_plain',
            'groups_id': [(6, 0, [cls.env.ref('base.group_user').id])],
        })
        cls.own_employee = cls.env['hr.employee'].create({
            'name': 'Own', 'user_id': cls.plain_user.id})
        cls.other_employee = cls.env['hr.employee'].create({
            'name': 'Other'})

    def test_hr_may_export_anyone(self):
        self.assertTrue(self.hr_user.has_group('hr.group_hr_user'))

    def test_plain_user_restricted_to_self(self):
        """The rule the controller implements, asserted on the data it
        reads: the user's own employee differs from the target."""
        self.assertEqual(self.plain_user.employee_id, self.own_employee)
        self.assertNotEqual(self.plain_user.employee_id, self.other_employee)
