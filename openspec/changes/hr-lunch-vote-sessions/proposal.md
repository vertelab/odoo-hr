# Röstningssessioner i hr_lunch

**Status:** förslag — 2026-11-27
**Modul:** `hr_lunch`

## Why

Dagens röstning raderar gårdagens. `cron_tick` kör `daily_procedure()` före
kl 10, som anropar `clear_all()` — `self.line_ids.unlink()` på varje
restaurang. Efter det finns inget kvar av vad någon röstade på, vilket gör
tre saker omöjliga:

1. **Historik.** "Vad röstade vi på i tisdags?" går inte att svara på.
   `lunch.choice.winner.history` sparar bara vem som vann, inte ställningen.
2. **Rättvisa över tid.** `highscore` räknar vinster, men en röst som lades
   kl 09:59 och en som lades 09:00 väger lika — och ingen av dem finns kvar.
3. **Spårbarhet.** En röst är en åsikt om en kollega. Att radera den varje
   morgon är inte ett val någon har gjort medvetet; det är en bieffekt av att
   rösterna bor direkt på restaurangen.

Dessutom: `cron_tick` gör två saker på samma klocka — nollställer på morgonen
och utser vinnare vid lunch. Den första halvan finns bara för att rösterna
måste bort.

## What Changes

**Ny modell `lunch.vote.session`** — en post per röstningsdag.

| Fält | Typ | Betydelse |
|---|---|---|
| `date` | Date | Dagen röstningen gäller (unik) |
| `state` | Selection | `open` / `closed` |
| `line_ids` | One2many | Rösterna |
| `winner_id` | Many2one | Dagens vinnare, satt vid stängning |
| `closed_at` | Datetime | När den stängdes |

`lunch.choice.line` får `session_id` (required, ondelete cascade).
Unik-constrainten flyttas från `(parent_id, vote_user)` till
`(session_id, parent_id, vote_user)` — en röst per person, restaurang **och
dag**.

`action_vote()` skriver till dagens öppna session; finns ingen skapas den.
`voter_amount`, `daily_rest` och `daily_winner_rest` läser **dagens session**
i stället för alla röster någonsin.

**`cron_tick` blir en enda uppgift:** stäng gårdagens session (om öppen) och
utse vinnare. Ingen nollställning — rösterna stannar där de lades.

**Ny cron: restaurangbevakning.** `cron_watch_restaurants()` jämför
`write_date` mot förra körningen och loggar nya/ändrade restauranger till
chattret. Det ersätter behovet av att någon manuellt håller koll på
katalogen.

**Bort:** `daily_procedure()`, `clear_all()`, `clear_all_votes()`,
`add_to_winner_history()` (historiken skrivs vid stängning i stället).

## Migration

`migrations/18.0.4.0.0/pre-migrate.py`:

1. Skapa en `lunch.vote.session` per distinkt `vote_date::date` som finns i
   `lunch_choice_line`, med `state='closed'`.
2. Sätt `session_id` på varje röstrad till rätt session.
3. Gör `session_id` NOT NULL.
4. För dagens röster: sessionen är `open`.

Utan migreringen tappas ingen data — men raderna kan inte knytas till en dag,
och då är de värdelösa som historik.

## Vad detta INTE ändrar

- `lunch.visit` och betygsättningen är orörda.
- Menyer, taggar, geokodning, avstånd och länkkontroll är orörda.
- `winner.history` finns kvar som snabbläsning; sessionen är sanningen.

## Risker

- **Migreringen är enkelriktad.** Att gå tillbaka till 18.0.3.0 kräver att
  `session_id`-kolumnen ignoreras, inte tas bort. Dokumenteras i
  `migrations/18.0.4.0.0/README.md`.
- **`voter_amount` blir dyrare** om den räknar över session — den ska bara
  räkna dagens, vilket är färre rader än i dag.
