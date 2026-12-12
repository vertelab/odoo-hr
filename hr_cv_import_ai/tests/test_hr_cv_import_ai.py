# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import io
import json
import zipfile

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models.cv_extract import extract_text


def _docx_bytes(text):
    """A minimal DOCX: a zip with word/document.xml and one paragraph."""
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>%s</w:t>'
        '</w:r></w:p></w:body></w:document>' % text)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('word/document.xml', document)
    return buffer.getvalue()


@tagged('post_install', '-at_install')
class TestExtraction(TransactionCase):

    def test_docx_text_extracted(self):
        content = _docx_bytes(
            'Systemutvecklare, Acme AB, 2019-2022. Python och PostgreSQL.')
        text = extract_text(content, 'cv.docx')
        self.assertIn('Acme AB', text)
        self.assertIn('Python', text)

    def test_unsupported_format_rejected(self):
        with self.assertRaises(UserError):
            extract_text(b'whatever', 'cv.txt')

    def test_empty_document_rejected(self):
        """A scanned PDF has no text layer — we say so instead of
        handing an empty string to the model."""
        with self.assertRaises(UserError) as error:
            extract_text(_docx_bytes(''), 'cv.docx')
        self.assertIn('kunde inte läsas', str(error.exception))


@tagged('post_install', '-at_install')
class TestProposalReview(TransactionCase):
    """The rule the module exists for: nothing is written before accept."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee = cls.env['hr.employee'].create({'name': 'Kandidat'})
        cls.line_type = cls.env['hr.resume.line.type'].create({
            'name': 'Anställning', 'sequence': 1})
        cls.job = cls.env['hr.cv.parse.job'].create({
            'employee_id': cls.employee.id,
        })

    def _proposal(self, **vals):
        base = {
            'job_id': self.job.id,
            'employee_id': self.employee.id,
            'proposal_type': 'resume_line',
            'name': 'Acme AB',
            'line_type_id': self.line_type.id,
            'date_start': '2019-01-01',
            'date_end': '2022-01-01',
        }
        base.update(vals)
        return self.env['hr.cv.proposal'].create(base)

    def test_nothing_written_before_accept(self):
        self._proposal()
        self.assertFalse(self.employee.resume_line_ids)

    def test_partial_acceptance(self):
        proposals = self.env['hr.cv.proposal']
        for name in ('Ett', 'Två', 'Tre'):
            proposals |= self._proposal(name=name)
        proposals[:2].action_accept()
        self.assertEqual(len(self.employee.resume_line_ids), 2)
        self.assertEqual(
            proposals[2].state, 'pending')

    def test_edit_before_accept_is_what_gets_written(self):
        proposal = self._proposal()
        proposal.write({'name': 'Rättat namn', 'date_start': '2020-03-01'})
        proposal.action_accept()
        line = self.employee.resume_line_ids
        self.assertEqual(line.name, 'Rättat namn')
        self.assertEqual(str(line.date_start), '2020-03-01')

    def test_accept_twice_creates_once(self):
        proposal = self._proposal()
        proposal.action_accept()
        proposal.action_accept()
        self.assertEqual(len(self.employee.resume_line_ids), 1)

    def test_reject_writes_nothing(self):
        proposal = self._proposal()
        proposal.action_reject()
        self.assertFalse(self.employee.resume_line_ids)
        self.assertEqual(proposal.state, 'rejected')

    def test_provenance_recorded(self):
        proposal = self._proposal()
        proposal.action_accept()
        self.assertTrue(self.employee.resume_line_ids.ai_origin)

    def test_manual_entry_not_marked(self):
        line = self.env['hr.resume.line'].create({
            'employee_id': self.employee.id,
            'name': 'Manuell',
            'date_start': '2020-01-01',
        })
        self.assertFalse(line.ai_origin)

    def test_duplicate_detection(self):
        self.env['hr.resume.line'].create({
            'employee_id': self.employee.id,
            'name': 'Acme AB',
            'line_type_id': self.line_type.id,
            'date_start': '2019-06-01',
            'date_end': '2021-06-01',
        })
        self.assertTrue(self.job._is_duplicate_resume_line(
            'Acme AB', '2019-01-01', '2022-01-01'))
        self.assertFalse(self.job._is_duplicate_resume_line(
            'Annat AB', '2019-01-01', '2022-01-01'))

    def test_duplicate_not_pre_selected(self):
        proposal = self._proposal(is_duplicate=True)
        self.assertFalse(proposal._default_for_review())
        self.assertFalse(self.employee.resume_line_ids)

    def test_unclassified_not_pre_selected(self):
        proposal = self._proposal(needs_classification=True)
        self.assertFalse(proposal._default_for_review())

    def test_accept_without_start_date_raises(self):
        proposal = self._proposal(date_start=False)
        with self.assertRaises(UserError):
            proposal.action_accept()

    def test_skill_accept_creates_employee_skill(self):
        skill_type = self.env['hr.skill.type'].create({
            'name': 'Programmering',
            'skill_level_ids': [(0, 0, {'name': 'Avancerad',
                                        'level_progress': 80})],
        })
        skill = self.env['hr.skill'].create({
            'name': 'Python', 'skill_type_id': skill_type.id})
        proposal = self._proposal(
            proposal_type='skill', name='Python', skill_id=skill.id,
            skill_level_id=skill_type.skill_level_ids[0].id,
            date_start=False, date_end=False, line_type_id=False)
        proposal.action_accept()
        self.assertEqual(self.employee.employee_skill_ids.skill_id, skill)

    def test_skill_accept_updates_existing_level(self):
        skill_type = self.env['hr.skill.type'].create({
            'name': 'Programmering',
            'skill_level_ids': [
                (0, 0, {'name': 'Nybörjare', 'level_progress': 10}),
                (0, 0, {'name': 'Expert', 'level_progress': 100}),
            ],
        })
        skill = self.env['hr.skill'].create({
            'name': 'Python', 'skill_type_id': skill_type.id})
        beginner, expert = skill_type.skill_level_ids.sorted(
            key=lambda l: l.level_progress)
        self.env['hr.employee.skill'].create({
            'employee_id': self.employee.id,
            'skill_id': skill.id,
            'skill_level_id': beginner.id,
            'skill_type_id': skill_type.id,
        })
        proposal = self._proposal(
            proposal_type='skill', name='Python', skill_id=skill.id,
            skill_level_id=expert.id, date_start=False, date_end=False,
            line_type_id=False)
        proposal.action_accept()
        self.assertEqual(
            self.employee.employee_skill_ids.skill_level_id, expert)
        self.assertEqual(len(self.employee.employee_skill_ids), 1)


@tagged('post_install', '-at_install')
class TestAiResponseParsing(TransactionCase):

    def test_clean_json(self):
        payload = self.env['hr.cv.parse.job']._parse_json(
            '{"resume_lines": [], "skills": []}')
        self.assertEqual(payload['resume_lines'], [])

    def test_fenced_json(self):
        payload = self.env['hr.cv.parse.job']._parse_json(
            '```json\n{"resume_lines": [], "skills": []}\n```')
        self.assertEqual(payload['skills'], [])

    def test_json_with_prose(self):
        payload = self.env['hr.cv.parse.job']._parse_json(
            'Här är resultatet: {"resume_lines": [], "skills": []} Klart.')
        self.assertEqual(payload['resume_lines'], [])

    def test_no_json_raises(self):
        with self.assertRaises(UserError):
            self.env['hr.cv.parse.job']._parse_json('Ingen data.')

    def test_date_normalisation(self):
        parse = self.env['hr.cv.parse.job']._parse_dates
        self.assertEqual(parse('2019', None), ('2019-01-01', False))
        self.assertEqual(parse('2019-06', '2022-03'),
                         ('2019-06-01', '2022-03-01'))
        self.assertEqual(parse('2019-06-15', None), ('2019-06-15', False))


@tagged('post_install', '-at_install')
class TestRetention(TransactionCase):

    def test_retention_disabled_by_default(self):
        """No period configured means no deletion."""
        self.env['ir.config_parameter'].sudo().set_param(
            'hr_cv_import_ai.retention_days', '0')
        self.assertEqual(
            self.env['hr.cv.parse.job']._cron_purge_old_documents(), 0)
