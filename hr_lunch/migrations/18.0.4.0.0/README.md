# 18.0.4.0.0 — röstningssessioner

## Vad som händer

Varje distinkt `vote_date::date` i `lunch_choice_line` blir en
`lunch.vote.session`. Rösten sätts i sessionen. Dagens datum blir `open`,
äldre blir `closed`.

Ingen röstningrad raderas.

## Enkelriktad

Efter migreringen är `session_id` NOT NULL med främmande nyckel. Att köra
18.0.3.0 igen fungerar — den koden känner inte till kolumnen — men
`UNIQUE(parent_id, vote_user)` kan inte återskapas så länge historiken finns:
en person som röstat på samma restaurang två dagar har nu två rader.

Backa därför bara om historiken inte behövs:

```sql
ALTER TABLE lunch_choice_line DROP CONSTRAINT lunch_choice_line_session_id_fkey;
DROP INDEX IF EXISTS lunch_choice_line_session_id_index;
ALTER TABLE lunch_choice_line DROP COLUMN session_id;
DROP TABLE lunch_vote_session;
```

## Verifiera efter uppgradering

```sql
-- Antal röster före och efter ska vara lika
SELECT count(*) FROM lunch_choice_line;

-- Alla ska ha en session
SELECT count(*) FROM lunch_choice_line WHERE session_id IS NULL;  -- 0

-- En session per dag
SELECT date, state, count(*) FROM lunch_vote_session s
  JOIN lunch_choice_line l ON l.session_id = s.id
 GROUP BY date, state ORDER BY date;
```
