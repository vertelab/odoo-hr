from odoo import api, models, fields, _
import json
import logging
import random
import urllib.request
from urllib.parse import urlparse
from odoo.exceptions import UserError

from .lunch_geo import haversine
from .res_config_settings import NOMINATIM_USER_AGENT

_logger = logging.getLogger(__name__)

class lunchChoiceWinnerHistory(models.Model):
    _name = "lunch.choice.winner.history"
    _description = "History of winners"
    _order = "date desc"

    # Same fix as lunch.choice.line.vote_date: a default, not a compute.
    date = fields.Date(default=fields.Date.context_today, store=True)
    winner_id = fields.Many2one(comodel_name="lunch.choice", string="Winner", required=True, ondelete="cascade")
    # Which day's vote this win came from. Set when the session closes; empty
    # for rows written before sessions existed.
    session_id = fields.Many2one(
        comodel_name="lunch.vote.session",
        string="Vote session",
        ondelete="set null",
        index=True,
    )
    vote_count = fields.Integer(
        string="Votes", related="session_id.vote_count", store=False)
    winner_restaurant = fields.Char(string="Name of restaurant", related="winner_id.rest_name")
    winner_url = fields.Char(string="Url to menu", related="winner_id.link_to_menu")
    winner_address = fields.Char(string="Address", related="winner_id.rest_address")
    winner_highscore = fields.Integer(string="Amounts of wins", related="winner_id.highscore")
    winner_tags = fields.Many2many(comodel_name='lunch.tag', string='Tags', related="winner_id.tag_ids")



class LunchChoiceLine(models.Model):
    _name = "lunch.choice.line"
    _description = "Votes on a lunch choice"

    parent_id = fields.Many2one("lunch.choice", string="Lunch field", required=True, ondelete="cascade")
    vote_user = fields.Many2one("res.users", string="Votes", required=True, ondelete="cascade")
    # The day the vote belongs to. This is what makes history possible: the
    # votes are no longer deleted every morning, they stay in their session.
    session_id = fields.Many2one(
        comodel_name="lunch.vote.session",
        string="Vote session",
        required=True,
        ondelete="cascade",
        index=True,
    )
    # A default is set once; a compute is re-evaluated. The old compute used
    # now() and was recomputed whenever parent_id or vote_user changed, which
    # moved an old vote to today. The vote date must stay where it was cast.
    vote_date = fields.Datetime(default=fields.Datetime.now, store=True)
    # The day the vote belongs to, as a plain Date. Read from the session, not
    # from vote_date: a vote cast at 23:59 belongs to the day's session, and
    # the session's date is the one the unique constraint uses. Stored so the
    # pivot can group on it — a Many2one cannot be a pivot column as a date.
    vote_day = fields.Date(
        string="Day",
        related="session_id.date",
        store=True,
        index=True,
    )

    # One vote per user per restaurant PER DAY, guaranteed by the database.
    # The constraint used to be (parent_id, vote_user) — one vote per
    # restaurant forever, which only worked because the rows were deleted
    # every morning. With sessions that deletion is gone, so the day has to
    # be part of the key.
    _sql_constraints = [
        ('vote_unique',
            'UNIQUE(session_id, parent_id, vote_user)',
            "You have already voted for this restaurant today."),
    ]

class LunchChoice(models.Model):
    _name = "lunch.choice"
    _description = "Lets you vote for restaurants"
    # Chatter: a restaurant's history (why it won, who suggested it, what was
    # said about it) had nowhere to live. mail.thread gives it a log without
    # adding a field that only this module would read. mail.activity.mixin
    # adds "schedule an activity", which is what turns "we should try this
    # one" into something that actually happens.
    _inherit = ["mail.thread", "mail.activity.mixin"]

    rest_name = fields.Char(string="Name of restaurant", tracking=True)
    link_to_menu = fields.Char(string="Url to menu")
    show_vote_button = fields.Boolean(compute="_compute_show_vote_button")
    show_clear_button = fields.Boolean(compute="_compute_show_clear_button")
    voter_amount = fields.Integer(compute="_compute_voter_amount", store=True)
    show_menu_button = fields.Boolean(compute="_compute_show_menu_button")
    # The Odoo 14 default was a non-breaking space, which made an address-less
    # restaurant look like it had an address. Empty must be empty.
    rest_address = fields.Char(string="Address")
    line_ids = fields.One2many(comodel_name="lunch.choice.line", inverse_name="parent_id")
    winner_ids = fields.One2many(comodel_name="lunch.choice.winner.history", inverse_name="winner_id")
    # Derived from the history, not accumulated. The old code did
    # `highscore += 1` on a readonly field, so deleting a history row left the
    # count wrong. The number of wins IS the number of history rows.
    highscore = fields.Integer(string="Amounts of wins", compute="_compute_highscore", store=True)
    # View state, not data. Was a stored flag that a cron had to reset every
    # morning; if the cron did not run, yesterday's flag stayed.
    daily_rest = fields.Boolean(string="Daily restaurant", compute="_compute_daily_rest")
    color = fields.Integer(compute="_compute_color", string="Color")
    tag_ids = fields.Many2many(comodel_name='lunch.tag', string='Tags')
    daily_winner_rest = fields.Boolean(string="Daily Winner", compute="_compute_daily_winner_rest", search="_search_daily_winner_rest")
    show_take_away_button = fields.Boolean(compute="_compute_show_take_away_button")

    # Ratings. Our own rating is aggregated from the visits and stored, so it
    # can be sorted and filtered in the list view. The external rating is a
    # separate, labelled field: if a borrowed rating and our own shared a
    # field, a dead API agreement would empty the list of value.
    visit_ids = fields.One2many(
        comodel_name="lunch.visit",
        inverse_name="restaurant_id",
        string="Visits",
    )
    our_rating_avg = fields.Float(
        string="Our rating",
        compute="_compute_ratings",
        store=True,
        aggregator="avg",
    )
    our_rating_count = fields.Integer(
        string="Number of ratings",
        compute="_compute_ratings",
        store=True,
    )
    our_visit_count = fields.Integer(
        string="Number of visits",
        compute="_compute_visits",
        store=True,
    )
    ext_rating = fields.Float(string="External rating")
    ext_rating_count = fields.Integer(string="External rating count")
    ext_source = fields.Selection(
        selection=[('manual', 'Manual'), ('google', 'Google')],
        string="External source",
    )
    ext_fetched_at = fields.Datetime(string="External rating fetched at")
    # Price level is ordered, so it can be sorted; a tag cannot. It is a field
    # on the restaurant, not a third tag type in practice.
    price_level = fields.Selection(
        selection=[('1', '1'), ('2', '2'), ('3', '3'), ('4', '4')],
        string="Price level",
    )

    # The restaurant's own position. Filled by address enrichment or by hand;
    # this module only reads it.
    geo_lat = fields.Float(string="Latitude", digits=(10, 7))
    geo_lon = fields.Float(string="Longitude", digits=(10, 7))
    # Stored so the list can be sorted by distance. 0 means "unknown", not
    # "at the office" — see _compute_distance.
    dist_m = fields.Integer(string="Distance (m)", compute="_compute_distance", store=True)
    # Not stored. OSRM's demo server is not a production API; a stored walking
    # distance would silently go stale. Computed per read, falls back to
    # dist_m when OSRM does not answer.
    dist_walk_m = fields.Integer(string="Walking distance (m)", compute="_compute_walk")
    # Menu link health, written by check_menus() in lunch_menu_health.py.
    # Empty means "never checked", which is not the same as "dead": a new
    # restaurant has not been measured yet.
    link_status = fields.Selection(
        selection=[('ok', 'OK'), ('weak', 'Weak'), ('dead', 'Dead')],
        string="Menu link status",
    )
    link_checked_at = fields.Datetime(string="Menu link checked at")

    _sql_constraints = [
        ('rest_name_unique',
            'UNIQUE(rest_name)',
            "Restaurant name already exists!"),
    ]

    def clear_self_vote(self):
        """Withdraw your own vote for this restaurant, today only.

        Undoing your own vote on the day is reasonable and deletes nothing
        anyone else can see. Yesterday's votes are history and stay where
        they are — that is what the session is for.
        """
        session = self.env["lunch.vote.session"]._today()
        if not session:
            return
        self.line_ids.filtered(
            lambda line: line.vote_user == self.env.user and line.session_id == session
        ).unlink()


    def valid_url(self) -> bool:
        url_string = str(self.link_to_menu).strip()
        if not url_string:
            self.link_to_menu = ""
            return False
        if url_string.lower() == "false":
            self.link_to_menu = ""
        elif not url_string.startswith("http://") and not url_string.startswith("https://"):
            self.link_to_menu = "https://" + url_string
        # Odoo 14 used the `validators` pip package here. It is not a dependency
        # of Odoo 18, and a URL check is not worth a package. The standard
        # library is enough, and the check is stricter: a menu URL must be
        # http(s) to be a menu URL.
        parsed = urlparse(url_string)
        return bool(parsed.scheme in ("http", "https") and parsed.netloc)


    def open_url(self):
        logging.warning("Opening url")
        for record in self:
            if record.valid_url():
                return {
                    "type": "ir.actions.act_url", 
                    "url": record.link_to_menu,
                    "target": "new"
                }
        return "Invalid URL"
            

    # Depended on itself before: @api.depends('link_to_menu', 'show_menu_button').
    # A field cannot be its own input; the value was unpredictable.
    @api.depends('link_to_menu')
    def _compute_show_menu_button(self):
        for record in self:
            record.show_menu_button = record.valid_url()

      
    @api.depends('line_ids')
    def _compute_voter_amount(self):
        """Votes in today's session only.

        With sessions there is a history of votes, and the number that matters
        on the kanban card is today's. Counting every vote ever cast would
        make yesterday's winner look unbeatable.
        """
        session = self.env["lunch.vote.session"]._today()
        for record in self:
            record.voter_amount = len(
                record.line_ids.filtered(lambda line: line.session_id == session)
            ) if session else 0

    @api.depends('winner_ids')
    def _compute_highscore(self):
        for record in self:
            record.highscore = len(record.winner_ids)

    # ------------------------------------------------------------------
    # Distance
    # ------------------------------------------------------------------
    # Where the office is. A company setting, not a constant: another database
    # has another office.
    COMPANY_LAT_PARAM = "hr_lunch.company_lat"
    COMPANY_LON_PARAM = "hr_lunch.company_lon"

    # OSRM's public demo server. Best effort only — see dist_walk_m.
    OSRM_URL = "https://router.project-osrm.org/route/v1/foot/{lon},{lat};{olon},{olat}"
    OSRM_TIMEOUT = 5

    @api.model
    def _company_position(self):
        """(lat, lon) from ir.config_parameter, or (None, None).

        Empty string is what Odoo stores when a float setting is cleared, and
        float('') raises. Both halves must be present: half a position is not
        a position.
        """
        params = self.env["ir.config_parameter"].sudo()
        # #if VERSION >= "20.0"
        raw_lat = params.get_str(self.COMPANY_LAT_PARAM, default="")
        raw_lon = params.get_str(self.COMPANY_LON_PARAM, default="")
        # #else
        raw_lat = params.get_param(self.COMPANY_LAT_PARAM, default="")
        raw_lon = params.get_param(self.COMPANY_LON_PARAM, default="")
        # #endif
        try:
            return float(raw_lat), float(raw_lon)
        except (TypeError, ValueError):
            return None, None

    @api.depends('geo_lat', 'geo_lon')
    def _compute_distance(self):
        """Straight-line distance in metres from the company position.

        Missing coordinates give 0, never an error: most of the catalogue has
        no position yet, and a compute that raises would break every write to
        lunch.choice.
        """
        company_lat, company_lon = self._company_position()
        for record in self:
            if company_lat is None or not record.geo_lat or not record.geo_lon:
                record.dist_m = 0
                continue
            record.dist_m = round(
                haversine(company_lat, company_lon, record.geo_lat, record.geo_lon)
            )

    def action_update_distance(self):
        """Button: recompute dist_m for these rows against the current office.

        The field is a stored compute with `@api.depends('geo_lat', 'geo_lon')`
        — it follows the *restaurant*. The company position lives in
        ir.config_parameter and is not a dependency, so moving the office
        leaves every distance pointing at the old address until each row is
        written for some other reason.

        That is not a missing dependency to add: a config parameter cannot be
        a compute dependency in Odoo. The deliberate button is the honest
        answer — the distances change when someone asks them to.

        `dist_m` is invalidated first. Writing the same value it already holds
        would be a no-op, and the recompute would never run.
        """
        if not self:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {'type': 'warning', 'message': _("No restaurants selected.")},
            }

        company_lat, company_lon = self._company_position()
        if company_lat is None:
            raise UserError(
                _("The office position is not set. Fill it in under "
                  "Settings > Lunch before updating distances.")
            )

        companies = self.exists()
        companies.invalidate_recordset(['dist_m'])
        companies.modified(['dist_m'])
        companies._compute_distance()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _("Distance updated for %(count)s restaurants.")
                           % {'count': len(companies)},
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    @api.depends('dist_m', 'geo_lat', 'geo_lon')
    def _compute_walk(self):
        """Walking distance from OSRM, falling back to dist_m.

        The demo server can be down, rate-limited or gone; that is a normal
        outcome, not an error. Every failure path ends at dist_m.
        """
        company_lat, company_lon = self._company_position()
        for record in self:
            record.dist_walk_m = record._osrm_walk_distance(company_lat, company_lon)

    def _osrm_walk_distance(self, company_lat, company_lon):
        """Walking distance in metres, or dist_m when OSRM cannot answer.

        One request per record. The result is not cached across reads: the
        field is not stored, and the demo server is the only source — a
        cached answer would be a stored answer with extra steps.
        """
        self.ensure_one()
        fallback = self.dist_m or 0
        if company_lat is None or not self.geo_lat or not self.geo_lon:
            return fallback

        url = self.OSRM_URL.format(
            lon=self.geo_lon, lat=self.geo_lat,
            olon=company_lon, olat=company_lat,
        )

        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": NOMINATIM_USER_AGENT}
            )
            with urllib.request.urlopen(request, timeout=self.OSRM_TIMEOUT) as response:
                payload = json.loads(response.read().decode("utf-8"))
            routes = payload.get("routes") or []
            if payload.get("code") != "Ok" or not routes:
                return fallback
            return round(routes[0]["distance"])
        except Exception as error:  # network, timeout, bad JSON, missing key
            _logger.info("OSRM walk distance unavailable for %s: %s", self.id, error)
            return fallback

    @api.depends('line_ids')
    def _compute_daily_rest(self):
        """The three restaurants with most votes in today's session.

        Was a stored flag set by daily_procedure(). Now derived, so it cannot
        go stale when the cron does not run.
        """
        session = self.env["lunch.vote.session"]._today()
        if not session:
            for record in self:
                record.daily_rest = False
            return
        counts = {}
        for line in session.line_ids:
            counts[line.parent_id.id] = counts.get(line.parent_id.id, 0) + 1
        top = sorted(counts, key=lambda rid: (-counts[rid], rid))[:3]
        for record in self:
            record.daily_rest = record.id in top

    @api.depends('line_ids')
    def _compute_daily_winner_rest(self):
        """True for today's leading restaurant (most votes, lowest id on a tie)."""
        session = self.env["lunch.vote.session"]._today()
        winner = None
        if session:
            counts = {}
            for line in session.line_ids:
                counts[line.parent_id.id] = counts.get(line.parent_id.id, 0) + 1
            if counts:
                winner = min(counts, key=lambda rid: (-counts[rid], rid))
        for record in self:
            record.daily_winner_rest = record.id == winner

    def _search_daily_winner_rest(self, operator, value):
        """Non-stored fields cannot be searched without this."""
        if operator not in ("=", "!=") or not isinstance(value, bool):
            raise UserError(_("Unsupported search on Daily Winner."))
        session = self.env["lunch.vote.session"]._today()
        winner_ids = []
        if session:
            counts = {}
            for line in session.line_ids:
                counts[line.parent_id.id] = counts.get(line.parent_id.id, 0) + 1
            if counts:
                winner_ids = [min(counts, key=lambda rid: (-counts[rid], rid))]
        if (operator == "=") != value:
            return [("id", "not in", winner_ids)] if winner_ids else []
        return [("id", "in", winner_ids)]

    
    @api.model
    def _notify(self, message, notification_type="warning"):
        """A notification action, so a menu item reports without a traceback.

        Same shape as the discovery wizard's `_notify`: a server action is
        called from a menu and has no form to show an error in.
        """
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': notification_type,
                'message': message,
                'sticky': False,
            },
        }

    @api.model
    def vote_random_restaurant(self):
        """Place a random vote. Was decorated @api.depends — it is an action.

        `action_vote` refuses a closed session and a full three-vote quota by
        raising UserError. A menu item must not end in a traceback, so both
        are turned into a message here.
        """
        session = self.env["lunch.vote.session"]._today_session()
        if session.state != "open":
            return self._notify(_("Today's vote is closed. No more votes can be cast."))

        restaurants = self.search([])
        if not restaurants:
            return self._notify(_("No restaurants in the catalogue."))

        random_restaurant = random.choice(restaurants)
        try:
            random_restaurant.action_vote()
        except UserError as error:
            return self._notify(str(error))
        return {
            'type': 'ir.actions.client',
            'tag': 'reload'
        }

    def random_rest(self):
        restaurants = self.search([('daily_rest', '=', True)])
        if restaurants:
            restaurant_ids = [restaurant.id for restaurant in restaurants]
            random.shuffle(restaurant_ids)
            random_restaurants = self.browse(restaurant_ids[:3])
            return {
                'name': 'Random Restaurants',
                'type': 'ir.actions.act_window',
                'res_model': 'lunch.choice',
                'view_mode': 'list,form,kanban',
                'domain': [('id', 'in', random_restaurants.ids)],
            }
        else:
            raise UserError("No restaurants found")

    @api.model
    def show_top_three(self):
        """Today's three leaders, not the all-time leaders.

        `len(r.line_ids)` counted every vote ever cast once the sessions
        stopped deleting rows — the menu item answered a question nobody
        asked. The day's standings come from today's session; lifetime
        statistics belong to `highscore` and the vote list.
        """
        session = self.env["lunch.vote.session"]._today()
        if not session or not session.line_ids:
            return self._notify(_("No votes have been cast today."))

        counts = {}
        for line in session.line_ids:
            counts[line.parent_id.id] = counts.get(line.parent_id.id, 0) + 1
        top_ids = sorted(counts, key=lambda rid: (-counts[rid], rid))[:3]
        return {
            'name': 'Top 3 Restaurants',
            'type': 'ir.actions.act_window',
            'res_model': 'lunch.choice',
            'view_mode': 'list,form,kanban',
            'domain': [('id', 'in', top_ids)],
        }


    @api.depends('line_ids')
    def _compute_show_vote_button(self):
        for record in self:
            record.show_vote_button = not self._user_has_voted(record)

    @api.depends('line_ids')
    def _compute_show_clear_button(self):
        for record in self:
            record.show_clear_button = self._user_has_voted(record)

    def _user_has_voted(self, record):
        return self.env.user in record.line_ids.vote_user


    # A user may back at most this many restaurants per day.
    MAX_VOTES_PER_USER = 3

    def action_vote(self):
        """Cast a vote for this restaurant, in today's session.

        Was `voted`, decorated with @api.depends — but it creates records, so
        it is not a compute and Odoo never registered it as one. It worked by
        accident: the button called it directly.

        The UNIQUE constraint on (session_id, parent_id, vote_user) is what
        prevents a double vote; the search below is a friendlier error, not
        the guarantee. The three-vote limit is checked after the insert and
        rolled back, so two concurrent votes cannot both slip past a count of
        two.
        """
        self.ensure_one()
        user = self.env.user

        session = self.env["lunch.vote.session"]._today_session()
        if session.state != "open":
            raise UserError(_("Today's vote is closed. No more votes can be cast."))

        Vote = self.env["lunch.choice.line"]
        if Vote.search_count([
            ("session_id", "=", session.id),
            ("parent_id", "=", self.id),
            ("vote_user", "=", user.id),
        ]):
            raise UserError(_("You have already voted for this restaurant today."))

        # The created row is the proof the vote exists; keep it in the log so a
        # failed limit check can be traced to the id that was rolled back.
        vote = Vote.create({
            "session_id": session.id,
            "parent_id": self.id,
            "vote_user": user.id,
        })
        _logger.debug("Vote %s cast by %s for %s in session %s",
                      vote.id, user.id, self.id, session.id)

        # Count inside the same transaction as the insert. If the limit is
        # exceeded, the rollback removes the vote we just created.
        if Vote.search_count([
            ("session_id", "=", session.id),
            ("vote_user", "=", user.id),
        ]) > self.MAX_VOTES_PER_USER:
            raise UserError(
                _("You may vote for at most %s restaurants.") % self.MAX_VOTES_PER_USER
            )

        return {"type": "ir.actions.client", "tag": "reload"}

    
    @api.model
    @api.depends('highscore')
    def _compute_color(self):
        """Kanban colour: best and second best get a colour.

        Was `compute="compute_color"` — a string, so Odoo never treated it as a
        compute and the method wrote to the database instead. It also looped
        over search([]) from a single record's compute.
        """
        restaurants = self.search([])
        ranked = sorted(restaurants, key=lambda r: r.highscore, reverse=True)
        best = ranked[0].highscore if ranked else 0
        second = ranked[1].highscore if len(ranked) > 1 else 0
        for record in self:
            if record.highscore == best and best > 0:
                record.color = 10
            elif record.highscore == second and record.highscore > 0:
                record.color = 3
            else:
                record.color = 0

    # ------------------------------------------------------------------
    # Daily tick
    # ------------------------------------------------------------------
    # Veckodagarna styr om cron ska göra något: helgen har ingen lunchröstning.
    # Timgränserna (MORNING_UNTIL_HOUR / LUNCH_UNTIL_HOUR) togs bort
    # 2026-11-27 — det finns ingen morgonreset längre, bara en stängning.
    WEEKEND = (5, 6)

    @api.model
    def cron_tick(self):
        """One cron entry, called daily. Closes yesterday's open sessions.

        There is no longer a morning reset — votes are not deleted, they stay
        in the day's session. What is left to do is close the day: name the
        winner and stop accepting votes.

        Reading the clock instead of encoding a time in XML means a server
        that was down at the scheduled moment still does the right thing on
        the next run.
        """
        today = fields.Date.context_today(self)
        stale = self.env["lunch.vote.session"].search([
            ("state", "=", "open"),
            ("date", "<", today),
        ])
        for session in stale:
            session.action_close()
            _logger.info("Closed vote session %s (%s)", session.date, session.winner_id.rest_name)

    @api.model
    def cron_watch_restaurants(self):
        """Log new and changed restaurants to their chatter.

        The restaurant catalogue is maintained by hand and by `check_menus`;
        nothing told anyone when a row appeared or an address changed. A
        message on the record is where someone looking at that restaurant will
        find it, and it builds a history per row rather than one running feed.

        TWO MARKERS, and they are not the same kind of thing:

        - `..._max_id` — the highest restaurant id seen. New rows have a
          higher id, and an id is exact. A timestamp is not: Odoo's
          `Datetime.now()` truncates to whole seconds, so a row created in the
          same second as the previous run would be counted as new forever.
        - `..._since` — the write timestamp of the previous run, used for
          changes. A change needs a time, and a second of slack there is
          harmless: a row written in the same second is logged once more.

        The first run only sets the markers: logging the whole catalogue as
        "new" on install would be noise, not news.
        """
        params = self.env["ir.config_parameter"].sudo()
        key_id = "hr_lunch.restaurant_watch_max_id"
        key_since = "hr_lunch.restaurant_watch_since"
        max_id = params.get_param(key_id)
        since = params.get_param(key_since)
        now = fields.Datetime.now()

        if not max_id or not since:
            params.set_param(key_id, self.search([], order="id desc", limit=1).id or 0)
            params.set_param(key_since, fields.Datetime.to_string(now))
            _logger.info("Restaurant watch: first run, markers set")
            return {"new": 0, "changed": 0}

        created = self.search([("id", ">", int(max_id))])
        changed = self.search([
            ("write_date", ">", since),
            ("id", "<=", int(max_id)),
        ])

        for restaurant in created:
            restaurant.message_post(
                body=_("New restaurant added to the lunch catalogue."),
                subtype_xmlid="mail.mt_note",
            )
        for restaurant in changed:
            restaurant.message_post(
                body=_("Restaurant updated."),
                subtype_xmlid="mail.mt_note",
            )

        params.set_param(key_id, max(created.ids, default=int(max_id)))
        params.set_param(key_since, fields.Datetime.to_string(now))
        _logger.info(
            "Restaurant watch: %(new)s new, %(changed)s changed",
            {"new": len(created), "changed": len(changed)},
        )
        return {"new": len(created), "changed": len(changed)}

    @api.model
    def daily_rest_winner(self):
        """Close today's session and name the winner. Manual trigger.

        The cron does this for past days; a button does it for today when the
        office wants to stop voting early. Both go through
        `lunch.vote.session.action_close()` — one code path.
        """
        session = self.env["lunch.vote.session"]._today_session()
        session.action_close()
        return {"type": "ir.actions.client", "tag": "reload"}

    @api.depends('daily_winner_rest')
    def _compute_show_take_away_button(self):
        for record in self:
            record.show_take_away_button = record.daily_winner_rest

    # ------------------------------------------------------------------
    # Ratings
    # ------------------------------------------------------------------
    @api.depends('visit_ids.rating')
    def _compute_ratings(self):
        """Average and count of our own ratings.

        A restaurant without visits gets 0.0 and 0, never False: the list view
        sorts on the average, and NULL does not sort like a number.
        """
        for record in self:
            ratings = [int(rating) for rating in record.visit_ids.mapped('rating') if rating]
            record.our_rating_count = len(ratings)
            record.our_rating_avg = sum(ratings) / len(ratings) if ratings else 0.0

    @api.depends('visit_ids')
    def _compute_visits(self):
        for record in self:
            record.our_visit_count = len(record.visit_ids)

    def action_rate_today(self, rating=None):
        """Rate today's lunch here, from a button on the row.

        Creates or updates this user's visit for today, so the button is
        idempotent: clicking "4" twice leaves one visit with rating 4, and
        clicking "5" afterwards changes it to 5.
        """
        self.ensure_one()
        self.env["lunch.visit"].rate(self, rating)
        return {"type": "ir.actions.client", "tag": "reload"}

