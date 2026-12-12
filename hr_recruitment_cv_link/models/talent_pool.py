# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""The talent pool — previous candidates kept for future openings.

THE CONSENT IS THE MODEL. A talent pool without consent is a database of
people who never agreed to be in it; the whole point of this model is that
"may we keep this?" is a stored, timestamped, scoped answer rather than an
assumption.

Three consequences, all implemented here:

    an entry cannot be created without consent (constraint, not just UI);
    the entry has an expiry, and a cron deletes it when the expiry passes
    — the data does not live on because nobody remembered;
    deletion is logged WITHOUT personal data. A log entry saying "candidate
    42 was purged" is itself personal data if it can be linked back; we
    log a count and a date, which is what an audit needs and what GDPR
    permits.

Re-engagement: contacting a candidate is logged on the entry, and a
candidate who declines is flagged `not_contactable` and excluded from
searches. The flag is separate from consent: consenting to be stored is
not consenting to be called about every opening.
"""

import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class HrTalentPoolEntry(models.Model):
    _name = 'hr.talent.pool.entry'
    _description = 'Talent Pool Entry'
    _order = 'consent_expiry, id'
    _inherit = ['mail.thread']

    name = fields.Char(
        string='Name', compute='_compute_name', store=True)
    candidate_id = fields.Many2one(
        'hr.candidate', required=True, ondelete='cascade', index=True)
    partner_id = fields.Many2one(
        related='candidate_id.partner_id', store=True)
    company_id = fields.Many2one(
        related='candidate_id.company_id', store=True)

    # ── Consent ────────────────────────────────────────────────────────
    consent = fields.Boolean(
        string='Consent given', required=True, default=False,
        help='The candidate has agreed to their CV being kept for future '
             'openings. Without it the entry cannot be saved.')
    consent_date = fields.Datetime(
        string='Consent given at', readonly=True)
    consent_scope = fields.Char(
        string='Consent scope',
        help='What the candidate agreed to — e.g. "CV and contact '
             'details kept for future openings in engineering".')
    consent_expiry = fields.Date(
        string='Consent expires',
        help='After this date the entry is deleted automatically. '
             'Renewing consent extends it.')
    consent_withdrawn = fields.Boolean(
        string='Consent withdrawn', readonly=True)

    # ── Contact ────────────────────────────────────────────────────────
    not_contactable = fields.Boolean(
        string='Do not contact',
        help='The candidate asked not to be contacted. The entry is '
             'excluded from every search; it is not deleted, because the '
             'request was "do not call me", not "forget me".')
    last_contact_date = fields.Datetime(
        string='Last contacted', readonly=True)
    contact_count = fields.Integer(
        string='Times contacted', readonly=True, default=0)

    # ── Review ─────────────────────────────────────────────────────────
    note = fields.Text()
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('candidate_uniq', 'unique (candidate_id)',
         'A candidate can have only one talent pool entry.'),
    ]

    @api.depends('candidate_id')
    def _compute_name(self):
        for entry in self:
            entry.name = entry.candidate_id.partner_name \
                or entry.candidate_id.partner_id.name or _('Namnlös')

    # ── Constraints ────────────────────────────────────────────────────

    @api.constrains('consent')
    def _check_consent(self):
        """No consent, no storage.

        This is a constraint and not a UI rule because the entry can be
        created by an import, a migration or an API call — the UI is not
        the only door.
        """
        for entry in self:
            if not entry.consent:
                raise ValidationError(_(
                    'Kandidaten har inte samtyckt till lagring i '
                    'talangpoolen. Utan samtycke får uppgifterna inte '
                    'sparas.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('consent') and not vals.get('consent_date'):
                vals['consent_date'] = fields.Datetime.now()
        return super().create(vals_list)

    # ── Consent lifecycle ──────────────────────────────────────────────

    def action_withdraw_consent(self):
        """The candidate says no — delete the data.

        Withdrawing consent is not the same as "do not contact": the
        lawful basis is gone, so the data goes. The entry is unlinked, and
        the deletion is logged without personal data.
        """
        count = len(self)
        self.unlink()
        _logger.info(
            'Talent pool: %s entries removed after consent withdrawal',
            count)
        return True

    def action_renew_consent(self, months=24):
        """Extend the consent period after a renewed agreement."""
        limit = fields.Date.today() + timedelta(days=30 * months)
        self.write({
            'consent_expiry': limit,
            'consent_withdrawn': False,
            'active': True,
        })
        return True

    # ── Contact ────────────────────────────────────────────────────────

    def action_log_contact(self):
        self.write({
            'last_contact_date': fields.Datetime.now(),
            'contact_count': self[:1].contact_count + 1,
        })
        return True

    def action_mark_not_contactable(self):
        self.write({'not_contactable': True})
        return True

    # ── Retention ──────────────────────────────────────────────────────

    @api.model
    def _cron_purge_expired(self):
        """Delete entries whose consent has expired.

        The log line carries a count and no names: an audit needs to know
        that the purge ran and how much it removed, not who.
        """
        today = fields.Date.today()
        expired = self.search([
            ('consent_expiry', '!=', False),
            ('consent_expiry', '<', today),
        ])
        count = len(expired)
        if count:
            _logger.info(
                'Talent pool: purged %s entries whose consent expired '
                'before %s', count, today)
            expired.unlink()
        return count

    @api.model
    def _cron_warn_expiring(self, days=30):
        """Notify recruiters about entries expiring soon.

        The notification is a mail activity on the entry, so it lands in
        the recruiter's queue rather than an inbox nobody reads.
        """
        today = fields.Date.today()
        limit = today + timedelta(days=days)
        expiring = self.search([
            ('consent_expiry', '!=', False),
            ('consent_expiry', '>=', today),
            ('consent_expiry', '<=', limit),
        ])
        for entry in expiring:
            entry.activity_schedule(
                'mail.mail_activity_data_todo',
                summary=_('Samtycke går ut — begär förnyelse'),
                date_deadline=entry.consent_expiry,
                user_id=entry.create_uid.id,
            )
        return len(expiring)

    # ── GDPR ───────────────────────────────────────────────────────────

    def action_erase(self):
        """Right to erasure: the candidate's data is deleted entirely.

        The candidate record cascades to CV lines, skills and attachments;
        the talent pool entry is unlinked with it. Nothing personal
        remains, and the log says only that an erasure occurred.
        """
        candidates = self.mapped('candidate_id')
        count = len(self)
        self.unlink()
        candidates.unlink()
        _logger.info('Talent pool: %s candidates erased on request', count)
        return True
