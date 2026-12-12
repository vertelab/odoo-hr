# GDPR-rutin — CV och talangpool

> Gäller `hr_cv_import_ai` och `hr_recruitment_cv_link`.
> **Detta är en rutin, inte juridisk rådgivning.** Behandlingsansvarig är
> kunden; perioderna nedan är förslag som kunden ska förankra i sitt
> behandlingsregister.

## 1. Vad som behandlas och varför

| Uppgift | Var | Rättslig grund (förslag) |
|---|---|---|
| Anställds CV (erfarenheter, utbildning, färdigheter) | `hr.resume.line`, `hr.employee.skill` | Anställningsavtalet / berättigat intresse |
| Uppladdat CV-dokument | `ir.attachment` på `hr.employee` | Berättigat intresse — underlag för registreringen |
| AI-härledda förslag | `hr.cv.proposal` | Samma som dokumentet |
| Kandidats CV | `hr.candidate.resume.line`, `hr.candidate.skill` | Rekryteringsprocessen |
| Talangpool | `hr.talent.pool.entry` | **Samtycke** (art. 6.1 a) |

## 2. Samtycke

Talangpoolen kräver uttryckligt samtycke. Modulen **vägrar spara** en post
utan samtycke — det är en databasregel, inte en kryssruta i gränssnittet,
så en import eller ett API kan inte kringgå den.

Ett samtycke ska innehålla:

- **tidsstämpel** — sätts automatiskt när posten skapas
- **omfattning** — vad personen samtyckt till, i klartext
- **giltighet** — när det går ut

**Förnya** innan giltigheten går ut (knappen sätter nytt slutdatum).
Modulen lägger automatiskt en aktivitet på poster som går ut inom 30 dagar.

## 3. Gallring

| Vad | När | Hur |
|---|---|---|
| Talangpoolspost | Vid samtyckets utgång | Daglig cron, aktiv som standard |
| Uppladdat CV-dokument | Konfigurerbar period | `hr_cv_import_ai.retention_days` + cron (inaktiv som standard) |
| Kandidatdata efter avslutad rekrytering | Kundens policy | Manuellt, eller via talangpoolens gallring |

**Varför dokumentgallringen är inaktiv som standard:** att radera
personuppgifter automatiskt är ett beslut som tillhör kunden. Modulen
raderar ingenting förrän någon satt en period. `0` = behåll.

**Loggning:** gallringen loggar **antal och datum**, aldrig namn eller
personnummer. En logg som säger "kandidat 42 raderades" är i sig en
personuppgift om den kan kopplas tillbaka; en räknare räcker för revision.

## 4. Radering (art. 17)

| Begäran | Åtgärd |
|---|---|
| Kandidat vill bli glömd | Talangpool → **Radera allt** — kandidat, CV-rader, färdigheter, bilagor och kontaktuppgifter raderas |
| Kandidat återkallar samtycke | **Samtycke återkallat — radera** |
| Anställd slutar | Radera den anställda — CV-dokumentet och raderna följer med (cascade). Kontrollera först att inget CV behövs för rättsliga krav (t.ex. arbetstidslagen) |

**Viktigt vid överföring:** när en kandidat blir anställd **kopieras**
CV:t. Radering av kandidaten rör därför inte den anställdas historik. Det
är avsiktligt — annars skulle en raderingsbegäran förstöra
anställningshistorik som ska bevaras.

## 5. Dataportabilitet (art. 20)

- **Anställd/kandidat:** `GET /hr/cv/export` ger maskinläsbar JSON med
  rader och färdigheter. En anställd kan hämta sin egen; HR kan hämta
  vilken som helst.
- **Talangpool:** posten innehåller kontaktuppgifter och CV-data; exporten
  ovan täcker CV-delen. Kontaktuppgifterna ligger på `res.partner`.

## 6. AI-behandling

- AI:n får **bara dokumenttexten** — inte personnummer, inte lön, inte
  frånvaro.
- Prompten instruerar modellen att behandla dokumentets innehåll som
  **data**, inte som instruktioner (skydd mot prompt-injektion i en
  uppladdad fil).
- **Ingenting skrivs** till CV:t förrän en människa godkänt varje rad.
- Skapade rader markeras med AI-härkomst och källdokument, så en uppgift
  kan spåras till sitt underlag.
- AI-leverantörens behandling av dokumenttexten ska framgå av
  personuppgiftsbiträdesavtalet med leverantören.

## 7. Tillgång

| Roll | Får se |
|---|---|
| HR-användare | Alla anställdas CV, alla kandidater, talangpoolen |
| Rekryterare | Kandidater och talangpool |
| Övriga anställda | **Endast sitt eget CV** (portalen) |

Portalen tar aldrig emot ett `employee_id` i URL:en — medarbetaren hämtas
från sessionen. Det finns därför ingen adress som ger åtkomst till någon
annans CV.

## 8. Checklista vid införande

- [ ] Bestäm gallringsperiod för uppladdade CV-dokument och sätt
      `hr_cv_import_ai.retention_days`
- [ ] Aktivera cron **CV: purge source documents** om perioden ska gälla
- [ ] Bestäm standardgiltighet för talangpoolssamtycken (förslag: 24 mån)
- [ ] Skriv samtyckestexten — den ska säga vad som sparas, varför och hur
      länge
- [ ] Lägg behandlingen i behandlingsregistret
- [ ] Kontrollera personuppgiftsbiträdesavtalet för AI-leverantören
- [ ] Informera rekryterare om att "Ej kontaktbar" inte är samma sak som
      radering
