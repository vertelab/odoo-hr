# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

CSV_HEADER = 'conceptUri,preferredLabel,description\n'
CSV_ROWS = (
    'http://data.europa.eu/esco/skill/ccd0a1d9,Python,'
    'Programmeringsspråket Python\n'
    'http://data.europa.eu/esco/skill/aaaa1111,SQL,'
    'Frågespråk för databaser\n'
)


@tagged('post_install', '-at_install')
class TestEscoUnique(TransactionCase):

    def test_duplicate_code_rejected(self):
        skill_type = self.env['hr.skill.type'].create({'name': 'Typ'})
        self.env['hr.skill'].create({
            'name': 'Python', 'skill_type_id': skill_type.id,
            'esco': 'http://data.europa.eu/esco/skill/ccd0a1d9',
        })
        with self.assertRaises(ValidationError):
            self.env['hr.skill'].create({
                'name': 'Python 2', 'skill_type_id': skill_type.id,
                'esco': 'http://data.europa.eu/esco/skill/ccd0a1d9',
            })

    def test_empty_code_allowed(self):
        """Two skills without a code must both save — ESCO is opt-in."""
        skill_type = self.env['hr.skill.type'].create({'name': 'Typ'})
        self.env['hr.skill'].create({
            'name': 'A', 'skill_type_id': skill_type.id})
        self.env['hr.skill'].create({
            'name': 'B', 'skill_type_id': skill_type.id})
        self.assertEqual(
            self.env['hr.skill'].search_count([
                ('skill_type_id', '=', skill_type.id)]), 2)

    def test_skill_type_code_unique(self):
        self.env['hr.skill.type'].create({
            'name': 'T1', 'esco': 'http://data.europa.eu/esco/skill/x'})
        with self.assertRaises(ValidationError):
            self.env['hr.skill.type'].create({
                'name': 'T2', 'esco': 'http://data.europa.eu/esco/skill/x'})


@tagged('post_install', '-at_install')
class TestEscoImport(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.skill_type = cls.env['hr.skill.type'].create({
            'name': 'ESCO skills'})

    def _import(self, csv_text, version='v1.1.1'):
        return self.env['hr.skill.esco.import'].create({
            'data_file': base64.b64encode(csv_text.encode('utf-8')),
            'filename': 'skills_sv.csv',
            'esco_version': version,
            'skill_type_id': self.skill_type.id,
        })

    def test_import_creates_skills(self):
        record = self._import(CSV_HEADER + CSV_ROWS)
        record.action_import()
        self.assertEqual(record.state, 'done')
        self.assertEqual(record.created_count, 2)
        python = self.env['hr.skill'].search([
            ('esco', '=', 'http://data.europa.eu/esco/skill/ccd0a1d9')])
        self.assertEqual(python.name, 'Python')
        self.assertEqual(python.skill_type_id, self.skill_type)

    def test_import_with_bom(self):
        """ESCO ships UTF-8 with a BOM — without utf-8-sig the first
        column name is unreadable and nothing imports."""
        record = self._import('\ufeff' + CSV_HEADER + CSV_ROWS)
        record.action_import()
        self.assertEqual(record.created_count, 2)

    def test_import_is_idempotent(self):
        self._import(CSV_HEADER + CSV_ROWS).action_import()
        second = self._import(CSV_HEADER + CSV_ROWS, version='v1.1.2')
        second.action_import()
        self.assertEqual(second.created_count, 0)
        self.assertEqual(second.updated_count, 2)
        self.assertEqual(self.env['hr.skill'].search_count([
            ('esco', '!=', False)]), 2)

    def test_update_preserves_code(self):
        self._import(CSV_HEADER + CSV_ROWS).action_import()
        changed = CSV_HEADER + (
            'http://data.europa.eu/esco/skill/ccd0a1d9,Python 3,'
            'Uppdaterad beskrivning\n')
        self._import(changed, version='v1.2.0').action_import()
        skill = self.env['hr.skill'].search([
            ('esco', '=', 'http://data.europa.eu/esco/skill/ccd0a1d9')])
        self.assertEqual(skill.name, 'Python 3')

    def test_existing_manual_skill_gets_code(self):
        """A skill the customer created by hand is attached to the ESCO
        concept rather than duplicated."""
        manual = self.env['hr.skill'].create({
            'name': 'Python', 'skill_type_id': self.skill_type.id})
        record = self._import(CSV_HEADER + CSV_ROWS)
        record.action_import()
        self.assertEqual(record.created_count, 1)
        self.assertEqual(record.updated_count, 1)
        self.assertEqual(
            manual.esco, 'http://data.europa.eu/esco/skill/ccd0a1d9')

    def test_failure_leaves_catalogue_untouched(self):
        """A file that fails halfway must not leave partial data."""
        record = self._import(CSV_HEADER + CSV_ROWS)
        original = type(record)._import_row

        calls = {'n': 0}

        def failing_import_row(self, row):
            calls['n'] += 1
            if calls['n'] == 2:
                raise ValueError('boom')
            return original(self, row)

        type(record)._import_row = failing_import_row
        try:
            with self.assertRaises(ValueError):
                record.action_import()
        finally:
            type(record)._import_row = original

        self.assertEqual(record.state, 'failed')
        self.assertEqual(self.env['hr.skill'].search_count([
            ('esco', '!=', False)]), 0)

    def test_version_recorded(self):
        record = self._import(CSV_HEADER + CSV_ROWS, version='v1.1.1')
        record.action_import()
        self.assertEqual(record.esco_version, 'v1.1.1')

    def test_import_never_deletes(self):
        """A skill removed from ESCO may still be on a CV."""
        self.env['hr.skill'].create({
            'name': 'Gammal', 'skill_type_id': self.skill_type.id,
            'esco': 'http://data.europa.eu/esco/skill/old'})
        self._import(CSV_HEADER + CSV_ROWS).action_import()
        self.assertTrue(self.env['hr.skill'].search([
            ('esco', '=', 'http://data.europa.eu/esco/skill/old')]))
