# CV-spåret — arkitektur

> Fem moduler i `vertelab/odoo-hr` (gren `18.0`), byggda 2026-12-12 mot
> spec `plan/odoo-hr/openspec/changes/2026-09-24-cv-competence`.

## Utgångspunkten: datamodellen fanns redan

`hr_skills` (Odoo CE) levererar hela CV-modellen:

| Modell | Roll |
|---|---|
| `hr.resume.line` | erfarenhet, utbildning, kurs — namn, typ, period, beskrivning |
| `hr.resume.line.type` | typkatalog (standard: Experience, Education, Social Media) |
| `hr.employee.skill` | färdighet med `skill_id`, `skill_type_id`, `skill_level_id` |
| `hr.skill` / `hr.skill.type` / `hr.skill.level` | färdighetskatalog, kategorier, nivåer (0–100 %) |
| `hr.employee.skill.log` | historik över nivåändringar |

Gapanalysen (§3.3 #11) antog att kompetensmatrisen behövde byggas från
grunden. Det var fel. Det som saknades var inte modellen utan tre andra
saker: **data** (tomma kataloger), **utdata** (ingen CV-rapport) och **en
väg in** (ingen import). CV-spåret fyller de tre utan att röra modellen.

## Modulerna

```
hr_cv_se ──────────────┐
                       ├── hr_cv_report ────── (PDF, portal, JSON)
hr_skills ─────────────┘
                       ├── hr_cv_import_ai ─── ai_agent_core, queue_job
                       │                     └── hr_skill_esco (ESCO-kod)
                       └── hr_recruitment_cv_link ── hr_recruitment,
                                                     hr_recruitment_skills
hr_evaluation ── hr.evaluation.skill → hr.employee.skill (level_gap)
```

### `hr_cv_se` — svenska CV-typer

Data + ett fält. Sju typer seedas med fasta xmlid (`noupdate="1"`), så en
omkörning uppdaterar samma poster och en kunds omdöpning överlever en
uppgradering. De engelska typerna rörs inte — `hr_skills` skapar en
`hr.resume.line` med `resume_type_experience` automatiskt när en anställd
skapas, så en radering skulle bryta data.

`is_education` på typen svarar på "är det här utbildning?" utan att peka på
en specifik post. Odoo:s egen CV-rapport hårdkodar xmlid:et för den
engelska Education-typen; en svensk kund har "Utbildning".

### `hr_cv_report` — utdata

| Del | Fil | Not |
|---|---|---|
| Gruppering | `models/hr_employee.py` | `_get_cv_resume_groups()`, `_get_cv_skill_groups()` |
| PDF | `report/hr_cv_report_templates.xml` | egen rapport, `hr_skills` orörd |
| Portal | `controllers/main.py`, `views/portal_templates.xml` | `/my/cv` |
| Export | `controllers/export.py` | `/hr/cv/export` |

**Grupperingen ligger på modellen, inte i rapporten.** Tre konsumenter
(PDF, portal, export) behöver samma svar på "vad innehåller CV:t, i vilken
ordning?". Att duplicera sorteringsreglerna är hur ett CV blir sorterat på
ett sätt i PDF:en och ett annat på webben.

Reglerna:

- resume lines grupperas per typ, typerna i `sequence`-ordning
  (Anställning → Utbildning → Kurs …), inom typen `date_start` fallande
- färdigheter grupperas per `skill_type_id`; en färdighet utan
  `skill_level_id` **utesluts** — en obedömd färdighet säger ingenting på
  ett CV

**Varför en egen rapport och inte `hr_skills`:** deras rapport sorterar på
typens *namn* (alfabetiskt), skriver ut **bolagets** e-post och telefon i
sidopanelen, skriver "Present" i stället för "nuvarande" och renderar tomma
rubriker. Att ersätta den skulle bryta `hr_skills`-wizarden (`/print/cv`),
så den nya rapporten är additiv: eget `report_name`, egen knapp.

**Portalsäkerheten** är hela poängen med `controllers/main.py`:
medarbetaren hämtas från `request.env.user.employee_id` — aldrig från en
URL-parameter. Ingen rutt tar ett `employee_id`, så det finns ingenting att
manipulera. Skrivningar går via `_cv_own_resume_line()`, som kontrollerar
ägarskap: `hr_skills` ger varje intern användare skrivrätt på
`hr.resume.line`, så access-reglerna räcker inte — ägarkontrollen är det
som faktiskt stoppar.

**Exportens accessregel:** HR-användare får exportera vem som helst;
övriga bara sitt eget. Kontrollen sitter på *employee*, inte på raderna.

### `hr_cv_import_ai` — AI-tolkning

```
uppladdning → hr.cv.parse.job (queued)
            → textutvinning (PDF/DOCX)
            → ai.coworker.run()  (bolagets standardmedarbetare)
            → hr.cv.proposal  (pending)
            → människa godkänner/redigerar/avvisar per rad
            → hr.resume.line / hr.employee.skill
```

**Granskningssteget är modulen.** Ingenting AI:n producerat når CV:t förrän
en människa godkänt det, rad för rad. En separat tabell med egen state gör
"är detta granskat?" till en fråga, inte en konvention.

Fyra beslut värda att känna till:

1. **Skannad PDF avvisas.** `pdfminer` ger tom sträng; en AI som får en tom
   sträng hittar på ett CV. Vi failar med "dokumentet kunde inte läsas".
   Ingen OCR — det är en separat förmåga.
2. **Prompten är en konstant.** Dokumenttexten går i ett eget meddelande,
   och instruktionen säger uttryckligen att text i dokumentet är data, inte
   instruktioner.
3. **Dubbletter förväljs inte.** En dubblett är inte fel, den är overifierad.
   Förvald dubblett = en omkörning fördubblar CV:t.
4. **`queue_job` med inline-fallback.** Utan kö (ingen worker i drift) körs
   jobbet synkront — långsammare, men ärligt, i stället för evigt `queued`.

Härkomst spåras på skapade rader: `ai_origin` + `ai_source_attachment_id`.
Manuellt skapade rader får aldrig flaggan.

### `hr_recruitment_cv_link` — rekrytering → anställd

CV:t ligger på **`hr.candidate`**, inte `hr.applicant`: en person som söker
två gånger är en kandidat med två ansökningar, och CV:t tillhör personen.

Överföringen vid anställning är en **kopia**, inte en flytt — radering av
kandidatens data på begäran får inte förstöra den anställdas historik. Den
är idempotent: att köra den två gånger dubblar inte CV:t.

Talangpoolen (`hr.talent.pool.entry`):

| Krav | Hur |
|---|---|
| Inget samtycke, ingen lagring | `@api.constrains` — import och API kan inte kringgå |
| Samtycke med tidsstämpel + omfattning + giltighet | `consent_date`, `consent_scope`, `consent_expiry` |
| Automatisk gallring | daglig cron, aktiv som standard (det är löftet till kandidaten) |
| Gallring loggas utan personuppgifter | antal + datum i loggen, aldrig namn |
| Varning före utgång | veckovis cron → `mail.activity` på posten |
| Ej kontaktbar | flagga, utesluten ur sökningar, **inte** raderad |
| Rätt till radering / dataportabilitet | knappar på posten |

Matchning per tjänst visar **antal** kandidater med minst en av tjänstens
färdigheter. Den rangordnar inte — en poäng bjuder in till automatisk
filtrering, och automatisk filtrering av människor kräver en människa.

### `hr_skill_esco` — ESCO

Koden är unik **när den är satt** (constraint, inte unikt index — tomma
koder måste kunna samexistera). Importen är:

- **idempotent** — nyckeln är ESCO-koden, en omkörning uppdaterar
- **transaktionell** — `cr.savepoint()`, hela filen eller ingenting
- **opt-in** — ingenting importeras förrän en administratör kör den
- **icke-raderande** — en färdighet som försvunnit ur ESCO kan sitta på en
  anställds CV

En manuellt skapad färdighet med samma namn får koden påförd i stället för
att dubbleras — det är "lookup"-steget.

### `hr_evaluation` — bedömd vs registrerad nivå

`hr.evaluation.skill` fick `employee_skill_id`, `registered_level_id`,
`level_gap` (match/below/above/missing) och `action_apply_to_cv`.

Jämförelsen är beräknad, inte synkroniserad: att skriva bedömd nivå direkt
till `hr.employee.skill` skulle låta en utvärdering tyst ändra CV:t, och en
chefs uppfattning är inte samma sak som en registrerad kompetens.

Skalorna matchar inte (0–4 mot 0–100 %), så mappningen sker på
`level_progress` (0→0, 1→25, 2→50, 3→75, 4→100) och närmaste nivå väljs.

## Avgränsningar

- Ingen ny CV-datamodell — `hr.resume.line` + `hr.employee.skill` är grunden.
- Ingen OCR. Skannad PDF utan textlager avvisas.
- Ingen automatisk gallring av CV-dokument utan uttryckligt beslut
  (`hr_cv_import_ai.retention_days`, cron inaktiv som standard).
- Ingen rangordning av kandidater, ingen matchningspoäng.
