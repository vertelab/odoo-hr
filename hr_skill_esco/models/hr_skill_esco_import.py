# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""ESCO import — the EU taxonomy into hr.skill.type and hr.skill.

WHAT ESCO IS: the European Skills, Competences, Qualifications and
Occupations taxonomy. It is published as downloadable CSV (and via an API)
with a stable URI per concept — "http://data.europa.eu/esco/skill/ccd0a1d9"
is Python, regardless of language. The URI is the key; the label is a
translation.

THREE PROPERTIES THIS IMPORT MUST HAVE, and why each is written the way it
is:

    IDEMPOTENT — keyed on the ESCO code, so a second run updates rather
    than duplicates. Without this, an annual refresh doubles the
    catalogue.

    TRANSACTIONAL — the whole import runs in one savepoint. A file that
    fails halfway through must leave the catalogue exactly as it was; a
    half-imported taxonomy is worse than none, because nobody can tell
    which half is missing.

    OPT-IN — nothing is imported unless an administrator runs it. ESCO is
    a customer requirement for some customers; filling every database
    with 13 000 skills would make the skill dropdown unusable for
    everyone else.

The import does not delete. A skill that disappeared from ESCO may still
be in use on an employee's CV, and deleting it would silently remove
competence data. Removal is a separate, deliberate decision.
"""

import base64
import csv
import io
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# Column names in the ESCO CSV export. ESCO ships several files; the
# skills file (skills_sv.csv / skills_en.csv) has these headers. The import
# accepts a missing `preferredLabel` column by falling back to the URI's
# last segment, so a slightly different export does not fail outright.
CONCEPT_URI_COLUMNS = ('conceptUri', 'concept_uri', 'uri')
LABEL_COLUMNS = ('preferredLabel', 'preferred_label', 'label')
DESCRIPTION_COLUMNS = ('description', 'definition')


class HrSkillEscoImport(models.Model):
    _name = 'hr.skill.esco.import'
    _description = 'ESCO Taxonomy Import'
    _order = 'create_date desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('done', 'Done'),
        ('failed', 'Failed'),
    ], default='draft', required=True, readonly=True)

    data_file = fields.Binary(
        string='ESCO CSV', attachment=True,
        help='The ESCO skills CSV (skills_sv.csv or skills_en.csv). '
             'One row per concept.')
    filename = fields.Char()

    esco_version = fields.Char(
        string='ESCO version',
        help='Version of the taxonomy, e.g. "v1.1.1". Recorded so a later '
             'update can be identified.')
    skill_type_id = fields.Many2one(
        'hr.skill.type', string='Import into type',
        help='All imported skills are placed in this skill type. ESCO '
             'does not ship skill TYPES, only skills — the grouping is a '
             'customer decision.')

    created_count = fields.Integer(readonly=True)
    updated_count = fields.Integer(readonly=True)
    skipped_count = fields.Integer(readonly=True)
    error_message = fields.Text(readonly=True)

    @api.depends('esco_version', 'filename')
    def _compute_name(self):
        for record in self:
            record.name = 'ESCO %s — %s' % (
                record.esco_version or _('okänd version'),
                record.filename or _('ingen fil'))

    # ── The import ─────────────────────────────────────────────────────

    def action_import(self):
        """Import the file, or fail without touching the catalogue.

        `self.env.cr.savepoint()` is what makes it transactional: on any
        exception the savepoint is rolled back and the catalogue is
        untouched. The job record's own state is written OUTSIDE the
        savepoint, so the failure is visible.
        """
        self.ensure_one()
        if not self.data_file:
            raise UserError(_('Ingen fil vald.'))
        if not self.skill_type_id:
            raise UserError(_('Välj vilken färdighetstyp importen ska '
                              'läggas i.'))

        created = updated = skipped = 0
        try:
            with self.env.cr.savepoint():
                rows = self._read_rows()
                for row in rows:
                    result = self._import_row(row)
                    if result == 'created':
                        created += 1
                    elif result == 'updated':
                        updated += 1
                    else:
                        skipped += 1
                if not created and not updated and not skipped:
                    raise UserError(_(
                        'Filen innehöll inga rader som kunde tolkas. '
                        'Kontrollera att det är ESCO:s CSV-export.'))
        except Exception as error:  # noqa: BLE001
            self.write({
                'state': 'failed',
                'error_message': str(error),
            })
            _logger.warning('ESCO import failed: %s', error)
            raise

        self.write({
            'state': 'done',
            'created_count': created,
            'updated_count': updated,
            'skipped_count': skipped,
            'error_message': False,
        })
        _logger.info(
            'ESCO import %s: %s created, %s updated, %s skipped',
            self.esco_version, created, updated, skipped)
        return True

    def _read_rows(self):
        """Decode the CSV and yield dicts.

        ESCO ships UTF-8 with a BOM. `utf-8-sig` strips it — without that,
        the first column name is "\\ufeffconceptUri" and the import finds
        no URI column at all.
        """
        raw = base64.b64decode(self.data_file)
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('latin-1')
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(io.StringIO(text), dialect=dialect)
        return list(reader)

    @staticmethod
    def _pick(row, candidates):
        for key in candidates:
            if key in row and row[key]:
                return row[key]
        return None

    def _import_row(self, row):
        code = self._pick(row, CONCEPT_URI_COLUMNS)
        label = self._pick(row, LABEL_COLUMNS)
        if not code:
            return 'skipped'
        code = code.strip()
        if not label:
            # Fall back to the URI's last segment — ugly but stable, and
            # better than skipping a concept that exists.
            label = code.rstrip('/').rsplit('/', 1)[-1]
        label = label.strip()[:255]
        description = (self._pick(row, DESCRIPTION_COLUMNS) or '').strip()

        Skill = self.env['hr.skill']
        existing = Skill.search([('esco', '=', code)], limit=1)
        if existing:
            # Update the label and type, keep the record — an employee may
            # already have this skill on their CV, and recreating it would
            # break that link.
            values = {'name': label}
            if not existing.skill_type_id:
                values['skill_type_id'] = self.skill_type_id.id
            existing.write(values)
            return 'updated'

        # A skill with the same NAME but no ESCO code is a manual entry
        # the customer made before opting in. We attach the code to it
        # rather than creating a duplicate — that is the whole point of
        # the "lookup" step in the spec.
        same_name = Skill.search([
            ('name', '=', label),
            ('esco', '=', False),
        ], limit=1)
        if same_name:
            same_name.write({'esco': code})
            return 'updated'

        Skill.create({
            'name': label,
            'esco': code,
            'skill_type_id': self.skill_type_id.id,
        })
        return 'created'

    # ── Lookup ─────────────────────────────────────────────────────────

    def action_open_imports(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('ESCO-importer'),
            'res_model': 'hr.skill.esco.import',
            'view_mode': 'list,form',
        }


class HrSkillEscoLookup(models.TransientModel):
    """Attach an ESCO code to an existing skill by searching the import.

    A customer who has imported ESCO still has manual skills ("Python
    (2019)") that should point at the taxonomy. This wizard is the bridge:
    search the imported codes, pick one, set it on the skill.
    """

    _name = 'hr.skill.esco.lookup'
    _description = 'Attach ESCO code to a skill'

    skill_id = fields.Many2one(
        'hr.skill', string='Skill', required=True, ondelete='cascade')
    query = fields.Char(string='Search', help='Name or ESCO code.')
    candidate_skill_id = fields.Many2one(
        'hr.skill', string='ESCO concept',
        domain="[('esco', '!=', False)]")

    def action_attach(self):
        self.ensure_one()
        if not self.candidate_skill_id:
            raise UserError(_('Välj ett ESCO-begrepp.'))
        code = self.candidate_skill_id.esco
        duplicate = self.env['hr.skill'].search([
            ('esco', '=', code),
            ('id', '!=', self.skill_id.id),
        ], limit=1)
        if duplicate:
            raise UserError(_(
                'Koden %(code)s sitter redan på "%(name)s".',
                code=code, name=duplicate.name))
        self.skill_id.write({'esco': code})
        return {'type': 'ir.actions.act_window_close'}
