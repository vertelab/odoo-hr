# Design — röstningssessioner

## Varför en session och inte bara ett datum på rösten

Ett `vote_date` på varje rad räcker för historik, men inte för regler. "En
röst per person och dag" kräver ett objekt att sätta constrainten mot — en
`UNIQUE(session_id, parent_id, vote_user)` är databasen som säger ifrån, inte
en sökning i Python som två samtidiga klick kan passera.

Sessionen ger också ett ställe för `state`: en stängd dag ska inte gå att
rösta i, och det ska synas att den är stängd.

## Modellen

```python
class LunchVoteSession(models.Model):
    _name = "lunch.vote.session"
    _description = "A day's lunch vote"
    _order = "date desc"

    date = fields.Date(required=True, default=fields.Date.context_today,
                       index=True)
    state = fields.Selection([("open", "Open"), ("closed", "Closed")],
                             default="open", required=True, index=True)
    line_ids = fields.One2many("lunch.choice.line", "session_id")
    winner_id = fields.Many2one("lunch.choice", string="Winner")
    closed_at = fields.Datetime()

    _sql_constraints = [
        ("date_unique", "UNIQUE(date)", "A vote session already exists for this date."),
    ]
```

`date` är unik: två sessioner för samma dag är alltid ett fel, aldrig ett
önskvärt tillstånd.

## Röstraden

```python
session_id = fields.Many2one("lunch.vote.session", required=True,
                             ondelete="cascade", index=True)

_sql_constraints = [
    ("vote_unique", "UNIQUE(session_id, parent_id, vote_user)",
     "You have already voted for this restaurant today."),
]
```

`ondelete="cascade"`: raderas en session försvinner dess röster. Det är rätt
— en röst utan dag är meningslös.

`vote_date` finns kvar som `Datetime` för att veta *när* på dagen rösten
lades. Den är inte längre det som avgör vilken dag rösten tillhör; det gör
`session_id`.

## Dagens session

```python
@api.model
def _today_session(self):
    """Dagens session, skapad om den inte finns."""
    today = fields.Date.context_today(self)
    session = self.env["lunch.vote.session"].search([("date", "=", today)], limit=1)
    if not session:
        session = self.env["lunch.vote.session"].create({"date": today})
    return session
```

Skapas vid behov, inte av en cron. En cron som missar morgonen ska inte göra
att ingen kan rösta.

## Stängning

```python
@api.model
def cron_tick(self):
    """Stäng gårdagens öppna sessioner och utse vinnare."""
    today = fields.Date.context_today(self)
    stale = self.env["lunch.vote.session"].search([
        ("state", "=", "open"), ("date", "<", today)])
    for session in stale:
        session.action_close()
```

`action_close()` räknar vinnaren ur sessionens egna rader (flest röster,
lägsta id vid lika), skriver `winner_id`, `closed_at` och `state='closed'`,
och lägger en rad i `winner.history` om det finns en vinnare.

Samma metod körs av en knapp på sessionen — en kodväg, inte två.

## Restaurangbevakning

```python
@api.model
def cron_watch_restaurants(self):
    """Logga nya och ändrade restauranger sedan förra körningen."""
```

Markören är `ir.config_parameter` `hr_lunch.restaurant_watch_since`, satt till
`now()` vid varje körning. Nya restauranger (`create_date > since`) och
ändrade (`write_date > since`, `create_date <= since`) postas som ett
chattmeddelande på respektive restaurang — inte ett samlat meddelande, för
det ska gå att se historiken per restaurang.

Första körningen sätter bara markören: annars loggas hela katalogen som "ny".

## Vad som tas bort och varför

| Metod | Varför den försvinner |
|---|---|
| `daily_procedure()` | Nollställde röster. Nu stängs sessionen i stället. |
| `clear_all()` | `unlink()` på alla rader. Historiken är poängen. |
| `clear_all_votes()` | Bara ett menyval runt `clear_all()`. |
| `add_to_winner_history()` | Historiken skrivs av `action_close()`. |

`clear_self_vote()` finns kvar: att ångra sin egen röst samma dag är rimligt
och raderar inget någon annan ser.

## Vad som INTE ändras

`voter_amount`, `daily_rest`, `daily_winner_rest` byter datakälla från "alla
röster" till "dagens session". Fälten och deras semantik är desamma — det är
bara raderna som räknas som ändras, och de är färre.
