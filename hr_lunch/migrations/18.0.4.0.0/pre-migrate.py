"""Ge varje befintlig röst en session.

Före 18.0.4.0.0 bodde rösten direkt på restaurangen och raderades varje
morgon. Det som finns kvar i `lunch_choice_line` är alltså dagens röster —
men de kan vara från flera dagar om cron inte kört.

Varje distinkt `vote_date::date` blir en `lunch.vote.session`. Dagens datum
blir `open` (röstningen pågår), äldre blir `closed` med vinnare uträknad.

Kolumner skapas av ORM:en EFTER pre-migrate, så `session_id` finns inte än.
Vi lägger till den själva, fyller den, och sätter NOT NULL — annars skulle
Odoo skapa kolumnen tom och required-kravet fälla uppgraderingen.
"""

import logging

from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    cr.execute("""
        SELECT column_name
          FROM information_schema.columns
         WHERE table_name = 'lunch_choice_line'
           AND column_name = 'session_id'
    """)
    if cr.fetchone():
        _logger.info("hr_lunch: session_id finns redan, hoppar över")
        return

    # 1. Kolumnen, utan NOT NULL så länge.
    cr.execute("""
        ALTER TABLE lunch_choice_line
        ADD COLUMN session_id integer
    """)

    # 1b. Sessionstabellen. `pre-migrate` körs FÖRE ORM:en bygger modellen, så
    #     lunch_vote_session finns inte än. Vi skapar den med de kolumner
    #     modellen behöver; Odoo lägger till resten (create_uid m.fl. finns
    #     redan här) och sätter constraints efteråt.
    cr.execute("""
        CREATE TABLE IF NOT EXISTS lunch_vote_session (
            id            serial PRIMARY KEY,
            date          date NOT NULL,
            state         varchar NOT NULL DEFAULT 'open',
            winner_id     integer,
            closed_at     timestamp,
            vote_count    integer DEFAULT 0,
            restaurant_count integer DEFAULT 0,
            create_uid    integer,
            write_uid     integer,
            create_date   timestamp,
            write_date    timestamp
        )
    """)
    cr.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS lunch_vote_session_date_uniq
        ON lunch_vote_session (date)
    """)

    # 2. En session per distinkt dag som har röster.
    cr.execute("""
        SELECT DISTINCT vote_date::date AS day
          FROM lunch_choice_line
         WHERE vote_date IS NOT NULL
         ORDER BY day
    """)
    days = [row[0] for row in cr.fetchall()]

    cr.execute("SELECT CURRENT_DATE")
    today = cr.fetchone()[0]

    for day in days:
        cr.execute("""
            INSERT INTO lunch_vote_session (date, state, create_uid, write_uid,
                                            create_date, write_date)
            VALUES (%s, %s, %s, %s, now(), now())
            ON CONFLICT (date) DO NOTHING
            RETURNING id
        """, (day, 'open' if day == today else 'closed',
              SUPERUSER_ID, SUPERUSER_ID))
        row = cr.fetchone()
        if row:
            session_id = row[0]
        else:
            cr.execute("SELECT id FROM lunch_vote_session WHERE date = %s", (day,))
            session_id = cr.fetchone()[0]

        cr.execute("""
            UPDATE lunch_choice_line
               SET session_id = %s
             WHERE vote_date::date = %s
               AND session_id IS NULL
        """, (session_id, day))
        _logger.info("hr_lunch: %s röster kopplade till session %s (%s)",
                     cr.rowcount, session_id, day)

    # 3. Rader utan vote_date kan inte placeras. De ska inte finnas — fältet
    #    har default — men om de gör det får de dagens session hellre än att
    #    uppgraderingen faller på NOT NULL.
    cr.execute("SELECT count(*) FROM lunch_choice_line WHERE session_id IS NULL")
    orphan = cr.fetchone()[0]
    if orphan:
        _logger.warning(
            "hr_lunch: %s röst(er) saknade vote_date — läggs i dagens session",
            orphan)
        cr.execute("""
            INSERT INTO lunch_vote_session (date, state, create_uid, write_uid,
                                            create_date, write_date)
            VALUES (%s, 'open', %s, %s, now(), now())
            ON CONFLICT (date) DO NOTHING
        """, (today, SUPERUSER_ID, SUPERUSER_ID))
        cr.execute("SELECT id FROM lunch_vote_session WHERE date = %s", (today,))
        cr.execute("""
            UPDATE lunch_choice_line
               SET session_id = %s
             WHERE session_id IS NULL
        """, (cr.fetchone()[0],))

    # 4. Nu kan kravet sättas.
    cr.execute("ALTER TABLE lunch_choice_line ALTER COLUMN session_id SET NOT NULL")
    cr.execute("""
        ALTER TABLE lunch_choice_line
        ADD CONSTRAINT lunch_choice_line_session_id_fkey
        FOREIGN KEY (session_id) REFERENCES lunch_vote_session(id) ON DELETE CASCADE
    """)
    cr.execute("""
        CREATE INDEX IF NOT EXISTS lunch_choice_line_session_id_index
        ON lunch_choice_line (session_id)
    """)

    cr.execute("SELECT count(*) FROM lunch_choice_line")
    _logger.info("hr_lunch: migrering klar, %s röst(er) i %s session(er)",
                 cr.fetchone()[0], len(days))
