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

{
    'name': 'HR: Certificates — Construction',
    'version': '1.0',
    # Version ledger: 18.0 = Odoo version. 1 = Major. Non regressionable code.
    # 0 = Minor. 1 = Bug fixes
    'summary': 'Site safety roles and certificates for a building contractor.',
    'category': 'Human Resources',
    'description': '''
HR: Certificates — Construction
===============================

    The certifications a building contractor has to hold, on top of
    hr_skills_certificate.

    Industry bridge: a restaurant needs food hygiene; a building site needs
    someone who is legally allowed to coordinate it. The difference is that
    the construction roles are not courses you take for your own sake — they
    are appointments the client is legally required to verify.

    Included:

        Bas-P                       AFS 2023:3 2 kap. 9 §, planering
        Bas-U                       AFS 2023:3 2 kap. 9 §, utförande
        Skyddsombud                 AML 6 kap. 2 §
        Heta arbeten                Lag (2010:1011)
        Fallskydd                   AFS 2023:13 60-69 §
        ID06                        Branschkrav, utstationering

    Bas-P and Bas-U are separate certifications, not one. They answer
    different questions: Bas-P is responsible for the risks being designed
    out before the job starts, Bas-U for them being managed while it runs.
    One person may hold both, but the client has to be able to verify each
    appointment separately — AFS 2023:3 2 kap. 11 § says so explicitly.

    Fallskydd is its own certification because it carries its own sanction:
    AFS 2023:13 70 § fines 40 000-400 000 kr when work at 2 metres or more
    is done without fall protection. At 50 employees that is 75 300 kr. The
    person who signed off on the protection is worth being able to name.

    Features:

        - One skill type for construction certifications
        - Six certifications seeded
        - Expiry tracked through Odoo's expiration_status
    ''',
    'author': 'Vertel Sverige AB',
    'website': 'https://vertel.se/apps/odoo-hr/hr_certificate_construction',
    'license': 'AGPL-3',
    'contributor': '',
    'maintainer': 'Vertel Sverige AB',
    'repository': 'https://github.com/vertelab/odoo-hr',
    'depends': [
        'hr_skills_certificate',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/skill_data.xml',
    ],
    'application': False,
    'installable': True,
    'auto_install': False,
}
