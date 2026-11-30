# -*- coding: utf-8 -*-
##############################################################################
#
#    Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################

"""Seed the restaurant trade roles.

Done in Python rather than in data XML because the roles may already exist:
the law_acknowledgement migration created them without an xmlid, so a
<record> would try to insert a duplicate and hit the unique constraint on
code. Matching on code is what makes the seeding idempotent.

A <function> element would have been the other option, but Odoo's import
schema (import_xml.rng) does not allow it inside <odoo> — only record,
menuitem, template, data and a few others.
"""

import logging

_logger = logging.getLogger(__name__)

TRADE_ROLES = [
    {
        "code": "serving_manager",
        "name": "Serveringsansvarig",
        "sequence": 20,
        "description": (
            "Alkohollag 8 kap. 18 §: fyllt 20 år, närvarande hela "
            "serveringstiden, anmäld till kommunen. Kunskapsprov enligt "
            "8 kap. 12 § och alkoholförordningen 15 §. Den enda grupp lagen "
            "kräver ett formellt prov av."
        ),
    },
    {
        "code": "order",
        "name": "Ordningsansvarig",
        "sequence": 30,
        "description": (
            "Alkohollag 3 kap. 5, 7 och 8 §§ samt 8 kap. 20 §: ordning och "
            "nykterhet, 18-årsgräns vid servering, förvissa sig om åldern, "
            "måttfullhet. Ordningslag 3 kap. 18 § om intag och förvaring."
        ),
    },
    {
        "code": "own_control",
        "name": "Egenkontrollansvarig",
        "sequence": 40,
        "description": (
            "EG 852/2004 art. 5 och livsmedelslag 19 § 4: skriva, följa och "
            "revidera egenkontrollprogrammet. Livsmedelslag 30 a § ger "
            "sanktionsavgift 1 000-100 000 kr vid brister i journalföring, "
            "med strikt ansvar enligt 30 b §."
        ),
    },
    {
        "code": "fire",
        "name": "Brandskyddsansvarig",
        "sequence": 50,
        "description": (
            "LSO 2 kap. 2 §: skälig omfattning av släckutrustning och "
            "förebyggande arbete (SBA). LSO 3 kap. 4 §: imkanaler i "
            "restauranger sotas av kommunen. Alkohollag 8 kap. 16 § kräver "
            "brandsäker lokal för serveringstillstånd."
        ),
    },
]


def post_init_hook(env):
    role_model = env["document.ack.role"]
    created = updated = 0
    for role in TRADE_ROLES:
        existing = role_model.search([("code", "=", role["code"])], limit=1)
        if existing:
            existing.write(role)
            updated += 1
        else:
            role_model.create(role)
            created += 1
    _logger.info(
        "hr_certificate_restaurant: %s trade roles created, %s updated",
        created, updated)
