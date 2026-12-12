# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""The offer to transfer CV data, shown when an applicant is hired.

WHY AN OFFER AND NOT AN AUTOMATIC COPY: the transfer is personal data
moving from a recruitment process into an employment record. A recruiter
who is hiring an internal candidate, or a candidate whose CV is stale,
should be able to say no. The spec says "offered", and an offer that
cannot be declined is not an offer.

WHERE THE OFFER APPEARS: as a notification after the hire, with a button.
A modal during the hire flow would block it — the hire creates the
employee in the same action, and a wizard in between makes a failed hire
look like a failed transfer.
"""

from odoo import _, models


class HrApplicant(models.Model):
    _inherit = 'hr.applicant'

    def action_offer_cv_transfer(self):
        """Show the offer for this applicant's candidate, if there is one.

        Returns a client action (notification) with an action button. When
        the candidate has no CV data and no parseable attachment there is
        nothing to offer and we say nothing — a notification saying "no
        data" after every hire is noise.
        """
        self.ensure_one()
        candidate = self.candidate_id
        if not candidate:
            return False

        if candidate.cv_structured:
            return self._cv_transfer_notification(
                _('CV-data finns'),
                _('Kandidaten har CV-data. Överför den till den anställda?'),
                candidate)
        if candidate._has_cv_attachment():
            return self._cv_transfer_notification(
                _('CV-bilaga finns'),
                _('Kandidaten har en CV-bilaga. Tolka den och överför '
                  'resultatet?'),
                candidate, needs_parse=True)
        return False

    def _cv_transfer_notification(self, title, message, candidate,
                                  needs_parse=False):
        action = self.env.ref(
            'hr_recruitment_cv_link.action_transfer_cv_wizard').id
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': title,
                'message': message,
                'type': 'info',
                'sticky': True,
                'next': {
                    'type': 'ir.actions.act_window',
                    'name': _('Överför CV'),
                    'res_model': 'hr.cv.transfer.wizard',
                    'view_mode': 'form',
                    'target': 'new',
                    'context': {
                        'default_candidate_id': candidate.id,
                        'default_needs_parse': needs_parse,
                    },
                },
            },
        }

    def create_employee_from_applicant(self):
        """Hire, then offer the transfer.

        The offer is returned INSTEAD of the employee window only when
        there is something to transfer — otherwise the standard flow (open
        the new employee) continues unchanged.
        """
        action = super().create_employee_from_applicant()
        offer = self.action_offer_cv_transfer()
        if not offer:
            return action
        # Keep the employee window as the final destination: the wizard
        # closes back to it.
        offer['params']['next']['params']['next'] = action
        return offer
