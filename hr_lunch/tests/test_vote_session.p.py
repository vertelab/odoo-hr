# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Tester för röstningssessioner.

Täcker det som är lätt att förstöra av misstag: att en röst hamnar i rätt dag,
att den unika constrainten gäller per dag och inte för evigt, att stängning
skriver vinnaren en gång, och att historiken inte kan ändras i efterhand.

Sista testet är det viktigaste: det som en gång gick förlorat var just
gårdagens röster.
"""

from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestVoteSession(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Session = cls.env['lunch.vote.session']
        cls.Choice = cls.env['lunch.choice']
        cls.Vote = cls.env['lunch.choice.line']

        # Databasen kan redan ha sessioner från migreringen (18.0.4.0.0).
        # Testerna äger sin egen data: rensa så dagens session inte är
        # förskapad och rösterna inte räknas in i voter_amount.
        cls.env['lunch.choice.line'].search([]).unlink()
        cls.Session.search([]).unlink()

        cls.pizza = cls.Choice.create({'rest_name': 'Test Pizzeria'})
        cls.sushi = cls.Choice.create({'rest_name': 'Test Sushi'})
        cls.thai = cls.Choice.create({'rest_name': 'Test Thai'})

        # En användare utan base.group_system: administratörer får rösta nu,
        # men tre-röstgränsen räknas per användare och vi vill inte slå i den
        # av misstag.
        cls.voter = cls.env['res.users'].create({
            'name': 'Test Voter',
            'login': 'test_voter_session',
            'groups_id': [(6, 0, [cls.env.ref('base.group_user').id])],
        })

    def _today(self):
        return self.Session._today_session()

    # ------------------------------------------------------------------
    # Sessionen
    # ------------------------------------------------------------------
    def test_today_session_created_on_demand(self):
        """Dagens session skapas när den behövs, inte av en cron."""
        self.assertFalse(self.Session.search([('date', '=', fields.Date.context_today(self.Session))]))
        session = self._today()
        self.assertTrue(session)
        self.assertEqual(session.state, 'open')
        self.assertEqual(session.date, fields.Date.context_today(self.Session))

    def test_today_session_is_idempotent(self):
        """Två anrop ger samma session — inte två för samma dag."""
        first = self._today()
        second = self._today()
        self.assertEqual(first, second)
        self.assertEqual(
            self.Session.search_count([('date', '=', first.date)]), 1)

    def test_one_session_per_date(self):
        """Två sessioner för samma dag är alltid ett fel."""
        today = fields.Date.context_today(self.Session)
        self._today()
        with self.assertRaises(Exception):
            self.Session.create({'date': today})

    # ------------------------------------------------------------------
    # Rösten
    # ------------------------------------------------------------------
    def test_vote_lands_in_todays_session(self):
        self.pizza.with_user(self.voter).action_vote()
        session = self._today()
        self.assertEqual(len(session.line_ids), 1)
        self.assertEqual(session.line_ids.parent_id, self.pizza)
        self.assertEqual(session.line_ids.vote_user, self.voter)

    def test_second_vote_same_restaurant_same_day_refused(self):
        self.pizza.with_user(self.voter).action_vote()
        with self.assertRaises(UserError):
            self.pizza.with_user(self.voter).action_vote()
        self.assertEqual(len(self._today().line_ids), 1)

    def test_same_restaurant_next_day_allowed(self):
        """Kärnan i ändringen: en röst per dag, inte en för evigt.

        Före sessionerna kunde detta bara fungera genom att raderna raderades.
        Nu ligger båda kvar, i varsin session.
        """
        # Gårdagens röst, lagd direkt i gårdagens session.
        yesterday = self.Session.create({
            'date': fields.Date.context_today(self.Session) - timedelta(days=1),
            'state': 'closed',
        })
        self.Vote.create({
            'session_id': yesterday.id,
            'parent_id': self.pizza.id,
            'vote_user': self.voter.id,
        })

        # Samma person, samma restaurang, i dag — ska gå, för det är en annan dag.
        self.pizza.with_user(self.voter).action_vote()

        today = self._today()
        self.assertEqual(len(today.line_ids), 1)
        self.assertEqual(len(yesterday.line_ids), 1)
        self.assertEqual(today.line_ids.parent_id, self.pizza)
        self.assertEqual(yesterday.line_ids.parent_id, self.pizza)

    def test_vote_in_closed_session_refused(self):
        session = self._today()
        session.action_close()
        with self.assertRaises(UserError):
            self.pizza.with_user(self.voter).action_vote()

    def test_clear_self_vote_only_touches_today(self):
        """Att ångra sin röst raderar dagens — inte historiken."""
        yesterday = self.Session.create({
            'date': fields.Date.context_today(self.Session) - timedelta(days=1),
            'state': 'closed',
        })
        self.Vote.create({
            'session_id': yesterday.id,
            'parent_id': self.pizza.id,
            'vote_user': self.voter.id,
        })
        self.pizza.with_user(self.voter).action_vote()

        self.pizza.with_user(self.voter).clear_self_vote()

        self.assertEqual(len(self._today().line_ids), 0)
        self.assertEqual(len(yesterday.line_ids), 1)

    # ------------------------------------------------------------------
    # Stängning
    # ------------------------------------------------------------------
    def test_close_names_the_winner(self):
        self.pizza.with_user(self.voter).action_vote()
        other = self.env['res.users'].create({
            'name': 'Voter Two', 'login': 'test_voter_two',
            'groups_id': [(6, 0, [self.env.ref('base.group_user').id])],
        })
        self.pizza.with_user(other).action_vote()
        self.sushi.with_user(self.voter).action_vote()

        session = self._today()
        session.action_close()

        self.assertEqual(session.state, 'closed')
        self.assertEqual(session.winner_id, self.pizza)
        self.assertTrue(session.closed_at)

    def test_close_writes_one_history_row(self):
        self.pizza.with_user(self.voter).action_vote()
        session = self._today()
        session.action_close()

        history = self.env['lunch.choice.winner.history'].search(
            [('session_id', '=', session.id)])
        self.assertEqual(len(history), 1)
        self.assertEqual(history.winner_id, self.pizza)
        self.assertEqual(history.date, session.date)

    def test_close_is_idempotent(self):
        """Att stänga en stängd session ändrar inget och skriver ingen ny rad."""
        self.pizza.with_user(self.voter).action_vote()
        session = self._today()
        session.action_close()
        closed_at = session.closed_at

        session.action_close()

        self.assertEqual(session.closed_at, closed_at)
        self.assertEqual(
            self.env['lunch.choice.winner.history'].search_count(
                [('session_id', '=', session.id)]), 1)

    def test_close_without_votes_has_no_winner(self):
        session = self._today()
        session.action_close()
        self.assertEqual(session.state, 'closed')
        self.assertFalse(session.winner_id)

    def test_tie_break_is_lowest_id(self):
        """Lika många röster: lägsta id vinner, inte databasordning."""
        other = self.env['res.users'].create({
            'name': 'Voter Two', 'login': 'test_voter_two_tie',
            'groups_id': [(6, 0, [self.env.ref('base.group_user').id])],
        })
        self.sushi.with_user(self.voter).action_vote()
        self.pizza.with_user(other).action_vote()

        session = self._today()
        session.action_close()

        expected = min(self.pizza.id, self.sushi.id)
        self.assertEqual(session.winner_id.id, expected)

    def test_reopen_clears_winner_and_history(self):
        self.pizza.with_user(self.voter).action_vote()
        session = self._today()
        session.action_close()

        session.action_reopen()

        self.assertEqual(session.state, 'open')
        self.assertFalse(session.winner_id)
        self.assertFalse(session.closed_at)
        self.assertEqual(
            self.env['lunch.choice.winner.history'].search_count(
                [('session_id', '=', session.id)]), 0)

    # ------------------------------------------------------------------
    # Cron
    # ------------------------------------------------------------------
    def test_cron_closes_yesterdays_session(self):
        yesterday = self.Session.create({
            'date': fields.Date.context_today(self.Session) - timedelta(days=1),
            'state': 'open',
        })
        self.Vote.create({
            'session_id': yesterday.id,
            'parent_id': self.pizza.id,
            'vote_user': self.voter.id,
        })

        self.Choice.cron_tick()

        self.assertEqual(yesterday.state, 'closed')
        self.assertEqual(yesterday.winner_id, self.pizza)

    def test_cron_leaves_todays_session_open(self):
        today = self._today()
        self.pizza.with_user(self.voter).action_vote()

        self.Choice.cron_tick()

        self.assertEqual(today.state, 'open')

    # ------------------------------------------------------------------
    # Det som en gång gick förlorat
    # ------------------------------------------------------------------
    def test_yesterdays_votes_survive_today(self):
        """Gårdagens röster finns kvar efter att en ny dag börjat.

        Det här är hela poängen med ändringen. Före sessionerna raderade
        `daily_procedure()` dem varje morgon, och det gick inte att svara på
        vad vi röstade på i går.
        """
        yesterday = self.Session.create({
            'date': fields.Date.context_today(self.Session) - timedelta(days=1),
            'state': 'open',
        })
        self.Vote.create({
            'session_id': yesterday.id,
            'parent_id': self.pizza.id,
            'vote_user': self.voter.id,
        })

        # En ny dag börjar: cron stänger gårdagen, någon röstar i dag.
        self.Choice.cron_tick()
        self.sushi.with_user(self.voter).action_vote()

        # Gårdagen är stängd men intakt.
        self.assertEqual(yesterday.state, 'closed')
        self.assertEqual(len(yesterday.line_ids), 1)
        self.assertEqual(yesterday.winner_id, self.pizza)

        # Dagens röst påverkar inte gårdagens siffror.
        self.assertEqual(len(self._today().line_ids), 1)

    def test_voter_amount_counts_today_only(self):
        """Röstantalet på kortet är dagens, inte alla någonsin."""
        yesterday = self.Session.create({
            'date': fields.Date.context_today(self.Session) - timedelta(days=1),
            'state': 'closed',
        })
        self.Vote.create({
            'session_id': yesterday.id,
            'parent_id': self.pizza.id,
            'vote_user': self.voter.id,
        })

        self.pizza.invalidate_recordset(['voter_amount'])
        self.assertEqual(self.pizza.voter_amount, 0)

    # ------------------------------------------------------------------
    # Options-menyn — dagens session, inte livstid
    # ------------------------------------------------------------------
    def test_show_top_three_counts_today_only(self):
        """Topp 3 är dagens ställning, inte livstidsstatistik.

        Gårdagen har många röster på pizzan; i dag har sushin flest. Pizzan
        ska inte vara med bara för att den vann i går.
        """
        yesterday = self.Session.create({
            'date': fields.Date.context_today(self.Session) - timedelta(days=1),
            'state': 'closed',
        })
        for _ in range(5):
            self.Vote.create({
                'session_id': yesterday.id,
                'parent_id': self.pizza.id,
                'vote_user': self.voter.id,
            })

        self.sushi.with_user(self.voter).action_vote()

        action = self.Choice.show_top_three()
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertIn(('id', 'in', [self.sushi.id]), action['domain'])

    def test_show_top_three_without_votes_is_a_message(self):
        """Tom dagens session ger ett meddelande, inte ett undantag."""
        action = self.Choice.show_top_three()
        self.assertEqual(action['tag'], 'display_notification')
        self.assertEqual(action['params']['type'], 'warning')

    def test_show_top_three_uses_list_not_tree(self):
        """Odoo 18: list, inte tree."""
        self.pizza.with_user(self.voter).action_vote()
        action = self.Choice.show_top_three()
        self.assertIn('list', action['view_mode'])
        self.assertNotIn('tree', action['view_mode'])

    def test_random_rest_uses_list_not_tree(self):
        self.pizza.with_user(self.voter).action_vote()
        action = self.Choice.random_rest()
        self.assertIn('list', action['view_mode'])
        self.assertNotIn('tree', action['view_mode'])

    def test_random_vote_in_closed_session_is_a_message(self):
        """Stängd session ger ett meddelande, inte ett undantag."""
        session = self._today()
        session.action_close()
        action = self.Choice.vote_random_restaurant()
        self.assertEqual(action['tag'], 'display_notification')
        self.assertEqual(action['params']['type'], 'warning')

    def test_random_vote_when_quota_is_full_is_a_message(self):
        """Full kvot ger ett meddelande, inte ett undantag."""
        self.pizza.with_user(self.voter).action_vote()
        self.sushi.with_user(self.voter).action_vote()
        self.thai.with_user(self.voter).action_vote()
        action = self.Choice.with_user(self.voter).vote_random_restaurant()
        self.assertEqual(action['tag'], 'display_notification')
        self.assertEqual(action['params']['type'], 'warning')

    def test_random_vote_creates_a_vote_in_todays_session(self):
        """En lyckad slumpad röst hamnar i dagens session."""
        self.Choice.with_user(self.voter).vote_random_restaurant()
        self.assertEqual(len(self._today().line_ids), 1)

    # ------------------------------------------------------------------
    # vote_day: the pivot's day column
    # ------------------------------------------------------------------
    def test_vote_day_follows_the_session(self):
        """vote_day är sessionens datum — inte vote_date:s klocka.

        Pivoten grupperar på vote_day, så fältet måste vara en Date som följer
        sessionen. En röst kl 23:59 hör till dagen den lades i sessionen.
        """
        session = self.Session.create({
            'date': fields.Date.context_today(self.Session) - timedelta(days=2),
            'state': 'closed',
        })
        vote = self.Vote.create({
            'session_id': session.id,
            'parent_id': self.pizza.id,
            'vote_user': self.voter.id,
        })
        self.assertEqual(vote.vote_day, session.date)

    def test_vote_day_is_groupable(self):
        """vote_day går att gruppera på — det är vad pivoten gör."""
        session = self.Session.create({
            'date': fields.Date.context_today(self.Session) - timedelta(days=3),
            'state': 'closed',
        })
        self.Vote.create({
            'session_id': session.id,
            'parent_id': self.pizza.id,
            'vote_user': self.voter.id,
        })
        groups = self.Vote._read_group(
            [('session_id', '=', session.id)],
            ['vote_day'],
            ['__count'],
        )
        self.assertEqual(groups[0][0], session.date)
        self.assertEqual(groups[0][1], 1)
