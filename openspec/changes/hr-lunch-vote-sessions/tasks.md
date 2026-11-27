# Tasks — röstningssessioner

## 1. Modellen

- [ ] 1.1 Ny `lunch.vote.session` i `models/lunch_vote_session.p.py`:
      `date` (unik), `state`, `line_ids`, `winner_id`, `closed_at`
- [ ] 1.2 `action_close()`: räkna vinnare ur sessionens rader, skriv
      `winner_id`/`closed_at`/`state`, lägg rad i `winner.history`
- [ ] 1.3 `_today_session()`: dagens öppna session, skapad vid behov
- [ ] 1.4 `lunch.choice.line` får `session_id` (required, cascade)
- [ ] 1.5 Unik-constraint flyttad till `(session_id, parent_id, vote_user)`

## 2. Röstningen

- [ ] 2.1 `action_vote()` skriver till `_today_session()`; kontroll att
      sessionen är `open`
- [ ] 2.2 `clear_self_vote()` raderar bara dagens röst
- [ ] 2.3 `_compute_voter_amount` räknar dagens session
- [ ] 2.4 `_compute_daily_rest` / `_compute_daily_winner_rest` läser dagens
- [ ] 2.5 `_search_daily_winner_rest` följer med

## 3. Cron

- [ ] 3.1 `cron_tick()` stänger gårdagens öppna sessioner; ingen nollställning
- [ ] 3.2 `cron_watch_restaurants()`: nya/ändrade sedan markören, chattmeddelande
      per restaurang
- [ ] 3.3 `data/ir_cron.xml`: tick dagligen + watch dagligen, båda `active=False`
- [ ] 3.4 `_already_reset_today()` bort (ingen reset finns)

## 4. Bort

- [ ] 4.1 `daily_procedure()`
- [ ] 4.2 `clear_all()`
- [ ] 4.3 `clear_all_votes()`
- [ ] 4.4 `add_to_winner_history()`
- [ ] 4.5 Menyn `lunch_menu_clear_votes` (redan borta) — verifiera
- [ ] 4.6 Server action `clear_all_votes_action` — redan borta, verifiera

## 5. Migration

- [ ] 5.1 `migrations/18.0.4.0.0/pre-migrate.py`: session per distinkt
      `vote_date::date`, koppla rader, NOT NULL
- [ ] 5.2 `migrations/18.0.4.0.0/README.md`: enkelriktad, hur man backar

## 6. Vyer

- [ ] 6.1 Listvy/form: `voter_amount` oförändrad; ny meny "Vote sessions"
- [ ] 6.2 Sessionens form: rader, vinnare, stäng-knapp
- [ ] 6.3 `winner.history` länkar till sessionen

## 7. Test

- [ ] 7.1 Röst skapas i dagens session; andra rösten samma dag avvisas
- [ ] 7.2 Gårdagens session stängs av `cron_tick()`, vinnare satt
- [ ] 7.3 Ny dag ger ny session; gårdagens röster finns kvar
- [ ] 7.4 `voter_amount` räknar bara dagens
- [ ] 7.5 Migreringen på en kopia: antal rader före == efter, alla med session

## 8. Deploy

- [ ] 8.1 Version 18.0.4.0.0
- [ ] 8.2 `checkmodule` på luke18, migreringen körd
- [ ] 8.3 Verifiera att inga röstningsrader tappats
