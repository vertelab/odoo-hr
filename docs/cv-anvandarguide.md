# Användarguide — CV, uppladdning och talangpool

> Gäller modulerna `hr_cv_se`, `hr_cv_report`, `hr_cv_import_ai` och
> `hr_recruitment_cv_link`.

## 1. Fylla i ett CV

### Som HR-användare

1. Öppna **Personal → Anställda** och välj personen.
2. Fliken **Resume** (från `hr_skills`) har två kolumner:
   - **Resume** — erfarenheter, utbildningar, kurser
   - **Skills** — färdigheter med nivå
3. Lägg till en rad: välj **typ** (Anställning, Utbildning, Certifiering,
   Kurs, Uppdrag, Ideellt arbete, Publikationer), namn på arbetsgivare eller
   skola, period och beskrivning.
   - Lämna **Till** tomt för pågående — CV:t skriver "nuvarande".
   - Namnet är arbetsgivaren/skolan. Befattningen hör i beskrivningen.
4. Färdigheter: välj typ först, sedan färdighet och nivå. En färdighet
   **utan nivå syns inte på CV:t** — nivån är det som gör den till en
   kompetens.

### Som medarbetare (portalen)

1. Logga in på portalen och välj **Mitt CV**.
2. Lägg till, ändra och ta bort egna rader och färdigheter direkt på sidan.
3. **Skriv ut CV** ger samma PDF som HR ser.

Du ser bara ditt eget CV. Det finns ingen adress som pekar på någon annans.

## 2. Skriva ut CV

- **HR:** knappen **Skriv ut CV** i formulärets huvud (ovanför fliken).
- **Medarbetare:** **Skriv ut CV** på portalsidan.
- **Integration:** `GET /hr/cv/export?employee_id=42` ger JSON. HR får
  hämta vem som helst; övriga bara sin egen (403 annars). Utan
  `employee_id` exporteras den inloggades CV.

PDF:en innehåller namn, befattning, avdelning, e-post och telefon, sedan
raderna grupperade per typ i svensk ordning (anställning och utbildning
först) och sist färdigheterna per typ. Tomma sektioner utelämnas; ett helt
tomt CV säger det i klartext.

## 3. Ladda upp ett CV för AI-tolkning

1. Öppna den anställda och fliken **Resume**.
2. **Ladda upp CV för AI-tolkning** → välj PDF eller DOCX → **Tolka**.
3. Tolkningen körs i bakgrunden. Statusen syns på fliken
   (Köad / Pågår / Klar / Misslyckad). Vid fel visas orsaken.
4. När den är klar: **Granska CV-förslag**. Varje förslag är en rad:

   | Markering | Betydelse |
   |---|---|
   | **Möjlig dubblett** | Samma namn och överlappande period finns redan. Förvald **av**. |
   | **Typen kunde inte matchas** | AI:n kunde inte avgöra typen. Välj typ, då kan raden godkännas. |
   | **Nytt i katalogen** (färdighet) | Färdigheten finns inte i `hr.skill`. Välj nivå — nivån avgör vilken typ den skapas i. |

5. **Godkänn** per rad, eller **Avvisa**. Du kan redigera namn, typ, datum
   och beskrivning innan du godkänner — det är de redigerade värdena som
   skrivs.
6. Först när du godkänt skapas raderna. AI:n skriver aldrig själv.

**Skannad PDF utan textlager** kan inte tolkas. Modulen säger det tydligt i
stället för att gissa. Ladda upp originalfilen.

### Vad som sparas

- Dokumentet sparas som bilaga på den anställda och raderas med dem.
- Skapade rader markeras som AI-härkomst med referens till dokumentet.
- Gallringsperiod för dokument: sätt `hr_cv_import_ai.retention_days` och
  aktivera cron **CV: purge source documents**. Inaktiv som standard —
  radering av personuppgifter är kundens beslut.

## 4. Rekrytering → anställd

### CV på kandidaten

Öppna **Rekrytering → Kandidater** och fliken **CV**. Där ligger
kandidatens rader. De kan fyllas i manuellt eller komma från en
AI-tolkning av bilagan.

### Vid anställning

När du anställer en kandidat erbjuds överföringen:

- **CV-data finns** → överför direkt (**Överför CV**).
- **Bara en bilaga** → **Tolka bilaga först**, granska förslagen, överför
  sedan.

Överföringen kopierar — kandidaten behåller sitt CV tills gallringen tar
den. Poster som redan finns på den anställda hoppas över, så knappen kan
tryckas flera gånger.

## 5. Talangpoolen

**Rekrytering → Talangpool.**

En post får bara sparas om kandidaten samtyckt. Ange:

- **omfattning** — vad de samtyckt till ("CV och kontaktuppgifter för
  framtida tjänster inom teknik")
- **giltighet** — när samtycket går ut

| Åtgärd | Knapp | Effekt |
|---|---|---|
| Kontakta | **Logga kontakt** | Tidsstämpel + räknare |
| Vill inte kontaktas | **Ej kontaktbar** | Utesluts ur sökningar, raderas inte |
| Återkallar samtycke | **Samtycke återkallat — radera** | Posten raderas |
| Vill bli glömd | **Radera allt** | Kandidat, CV och kontaktuppgifter raderas |

**Automatik:** en daglig cron raderar poster vars samtycke gått ut. En
veckovis cron lägger en aktivitet på poster som går ut inom 30 dagar, så
du kan begära förnyelse.

**Matchning:** en tjänst visar antal talangpoolskandidater som har minst en
av tjänstens färdigheter. Klicka på siffran för listan. Tjänster utan
angivna färdigheter matchar ingen — "alla" är ingen matchning.

## 6. ESCO (endast kunder med taxonomikrav)

1. **Personal → Konfiguration → Resume → ESCO-import**.
2. Ladda upp ESCO:s CSV (t.ex. `skills_sv.csv`), ange version och välj
   vilken färdighetstyp importerade färdigheter ska hamna i.
3. **Importera.** Hela filen importeras eller ingenting. En omkörning
   uppdaterar i stället för att dubblera. Ingenting raderas.
4. Befintlig färdighet utan kod: markera den i listan och välj
   **Koppla ESCO-kod**.
