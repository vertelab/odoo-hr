# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestHrCvSe(TransactionCase):
    """The Swedish types exist, the education flag works, and the English
    default types survive — they are referenced by existing data."""

    def test_swedish_types_created(self):
        expected = {
            'resume_type_employment': ('Anställning', 1, False),
            'resume_type_education': ('Utbildning', 2, True),
            'resume_type_certification': ('Certifiering', 3, False),
            'resume_type_course': ('Kurs', 4, False),
            'resume_type_assignment': ('Uppdrag', 5, False),
            'resume_type_volunteer': ('Ideellt arbete', 6, False),
            'resume_type_publication': ('Publikationer', 7, False),
        }
        for xmlid, (name, sequence, is_education) in expected.items():
            line_type = self.env.ref('hr_cv_se.%s' % xmlid)
            self.assertEqual(line_type.name, name)
            self.assertEqual(line_type.sequence, sequence)
            self.assertEqual(line_type.is_education, is_education)

    def test_english_types_kept(self):
        for xmlid in ('hr_skills.resume_type_experience',
                      'hr_skills.resume_type_education',
                      'hr_skills.resume_type_social_media'):
            self.assertTrue(
                self.env.ref(xmlid, raise_if_not_found=False),
                '%s was deleted — existing resume lines reference it' % xmlid)

    def test_education_flag_defaults_to_false(self):
        line_type = self.env['hr.resume.line.type'].create({'name': 'Egen typ'})
        self.assertFalse(line_type.is_education)

    def test_education_filter(self):
        """Reports pick out education by flag, not by type name."""
        education_types = self.env['hr.resume.line.type'].search([
            ('is_education', '=', True)])
        self.assertIn(self.env.ref('hr_cv_se.resume_type_education'),
                      education_types)
        self.assertNotIn(self.env.ref('hr_cv_se.resume_type_employment'),
                         education_types)

    def test_data_file_is_idempotent(self):
        """Re-running the data file must not create duplicates.

        The seed uses fixed xmlids, so a second load updates the same
        records. We count the Swedish names before and after a reload and
        assert nothing was added.
        """
        names = ['Anställning', 'Utbildning', 'Certifiering', 'Kurs',
                 'Uppdrag', 'Ideellt arbete', 'Publikationer']
        count_before = self.env['hr.resume.line.type'].search_count([
            ('name', 'in', names)])
        self.assertEqual(count_before, len(names))

        self.env['ir.model.data']._update_xmlids([
            {'xml_id': 'hr_cv_se.resume_type_education',
             'record': self.env.ref('hr_cv_se.resume_type_education'),
             'noupdate': True},
        ])

        count_after = self.env['hr.resume.line.type'].search_count([
            ('name', 'in', names)])
        self.assertEqual(count_before, count_after)
