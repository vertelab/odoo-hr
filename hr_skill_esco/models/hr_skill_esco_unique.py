# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""ESCO codes: unique when present, empty when not.

WHY A CONSTRAINT AND NOT A UNIQUE INDEX: the code is optional. A customer
who does not use ESCO has every skill with an empty code, and a plain
UNIQUE index would reject the second such record. The constraint therefore
only fires when the code is set.

WHY IT MATTERS: an import keyed on the ESCO code is only idempotent if the
code identifies exactly one record. Two skills with the same code means
the import updates one of them and leaves the other as a duplicate — the
kind of error that is found months later in a report.
"""

from odoo import _, api, models
from odoo.exceptions import ValidationError


class HrSkillEscoUnique(models.Model):
    _inherit = 'hr.skill'

    @api.constrains('esco')
    def _check_esco_unique(self):
        for skill in self:
            if not skill.esco:
                continue
            duplicate = self.search([
                ('esco', '=', skill.esco),
                ('id', '!=', skill.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'ESCO-koden %(code)s används redan av färdigheten '
                    '"%(name)s". En kod måste vara unik.',
                    code=skill.esco, name=duplicate.name))


class HrSkillTypeEscoUnique(models.Model):
    _inherit = 'hr.skill.type'

    @api.constrains('esco')
    def _check_esco_unique(self):
        for skill_type in self:
            if not skill_type.esco:
                continue
            duplicate = self.search([
                ('esco', '=', skill_type.esco),
                ('id', '!=', skill_type.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'ESCO-koden %(code)s används redan av typen '
                    '"%(name)s". En kod måste vara unik.',
                    code=skill_type.esco, name=duplicate.name))
