"""A day's lunch vote.

Votes used to live directly on the restaurant and were deleted every morning
by `clear_all()`. That made three things impossible: asking what we voted for
last Tuesday, weighing a vote by when it was cast, and keeping a record of
something that is, after all, an opinion about a colleague's lunch.

A session is the day. It owns the votes, it knows whether it is still open,
and it names the winner when it closes. Nothing is deleted — a new day is a
new session.
"""

from odoo import api, fields, models, _

# A vote is one per person, restaurant and day. The constraint lives on the
# session, not on the restaurant: without a day there is nothing to be unique
# against.
VOTE_UNIQUE = ("vote_unique", "UNIQUE(session_id, parent_id, vote_user)",
               "You have already voted for this restaurant today.")


class LunchVoteSession(models.Model):
    _name = "lunch.vote.session"
    _description = "A day's lunch vote"
    _order = "date desc, id desc"

    date = fields.Date(
        string="Date",
        required=True,
        default=fields.Date.context_today,
        index=True,
        help="The day this vote belongs to. One session per day.",
    )
    state = fields.Selection(
        selection=[("open", "Open"), ("closed", "Closed")],
        string="State",
        default="open",
        required=True,
        index=True,
        help="Open accepts votes. Closed is a finished day with a winner.",
    )
    line_ids = fields.One2many(
        comodel_name="lunch.choice.line",
        inverse_name="session_id",
        string="Votes",
    )
    # The winner is written once, at closing. It is not a compute: the votes
    # of a closed day must not change the answer afterwards.
    winner_id = fields.Many2one(
        comodel_name="lunch.choice",
        string="Winner",
        ondelete="set null",
    )
    closed_at = fields.Datetime(string="Closed at")

    vote_count = fields.Integer(
        string="Votes", compute="_compute_vote_count", store=True)
    restaurant_count = fields.Integer(
        string="Restaurants", compute="_compute_vote_count", store=True)

    _sql_constraints = [
        ("date_unique", "UNIQUE(date)",
         "A vote session already exists for this date."),
    ]

    @api.depends("line_ids", "line_ids.parent_id")
    def _compute_vote_count(self):
        for session in self:
            session.vote_count = len(session.line_ids)
            session.restaurant_count = len(session.line_ids.parent_id)

    # ------------------------------------------------------------------
    # Creating and finding the day
    # ------------------------------------------------------------------
    @api.model
    def _today_session(self):
        """Today's session, created on demand.

        Created here rather than by a cron: a cron that missed the morning
        must not stop anyone from voting. The unique constraint on `date`
        makes a race harmless — the loser of the insert simply reads the
        winner's row.
        """
        today = fields.Date.context_today(self)
        session = self.search([("date", "=", today)], limit=1)
        if not session:
            try:
                with self.env.cr.savepoint():
                    session = self.create({"date": today})
            except Exception:
                # Another request created it between our search and insert.
                session = self.search([("date", "=", today)], limit=1)
        return session

    # ------------------------------------------------------------------
    # Closing
    # ------------------------------------------------------------------
    def action_close(self):
        """Finish the day: name the winner and stop accepting votes.

        The winner is computed from this session's own lines. Tie-break is
        most votes, then the lowest id — without it the winner depended on
        database order, which is not stable.

        Idempotent: closing a closed session changes nothing.
        """
        for session in self:
            if session.state == "closed":
                continue

            voted = session.line_ids.parent_id
            winner = None
            if voted:
                winner = max(
                    voted,
                    key=lambda r: (
                        len(session.line_ids.filtered(lambda l: l.parent_id == r)),
                        -r.id,
                    ),
                )

            session.write({
                "state": "closed",
                "closed_at": fields.Datetime.now(),
                "winner_id": winner.id if winner else False,
            })

            if winner:
                self.env["lunch.choice.winner.history"].create({
                    "date": session.date,
                    "winner_id": winner.id,
                    "session_id": session.id,
                })

    def action_reopen(self):
        """Reopen a day. Deliberate, and only for correcting a mistake."""
        for session in self:
            if session.state == "open":
                continue
            session.write({"state": "open", "closed_at": False, "winner_id": False})
            # The history row was written at closing; it is no longer true.
            self.env["lunch.choice.winner.history"].search(
                [("session_id", "=", session.id)]
            ).unlink()

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------
    @api.model
    def _today(self):
        """Today's session or an empty recordset. Never creates."""
        return self.search(
            [("date", "=", fields.Date.context_today(self))], limit=1)
