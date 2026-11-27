# Tasks — röstningssessioner

## 1. Modellen

- [x] 1.1 Ny `lunch.vote.session` i `models/lunch_vote_session.p.py`:
      `date` (unik), `state`, `line_ids`, `winner_id`, `closed_at`
- [x] 1.2 `action_close()`: räkna vinnare ur sessionens rader, skriv
      `winner_id`/`closed_at`/`state`, lägg rad i `winner.history`
- [x] 1.3 `_today_session()`: dagens öppna session, skapad vid behov
- [x] 1.4 `lunch.choice.line` får `session_id` (required, cascade)
- [x] 1.5 Unik-constraint flyttad till `(session_id, parent_id, vote_user)`

## 2. Röstningen

- [x] 2.1 `action_vote()` skriver till `_today_session()`; kontroll att
      sessionen är `open`
- [x] 2.2 `clear_self_vote()` raderar bara dagens röst
- [x] 2.3 `_compute_voter_amount` räknar dagens session
- [x] 2.4 `_compute_daily_rest` / `_compute_daily_winner_rest` läser dagens
- [x] 2.5 `_search_daily_winner_rest` följer med

## 3. Cron

- [x] 3.1 `cron_tick()` stänger gårdagens öppna sessioner; ingen nollställning
- [x] 3.2 `cron_watch_restaurants()`: nya/ändrade sedan markören, chattmeddelande
      per restaurang
- [x] 3.3 `data/ir_cron.xml`: tick dagligen + watch dagligen, båda `active=False`
- [x] 3.4 `_already_reset_today()` bort (ingen reset finns)

## 4. Bort

- [x] 4.1 `daily_procedure()`
- [x] 4.2 `clear_all()`
- [x] 4.3 `clear_all_votes()`
- [x] 4.4 `add_to_winner_history()`
- [x] 4.5 Menyn `lunch_menu_clear_votes` (redan borta) — verifiera
- [x] 4.6 Server action `clear_all_votes_action` — redan borta, verifiera

## 5. Migration

- [x] 5.1 `migrations/18.0.4.0.0/pre-migrate.py`: session per distinkt
      `vote_date::date`, koppla rader, NOT NULL
- [x] 5.2 `migrations/18.0.4.0.0/README.md`: enkelriktad, hur man backar

## 6. Vyer

- [x] 6.1 Listvy/form: `voter_amount` oförändrad; ny meny "Vote sessions"
- [x] 6.2 Sessionens form: rader, vinnare, stäng-knapp
- [x] 6.3 `winner.history` länkar till sessionen

## 7. Test

- [x] 7.1 Röst skapas i dagens session; andra rösten samma dag avvisas
- [x] 7.2 Gårdagens session stängs av `cron_tick()`, vinnare satt
- [x] 7.3 Ny dag ger ny session; gårdagens röster finns kvar
- [x] 7.4 `voter_amount` räknar bara dagens
- [x] 7.5 Migreringen på en kopia: antal rader före == efter, alla med session

## 8. Deploy

- [x] 8.1 Version 18.0.4.0.0
- [x] 8.2 `checkmodule` på luke18, migreringen körd
- [x] 8.3 Verifiera att inga röstningsrader tappats
