# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestRecruitmentCvLink(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.line_type = cls.env['hr.resume.line.type'].create({
            'name': 'Anställning', 'sequence': 1})
        cls.skill_type = cls.env['hr.skill.type'].create({
            'name': 'Programmering',
            'skill_level_ids': [(0, 0, {'name': 'Avancerad',
                                        'level_progress': 80})],
        })
        cls.skill = cls.env['hr.skill'].create({
            'name': 'Python', 'skill_type_id': cls.skill_type.id})
        cls.partner = cls.env['res.partner'].create({
            'name': 'Kandidat Kandidatsson', 'email': 'k@example.com'})
        cls.candidate = cls.env['hr.candidate'].create({
            'partner_name': 'Kandidat Kandidatsson',
            'partner_id': cls.partner.id,
            'email_from': 'k@example.com',
        })

    def _cv_line(self, name='Acme AB'):
        return self.env['hr.candidate.resume.line'].create({
            'candidate_id': self.candidate.id,
            'name': name,
            'line_type_id': self.line_type.id,
            'date_start': '2019-01-01',
            'date_end': '2022-01-01',
        })

    # ── Transfer ───────────────────────────────────────────────────────

    def test_transfer_copies_lines_and_skills(self):
        self._cv_line()
        self.env['hr.candidate.skill'].create({
            'candidate_id': self.candidate.id,
            'skill_id': self.skill.id,
            'skill_level_id': self.skill_type.skill_level_ids[0].id,
            'skill_type_id': self.skill_type.id,
        })
        employee = self.env['hr.employee'].create({
            'name': 'Kandidat Kandidatsson',
            'candidate_id': [(4, self.candidate.id)],
        })
        created = self.candidate._copy_cv_to_employee(employee)
        self.assertEqual(created, 2)
        self.assertEqual(employee.resume_line_ids.name, 'Acme AB')
        self.assertEqual(employee.employee_skill_ids.skill_id, self.skill)

    def test_transfer_is_idempotent(self):
        self._cv_line()
        employee = self.env['hr.employee'].create({'name': 'Anställd'})
        self.candidate._copy_cv_to_employee(employee)
        self.candidate._copy_cv_to_employee(employee)
        self.assertEqual(len(employee.resume_line_ids), 1)

    def test_transfer_is_a_copy(self):
        """The candidate keeps its data — GDPR erasure of the candidate
        must not destroy the employee's history."""
        self._cv_line()
        employee = self.env['hr.employee'].create({'name': 'Anställd'})
        self.candidate._copy_cv_to_employee(employee)
        self.assertEqual(len(self.candidate.cv_resume_line_ids), 1)
        self.candidate.unlink()
        self.assertEqual(len(employee.resume_line_ids), 1)

    def test_transfer_requires_employee(self):
        with self.assertRaises(Exception):
            self.candidate.action_transfer_cv_to_employee()

    # ── Talent pool ────────────────────────────────────────────────────

    def test_no_consent_no_storage(self):
        with self.assertRaises(ValidationError):
            self.env['hr.talent.pool.entry'].create({
                'candidate_id': self.candidate.id,
                'consent': False,
            })

    def test_consent_recorded_with_timestamp(self):
        entry = self.env['hr.talent.pool.entry'].create({
            'candidate_id': self.candidate.id,
            'consent': True,
            'consent_scope': 'Framtida tjänster inom teknik',
            'consent_expiry': fields.Date.today() + timedelta(days=365),
        })
        self.assertTrue(entry.consent_date)
        self.assertTrue(entry.consent_scope)

    def test_purge_on_expiry(self):
        expired = self.env['hr.talent.pool.entry'].create({
            'candidate_id': self.candidate.id,
            'consent': True,
            'consent_expiry': fields.Date.today() - timedelta(days=1),
        })
        self.env['hr.talent.pool.entry']._cron_purge_expired()
        self.assertFalse(expired.exists())

    def test_valid_consent_not_purged(self):
        entry = self.env['hr.talent.pool.entry'].create({
            'candidate_id': self.candidate.id,
            'consent': True,
            'consent_expiry': fields.Date.today() + timedelta(days=30),
        })
        self.env['hr.talent.pool.entry']._cron_purge_expired()
        self.assertTrue(entry.exists())

    def test_expiry_warning(self):
        entry = self.env['hr.talent.pool.entry'].create({
            'candidate_id': self.candidate.id,
            'consent': True,
            'consent_expiry': fields.Date.today() + timedelta(days=10),
        })
        count = self.env['hr.talent.pool.entry']._cron_warn_expiring()
        self.assertGreaterEqual(count, 1)
        self.assertTrue(entry.activity_ids)

    def test_consent_withdrawal_removes_entry(self):
        entry = self.env['hr.talent.pool.entry'].create({
            'candidate_id': self.candidate.id,
            'consent': True,
            'consent_expiry': fields.Date.today() + timedelta(days=365),
        })
        entry.action_withdraw_consent()
        self.assertFalse(entry.exists())

    def test_not_contactable_excluded_from_match(self):
        job = self.env['hr.job'].create({
            'name': 'Utvecklare', 'skill_ids': [(4, self.skill.id)]})
        self.env['hr.candidate.skill'].create({
            'candidate_id': self.candidate.id,
            'skill_id': self.skill.id,
            'skill_level_id': self.skill_type.skill_level_ids[0].id,
            'skill_type_id': self.skill_type.id,
        })
        entry = self.env['hr.talent.pool.entry'].create({
            'candidate_id': self.candidate.id,
            'consent': True,
            'consent_expiry': fields.Date.today() + timedelta(days=365),
        })
        self.assertIn(entry, job._talent_pool_matches())
        entry.action_mark_not_contactable()
        self.assertNotIn(entry, job._talent_pool_matches())

    def test_job_without_skills_matches_nothing(self):
        job = self.env['hr.job'].create({'name': 'Utan krav'})
        self.assertFalse(job._talent_pool_matches())

    def test_contact_logged(self):
        entry = self.env['hr.talent.pool.entry'].create({
            'candidate_id': self.candidate.id,
            'consent': True,
            'consent_expiry': fields.Date.today() + timedelta(days=365),
        })
        entry.action_log_contact()
        self.assertEqual(entry.contact_count, 1)
        self.assertTrue(entry.last_contact_date)

    def test_erasure_removes_everything(self):
        self._cv_line()
        entry = self.env['hr.talent.pool.entry'].create({
            'candidate_id': self.candidate.id,
            'consent': True,
            'consent_expiry': fields.Date.today() + timedelta(days=365),
        })
        candidate = self.candidate
        entry.action_erase()
        self.assertFalse(entry.exists())
        self.assertFalse(candidate.exists())
