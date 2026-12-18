# HoroscopeGen backend

Flask API behind [horoscopegen.in](https://www.horoscopegen.in). It computes a
horoscope with the Swiss Ephemeris and returns it as JSON, an Excel workbook
or a PDF. Three systems are produced from one birth moment:

| System | What is computed |
|---|---|
| **Vedic** | D1 Rasi, D9 Navamsa, Sripati Bhava, planet table (rasi, nakshatra, pada, lords, retrograde, combust, dignity), Mandi, birth panchangam, Vimshottari dasa / bhukti / antaram |
| **Divisional** | The 16 charts of the Shodasavarga (D1 to D60, Parashara's rules) for the lagna, the planets and Mandi |
| **KP** | KP ayanamsha, Placidus cusps, star / sub / sub-sub lords for cusps and planets, 4-level significators, ruling planets, Vimshottari |
| **ALP** | Akshaya Lagna: birth lagna progressed 30° per 10 years, with rasi and nakshatra-pada period tables |
| **AI tables** | The same horoscope as flat tables, plus derived data (lordships, aspects, dignity, Vimsopaka, Ashtakavarga, yogas, every dasa level to pratyantar, transits and stations, a row of facts per period, what supports and weakens each topic, and where dasa and transit overlap), so an AI assistant can read every fact without working it out. A short `AI_Brief` serves an assistant that cannot load them all. See [AI sheets](#ai-sheets-and-json) |

The horoscope and matching endpoints store nothing: birth details are used for the calculation and discarded.

**Astrologer consultations** are the one exception. With the visitor's consent, a booking (contact details, questions,
birth details, slot) is kept in PostgreSQL and e-mailed to the visitor and the astrologer with the horoscope PDF;
personal data is wiped 90 days after the appointment. Without `DATABASE_URL` those routes answer 503 and the rest
of the API is unchanged. Design, setup (Neon, Brevo, Render), API and test plan:
[docs/ASTROLOGER_BOOKING.md](docs/ASTROLOGER_BOOKING.md). Settings: [.env.example](.env.example).

## Files

| File | Purpose |
|---|---|
| `astro_engine.py` | All calculations. `compute()` is the single source for every output |
| `rulebook.py` | `evaluate(res)`: the rule book. Each rule in `data/rulebook/*.json` that applies to the chart, with the dasa or bhukti that switches it on and whether that period is running, still to come, over, or outside the useful years. Feeds `AI_RuleBook` and `/api/predictions`. See [Rule book](#rule-book) |
| `predictions.py` | `build(res, ai, lang)`: rule-based readings in plain words, no AI model. Fixed templates in `data/predictions/*.json` (English and Tamil) chosen by the facts of the AI tables. Feeds the Predictions sheet, `AI_Predictions`, the PDF section and the `predictions` block. See [Rule-based predictions](#rule-based-predictions) |
| `enrich.py` | `enrich(res)`: derived facts as flat tables for AI readers. A separate step, so `compute()` and the web page are not slowed down |
| `charts.py` | Chart contents and layout shared by web page, Excel and PDF |
| `i18n.py` | Names and labels (en, ta, hi, te, kn, ml, mr, bn, and `bi` = English + Tamil). The marriage labels are kept apart from the report labels, so the labels sent to the web page with each horoscope are unchanged |
| `family_engine.py` | `family(members)`: family reading of 2 to 6 members, in sections A to H. Reads the `compute()` results; changes nothing in `compute()`. See [Family reading](#family-reading) |
| `match_engine.py` | `match(boy, girl)`: marriage matching (porutham) of two people, one row per check. Reads two `compute()` results or two star-only records; changes nothing in `compute()`. See [Marriage matching](#marriage-matching) |
| `excel_generator.py` | Workbook: Summary, Vedic, Divisional Charts, KP, ALP, Dasa, Notes; charts drawn with cells. With the AI block, the `AI_` sheets (29, or 31 when past events were entered) follow Notes. With a marriage match, a Marriage sheet follows Notes and the `AI_Match` sheets close the workbook; `generate_match_excel()` builds the Marriage sheet and the `AI_Match` sheets alone |
| `pdf_generator.py` | PDF with the same content; Noto fonts embedded, text shaped by HarfBuzz. With a marriage match, a Marriage section follows the notes; `generate_match_pdf()` builds that section alone |
| `app.py` | Flask routes, request limits and CORS |
| `booking_db.py` | Booking tables (PostgreSQL via `DATABASE_URL`); the partial unique index that makes double bookings impossible |
| `booking_core.py` | Consultation rules without web or database code: 22 slots a day 09:00–20:00 IST, validation, `.ics` and Google Calendar link, booking tokens, log masking |
| `booking_api.py` | `/api/astrologers`, `/api/bookings` and `/api/admin` routes, registered by `app.py` |
| `notify.py` | Booking e-mails (Brevo or SMTP) sent from an outbox table by a background thread, with retries; retention purge |
| `manage.py` | Commands: `init-db`, `seed`, `list`, `add`, `deactivate`, `forget`, `purge`, `schema` |
| `schema.sql` | The booking tables as SQL (`python manage.py schema`) |
| `fonts/` | Noto Sans fonts (SIL Open Font License, see `fonts/OFL.txt`) |
| `tests/` | `pytest` suite: `test_engine.py` (engine and reports), `test_enrich.py` (AI tables, AI sheets, JSON routes), `test_protection.py` (request limits, body size cap, CORS, bad input), `test_reader.py` (what schema 2 added: dasa levels, faster transits, stations, period facts, topic promise and windows, optional inputs, the brief), `test_bookings.py` (consultations: slots, validation, double bookings, calendar, e-mails, admin, retention; set `TEST_DATABASE_URL` to run it on PostgreSQL), `test_match.py` (marriage matching: the star tables against the published lists, every pair of the 108 padas against a second statement of the rules, pairs worked by hand, the route). `golden_main.json` holds fingerprints of the seven report sheets and of the `/api/horoscope` response, made by `make_golden.py`, so a change to the old output is caught |

## Switches, paid reports and support tickets

**The AI sheets are switched off** (`AI_TABS_ENABLED=false`, the default). No workbook gets an `AI_` sheet, the
Notes sheet says nothing about them, `/api/download/json` answers 404 and `"ai"` in a body is ignored. Everything
below that mentions the AI block, `AI_` sheets or the JSON download applies only with `AI_TABS_ENABLED=true`.
The Predictions sheet no longer has the "Chart basis" column.

**Payments** (Razorpay, INR) are built and switched off (`PAYMENTS_ENABLED=false`): basic horoscope ₹200, horoscope
with Notes and Predictions ₹500, marriage matching ₹200, family reading ₹500. **Support tickets** are at
`POST /api/tickets`. Products, routes, settings and the go-live checklist: [docs/PAYMENTS.md](docs/PAYMENTS.md).

## API

All horoscope endpoints take the same JSON body.

```
POST /api/horoscope          -> JSON (meta, vedic, kp, alp, charts, varga_charts, varga_table, names)
                                add "ai": true to the body to also get the "ai" block
                                "ai": "brief" returns meta and the short AI_Brief table only
                                add "predictions": true to also get the rule-based readings ("predictions" block)
POST /api/download/excel     -> .xlsx (the seven report sheets, Predictions, then the AI_ sheets and AI_Predictions)
POST /api/download/pdf       -> .pdf (with a Predictions section after the notes)
POST /api/download/json      -> .json (meta, vedic, kp, alp, the "ai" block and the "predictions" block), named like the Excel file
                                the three downloads take "predictions": false to leave the readings out
                                with "ai": "brief": meta and the short AI_Brief table only (under 45 KB)
POST /api/predictions        -> JSON: rule-book readings (see Rule book)
POST /api/match              -> JSON: marriage matching of two people (see Marriage matching)
                                add "ai": true to also get the flat AI_Match tables
POST /api/download/match/excel -> .xlsx: the Marriage sheet, then the AI_Match sheets
POST /api/download/match/pdf   -> .pdf: the Marriage section
POST /api/family             -> JSON: family reading of 2 to 6 members (see Family reading)
                                add "ai": true to also get the flat AI_Family tables
POST /api/download/family/excel -> .xlsx: the Family sheets, then the AI_Family sheets
POST /api/download/family/pdf   -> .pdf: the family reading
GET  /api/geocode?q=Chennai  -> place candidates with latitude, longitude, time zone
GET  /health
```

```json
{
  "name": "Sample Native", "dob": "1998-03-06", "tob": "01:37", "pob": "Delhi",
  "lat": 28.6139, "lon": 77.2090,
  "tz": "Asia/Kolkata", "utcOffset": null,
  "ayanamsha": "lahiri", "node": "mean", "gender": "",
  "lang": "en", "chartStyle": "south"
}
```

- `lat` / `lon`: decimal degrees, east and north positive. If omitted, `pob` is
  looked up; an unknown place is an error (HTTP 400), never a silent default.
- `tz`: IANA zone; historical offsets are applied. If omitted it is found from
  the coordinates. `utcOffset` (hours) overrides it.
- `ayanamsha`: `lahiri`, `kp`, `raman`, `yukteshwar` (Vedic and ALP sections;
  the KP section always uses the KP ayanamsha).
- `node`: `mean` or `true`. `chartStyle`: `south` or `north`.
- `gotra`: optional, free text (e.g. `"Kaundinya"`; common spellings are
  accepted). Used only to show the root rishi (`data/gotra_rishi.json`); when
  it is blank nothing about it is shown. The answer always carries
  `saptarishi` (the Saptarishi Samvat year and the gotra lookup) and
  `saptarishi_view` (the same, as label / value rows in the report language).
  See `saptarishi.py` for the era formula.
- `ai`: optional. On `/api/horoscope`, `true` adds the `ai` block; without it
  the response is exactly as before. `"brief"`, on `/api/horoscope` and
  `/api/download/json`, returns `meta` and `ai.brief` (the rows of `AI_Brief`)
  and nothing else: small enough to paste into a chat.

Optional inputs for the AI block. A reading needs none of them; they are what
only the user knows. They change nothing unless the AI block is asked for,
they are checked (a bad value is HTTP 400) and nothing is stored.

```json
{
  "tobUncertaintyMin": 5,
  "life": {
    "marital_status": "married", "marriage_year": 2012,
    "children_count": 1, "first_child_birth_year": 2014,
    "elder_siblings": 0, "younger_siblings": 1,
    "work_type": "employed", "lives_abroad": false,
    "events": [{"type": "marriage", "year": 2012}, {"type": "job change", "year": 2023}]
  }
}
```

- `tobUncertaintyMin`: 0 to 120, how many minutes the birth time may be off.
  It is repeated in `AI_Facts` and sets `lagna_uncertain_for_stated_accuracy`
  in `AI_VargaLagnas`.
- `life`: every field optional. `marital_status`: `single`, `married`, `other`.
  `work_type`: `employed`, `self-employed`, `business`, `student`, `homemaker`,
  `retired`, `not working`. Counts are 0 to 20. `events`: at most 10, each a
  `type` (`marriage`, `child born`, `job change`, `own business started`,
  `moved abroad`, `returned from abroad`, `home bought`, `higher study`) and a
  `year` between the birth year and the report year. They go into
  `AI_LifeFacts` and `AI_LifeEvents` as entered, and `AI_EventCheck` shows the
  periods and transits of each event's year.

### Limits

The website calls this API from the visitor's browser, so the address and
every request can be seen in the browser's Network tab, and the source is
public. Nothing here depends on either being hidden. What protects the
service is that each visitor can only ask for so much:

| What | Limit | Counted |
|---|---|---|
| `POST /api/horoscope` | 30 a minute, 300 an hour | per visitor |
| `POST /api/download/excel`, `pdf`, `json`, `match/excel`, `match/pdf`, `family/excel`, `family/pdf` | 10 a minute, 100 an hour, all together | per visitor |
| `POST /api/family` | 6 a minute, 60 an hour (one request computes up to six horoscopes) | per visitor |
| `POST /api/match` | 15 a minute, 150 an hour (one match computes two horoscopes) | per visitor |
| `GET /api/geocode` | 20 a minute, 200 an hour | per visitor |
| Any other route | 120 a minute | per visitor |
| `/health`, `/api/ping` | none | |
| Place look-ups sent to OpenStreetMap (a search, or a horoscope without `lat` / `lon`) | 60 a minute | all visitors together |
| Request body | 64 KB | per request |

- Over a limit the answer is HTTP 429 with `{"error": "..."}` and a
  `Retry-After` header (seconds). An oversized body is HTTP 413. Every error,
  including 404 and 405, has the same `{"error": "..."}` shape.
- A visitor is an IP address (an IPv6 visitor is the /64 network). People
  behind one shared address, such as an office, share its limits. The address
  is used only to count, in memory; it is not logged or stored.
- The address is read from the `CF-Connecting-IP` header, which Render's
  Cloudflare front sets. Without that header the first address in
  `X-Forwarded-For` is used, then the connecting address.
- The counts live in the memory of the one gunicorn worker. They start again
  when the service restarts, and with more than one worker each would count
  separately.
- These limits stop one address from keeping the server busy. They do not
  stop a flood from many addresses at once; that needs a service in front of
  the API, such as a CDN or firewall.
- CORS lets only the website's own addresses read the answers from a browser.
  It does not stop a script calling the API directly, which is why the limits
  above do not rely on it.

## Rule book

`data/rulebook/` holds 24 rule files (property, 2nd and 12th lord placement,
retrograde planets, Rahu and Ketu, own-sign and exalted planets, dusthana
planets, Saturn, Saturn and the career, education, job timing, marriage
selection and more). The texts are paraphrased rules; the files carry no
source or author fields.
`rulebook.py` turns the rules that can be decided from the chart into tests
(about 110) and evaluates them:

```
POST /api/predictions   (same body as /api/horoscope)
-> {"meta": {...}, "columns": [...], "predictions": [rows], "summary": "text by topic", "note": "..."}
```

Each row: `rule_id`, `ruleset`, `topic`, `rule`, `tone` (favourable, mixed,
challenging), `finding`, `basis` (the chart facts), `period_lords`, `status`
and `window`. `status` is `running now`, `upcoming`, `past`, `dormant` (every
period of those lords starts after age 75 or lies outside the rule's age
range) or `always` (not tied to a period). The same rows are the `AI_RuleBook`
sheet, where the column is named `status_at_report_date`.

Principles the evaluator keeps: a yoga or dosha acts only in the dasa or
bhukti of a planet that carries it; Rahu and Ketu give the results of their
sign lord and star lord; retrograde reverses (debilitated + retrograde gives
an exalted result, Jupiter's aspect or a node link changes that); a planet in
the 6th, 8th or 12th is not "hidden" when the house lord is strong.

Left out on purpose: anything about death, length of life or the manner of
passing (the files have these removed and a test guards it), and rules meant
for an astrologer only (intimacy, conduct, health diagnoses, second-marriage
counts). Transit rules and rules that need two charts (property in the
spouse's name, matching) are kept in the files as reference but are not
evaluated yet.

## Rule-based predictions

`predictions.py` turns the facts already worked out by `enrich()` (and the
rule book) into readings in plain words. No AI model and no outside service
is called: every line is a fixed template from `data/predictions/*.json`,
picked by chart facts, so the same birth details and report moment always
give the same text. Sections, in order:

| Section | What it says |
|---|---|
| Summary | 6 to 8 lines: lagna, Moon and star; the two strongest life areas and the one needing most effort; the running dasa and bhukti; the next notable window; Sade Sati; the key yoga |
| Personality | lagna (12), Moon sign (12), birth star (27), navamsa pada lord, gana, yoni, nadi, lagna lord's house (12), paksha, tithi group, weekday, birth yoga (27), karana (11) |
| Strengths | exalted, own-sign, moolatrikona, debilitated (with neecha bhanga) and vargottama planets; the 3 strongest and 3 weakest houses by SAV bindus |
| Yogas and doshas | every yoga `AI_Yogas` finds, what it gives and the period that carries it; Kuja dosha, Kala Sarpa, Kemadruma, Guru-Chandala in calm words with "consider the full chart and matching" |
| Life areas | 13 areas of `enrich.TOPICS`: promise level from `AI_TopicPromise` (strong from 0.65, moderate from 0.45), the main house lord, the significator, the varga lagna lord, the rule-book rows, the next 3 windows. Career fields (10th lord, planets in the 10th, D10 lagna lord, amatyakaraka), job or business; marriage periods (7th lord, Venus, Rahu bhuktis at ages 21-35) and partner indications; children periods (5th lord, Jupiter bhuktis at ages 23-40) |
| Current period | running dasa, bhukti and antaram: houses ruled and occupied, functional nature, dignity, star lord; the next two bhuktis |
| Transits | Saturn, Jupiter, Rahu and Ketu from the Moon now and for 24 months (48 templates), softened when the sign has 4 or more own bindus; Sade Sati phases; Jupiter-Saturn double transit |
| Month calendar | the next 12 months rated by a counted rule printed with the report (`CAL_*` in `predictions.py`) |
| Remedies | generic and optional (day, deity, colour, charity, prayer) for the running dasa lord and the weakest functional benefic; no gemstones, no paid rituals. `SHOW_REMEDIES` switches the section off |

Every row carries `basis`, the chart facts that chose the template (English),
and each section ends with the disclaimer. Below age 18 no career, business,
marriage or children rows are made. Nothing about death, length of life or
health is written: every row is checked against `rulebook.BANNED` and
`predictions.HEALTH`, and `tests/test_predictions.py` scans the templates and
the rows of sample charts. Text is English or Tamil; other languages get
English text with names in their own script. Rule-book findings are English
only (a Tamil report marks them).

## AI sheets and JSON

The picture sheets are laid out for a human eye. For an AI assistant the
workbook also carries sheets named `AI_...`, placed after Notes, and the
same tables are in the `ai` block of the JSON file. Give either file to an
assistant and it can read the facts directly. The schema is
`horoscopegen-ai/2`; it only adds to schema 1 (new sheets, and new columns at
the end of old sheets).

An assistant should start with `AI_Brief`, judge a period from its row in
`AI_PeriodFacts`, take the promise of a topic from `AI_TopicPromise` and the
timing from `AI_TopicWindows`, and rule-based readings with their periods from
`AI_RuleBook`. Counts, scores, windows and rules are rule-based aids, not
certainties.

Rules the AI sheets keep:

- one table per sheet from A1, header in row 1, one fact per cell;
- values only: no merged cells, no formulas, no colour that carries meaning;
- always in English (the engine's names for signs, nakshatras and planets),
  whatever language the report is in;
- angles as decimal degrees (6 places) with a text column beside them; dates
  as real Excel dates, shown as `yyyy-mm-dd hh:mm:ss`;
- `*_local` moments are clock time at the birth place with the UTC offset in
  force at birth; `*_utc` moments are UTC;
- no status column: periods carry start and end dates to compare with today;
- an empty cell means "does not apply" or "could not be computed", and
  `AI_ReadMe` says which;
- nothing about length of life.

| Sheet | One row per | Holds |
|---|---|---|
| `AI_ReadMe` | line | What the sheets are, defaults (whole-sign houses, the Vedic dasa table), warnings (KP is separate; status labels go stale), what is not in the file, every rule, every column |
| `AI_Brief` | line | Start here: a short copy of the other sheets (birth facts, planets, houses, yogas, what runs on the report date, and per topic the promise counts and next windows); each line names its source sheet |
| `AI_Facts` | key | Birth details and settings as separate values |
| `AI_LifeFacts` | key | What the user chose to enter about their life, or `not given`; not computed |
| `AI_LifeEvents` | event | Past events the user entered (kind and year); present only when one was entered |
| `AI_Planets` | lagna, planet, Mandi | Position, the three house systems side by side, dignity, lordship, aspects, conjunctions, strength, bindus |
| `AI_Houses` | house | Sign, lord, occupants, aspects, bindus, KP cusp |
| `AI_Pairs` | pair of planets | Conjunction, separation, aspect, exchange, friendship each way, planetary war |
| `AI_Vargas` | point x chart | Sign, degree inside the chart, house, dignity in each of the 16 charts |
| `AI_VargaLagnas` | chart | Lagna, its lord, and how many seconds the birth time can move before that lagna changes |
| `AI_Strength` | planet | Four Vimsopaka figures and the dignity points behind them |
| `AI_Ashtakavarga` | planet x sign | Bhinnashtakavarga and Sarvashtakavarga by sign and house |
| `AI_Yogas` | yoga checked | Found, cancelled or not found, with the rule as applied |
| `AI_DasaPeriods` | dasa | 1st level: dates and the state of the dasa lord |
| `AI_Dasa` | bhukti | Dates and the state of the dasa lord and bhukti lord |
| `AI_Antaram` | antaram | 3rd level for the whole life |
| `AI_Pratyantar` | pratyantar | 4th level, from 1 year before the report date to 10 years after |
| `AI_PeriodFacts` | bhukti, antaram | Every fact about the lord of that period on one row: lordship, placement, dignity, strength, D9 and D10 dignity, star lord, relation to the dasa lord, tara, yogas, topics it is tied to |
| `AI_Transits` | sign entry | Saturn, Jupiter, Rahu, Ketu from birth to 10 years ahead, with houses, bindus, labels, the houses aspected and the natal points touched |
| `AI_TransitsFast` | sign entry | Mars (2 years back to 10 ahead) and the Sun, Mercury, Venus (1 back to 2 ahead), same columns |
| `AI_Stations` | station | Retrograde and direct stations of Mars, Jupiter, Saturn, 1 year back to 10 ahead |
| `AI_TransitNow` | planet | Positions on the report date |
| `AI_SadeSati` | span | Sade sati cycles and phases with retrograde breaks |
| `AI_DoubleTransit` | span | Houses reached by both Jupiter and Saturn (modern method) |
| `AI_TopicMap` | topic | Where to look for each common question |
| `AI_TopicFacts` | topic x fact | The facts of this chart for each topic |
| `AI_TopicPromise` | topic x test | The fixed tests that support or weaken a topic in this chart, with the two counts; rule-based, not a prediction |
| `AI_TopicScores` | bhukti x topic | Rule-based relevance, not a prediction, with its rank within the topic |
| `AI_TopicWindows` | topic x span | Spans of the next 10 years in which two or more of the layers bhukti, antaram, Jupiter and Saturn agree; rule-based overlap, not a prediction |
| `AI_RuleBook` | rule | Rules from the rule book that apply to this chart: finding, the chart facts behind it, the period lords, and the status of those periods at the report date (see [Rule book](#rule-book)) |
| `AI_EventCheck` | event x bhukti | For each past event entered: the bhuktis of that year, their score for the matching topic, and where Jupiter and Saturn were; present only when an event was entered |

In Python: `ai = enrich(compute(...), extras=None)`; `ai['tables'][sheet]` is a list of
rows keyed by column name, `ai['columns'][sheet]` explains the columns and
`ai['rules']` lists the rule and variant used for each derived value (also
printed on the Notes sheet). `generate_excel(res, lang, ai=ai)` adds the
sheets; without `ai` the workbook is the seven report sheets only. `extras`
carries the optional inputs (`tob_uncertainty_min`, `coordinates_source`,
`life`); `enrich.clean_extras` checks them.

## Marriage matching

`POST /api/match` compares two people and returns one row per check. Nothing
is stored.

```json
{
  "mode": "full",
  "boy":  {"name": "…", "dob": "1998-03-06", "tob": "01:37", "pob": "Delhi", "lat": 28.6139, "lon": 77.2090},
  "girl": {"name": "…", "dob": "2000-07-15", "tob": "14:20", "pob": "Chennai", "lat": 13.0827, "lon": 80.2707},
  "ayanamsha": "lahiri", "node": "mean", "lang": "en", "chartStyle": "south"
}
```

- `mode` `"full"` (the default): each person holds birth details as for
  `/api/horoscope`; the name may be left out. The settings (`ayanamsha`,
  `node`, `lang`, `chartStyle`) are given once and apply to both.
- `mode` `"star"`: for families who know only the star and the rasi. Each
  person is `{"nakshatra": 1-27 or its name, "pada": 1-4, "rasi": 1-12 or its
  name}`. The pada may be left out; the rasi is needed only for a star that
  lies in two rasis when the pada is not given. A record that cannot be true
  (Rohini in Mesha) is HTTP 400.
- Either person may also hold an optional `gotra` (both modes). It is shown
  with its root rishi, and "Same gotra: Yes/No" when both are given; it is
  information only and changes no row, count or result of the match. The
  answer then has `saptarishi` (the two gotras and `same`) and
  `saptarishi_view` (the gotra rows and the Arundhati note, in the language
  of the result).
- The answer: `persons`, `settings`, `rows`, `summary`, `windows`, `rules`, `table_sources`,
  `not_included`, and in full mode `charts` (the rasi and navamsa chart of
  each, for the page to draw side by side).

Every row has `key`, `group`, `name`, `boy_value`, `girl_value`, `result`,
`points`, `max_points`, `rule_applied`, `exception_applied`, `note`.
`result` is `matched`, `medium`, `not matched`, `not applicable` (the rule
does not arise for this pair, or a fact it needs was not given) or
`information` (a fact with no rule of comparison).

| Group | Rows |
|---|---|
| A. Ten poruthams (Tamil tradition) | Dinam, Ganam, Mahendram, Stree Deergham, Yoni, Rasi, Rasi Adhipathi, Vasiyam, Rajju, Vedhai; then Nadi and Vriksha |
| B. Star rules | Tara of each star counted from the other, Vadha (7th star), Vainasika (22nd star), Vainasika pada (the 4th pada of the 22nd star, the 88th pada), the 27th star, the same star, the same rasi |
| C. Ashtakoota, 36 points | Varna 1, Vashya 2, Tara 3, Yoni 4, Graha Maitri 5, Gana 6, Bhakoot 7, Nadi 8 |
| D. Chart checks (full mode only) | Kuja dosha from the lagna, the Moon and Venus; seven exceptions, each its own row; Kuja dosha in both charts, before and after the exceptions; Rahu and Ketu in 1, 2, 7, 8; three Kalathra rows (planets in the 7th, the 7th lord, Venus); Papa samyam as a plain count and weighted by reference; Punarpoo; Kala Sarpa; the two lagnas; the 7th lords; navamsa; Venus and Mars across the charts; the 5th house and Jupiter |
| E. Timing and KP (full mode only) | Dasa sandhi; the dasas running together; the sub lord of the 7th cusp in KP and whether it signifies 2, 7 or 11; the overlap of the two horoscopes' Marriage windows |

What the rows keep to:

- Counts run from the girl's star or rasi to the boy's, the starting one
  counted as 1, unless the rule names the other direction.
- A row states the rule and the result. Nothing says what a result is
  believed to bring, nothing is said about length of life, and there is no
  remedy and no verdict on the marriage. The summary is counts only: the
  results per group, the ten poruthams, the Ashtakoota points, and which of
  Rajju, Dinam, Ganam, Yoni and Rasi are not matched.
- An exception (for example "one lord for both rasis" for Bhakoot, or "the
  same star with different padas" for Nadi) is named in `exception_applied`
  and never changes a result or the points.
- The rule and the variant behind every row are in `match_engine.MATCH_RULES`
  and in `rules` of the answer.
- Groups D and E need the birth details of both: in star mode their rows are
  `not applicable`. Only four of their checks compare the two charts by a
  rule (Kuja dosha in both charts, Rahu and Ketu, Papa samyam, dasa sandhi);
  the rest state facts with the result `information`, because no single
  published rule exists for them.
- `"sandhiMonths"` in the request (1 to 36, default 12) sets how close a
  change of mahadasa of one must be to a change of the other to count as
  dasa sandhi. Changes up to 30 years ahead are compared, as moments in UTC.
- `windows` in the answer lists every span of the next 10 years in which a
  Marriage window of the boy's horoscope (`AI_TopicWindows`) overlaps one of
  the girl's, in UTC. Rule-based overlap, not a prediction.
- `"kujaHouses"` in the request chooses the places of Mars that count:
  `"south"` (2, 4, 7, 8, 12, the default), `"north"` (1, 4, 7, 8, 12) or
  `"all"` (1, 2, 4, 7, 8, 12, the set `AI_Yogas` uses).

The tables differ between almanacs. `match_engine.TABLE_SOURCES` (and
`table_sources` in the answer) says for each table whether it was checked
against a published page, where published pages disagree and which variant
is used, and what was written from memory. Left out: Pakshi and Bhutha
porutham (no table could be checked), Ayul porutham and the rules about
particular stars and the in-laws (on purpose).

### Marriage sheet and Marriage section

`POST /api/download/match/excel` and `/api/download/match/pdf` take the same
body as `/api/match` and return the match as a file named
`HoroscopeGen_Match_<boy>_<girl>`.

- **Workbook**: one sheet named Marriage (the two people, their rasi charts
  side by side, the summary of counts, the rows of each group, the first 12
  overlapping marriage windows, the settings, the rules, where the tables
  were checked, what is not included), then six flat sheets for AI readers.
- **PDF**: the same content as one Marriage section.
- In star mode there are no charts and no windows, and groups D and E are
  one line each: "The birth details of both are needed".

The two single-horoscope downloads also take a partner. Add `"partner"` (the
birth details of the partner, as for `/api/horoscope`; the name may be left
out) to the body of `/api/download/excel` or `/api/download/pdf`, with the
person's own `"gender"` set to `male` or `female` so it is known who is the
boy and who the girl. The workbook then has a Marriage sheet after Notes (the
seven report sheets stay exactly where they were) and the `AI_Match` sheets
at the end; the PDF has a Marriage section after the notes. Without
`"partner"` both downloads are as before.

Language: the labels, the names of the checks and the results are in
English, Tamil and Hindi (Marathi reuses Hindi; the other languages show
English labels, as the rest of the report does). Star, rasi and planet names
and the one-word values of the star rows (gana, yoni, rajju, nadi, tara) are
translated. The sentences of the chart and timing rows, the notes and the
rules are in English in every language.

| Sheet | One row per | Holds |
|---|---|---|
| `AI_MatchReadMe` | line | What the sheets are, how to read a result, what is not included, where each table was checked |
| `AI_MatchPersons` | fact | Name, star, pada, rasi, lords and, with birth details, date, time and place of birth and lagna, for the boy and the girl |
| `AI_MatchSummary` | key | Counts of results per group and for the ten poruthams, the Ashtakoota points, the settings; no verdict |
| `AI_Match` | check | The row of every check: values, result, points, exception named, note, rule |
| `AI_MatchWindows` | span | Every span in which a Marriage window of each horoscope overlaps, UTC |
| `AI_MatchRules` | rule | The rule and the variant behind every check |

The `AI_Match` sheets keep the rules of the other AI sheets (one table from
A1, values only, no merged cells, always in English). Their schema is
`horoscopegen-match/1`.

In Python: `match_engine.match(boy, girl)`, each argument a result of
`compute()` or a star-only record; `match_engine.tables(result)` for the flat
tables; `generate_match_excel(result, people, lang)` and
`generate_match_pdf(result, people, lang)` for the files, `people` being
`{'boy': res, 'girl': res}` or `None` for star-only records.

## Family reading

`POST /api/family` reads 2 to 6 family members together. Nothing is stored.

```json
{"members": [
   {"relation": "Self", "name": "...", "dob": "1980-06-15", "tob": "09:10", "pob": "Chennai",
    "lat": 13.08, "lon": 80.27, "tz": "Asia/Kolkata", "gender": "male"},
   {"relation": "Spouse", "name": "...", "dob": "...", "tob": "...", "pob": "..."}],
 "years": 10, "sandhiMonths": 12, "lang": "en", "ayanamsha": "lahiri", "chartStyle": "south"}
```

- Exactly one member is `Self` (the anchor). Relations: Self, Spouse, Father, Mother, Father-in-law,
  Mother-in-law, Son, Daughter, Brother, Sister, Grandfather, Grandmother, Grandson, Granddaughter, Other.
  At most one Spouse, Father, Mother and each parent-in-law; at most two Grandfathers and two Grandmothers.
- Gender is taken from the relation; `gender` is read only for Self and Other.
- Full birth details for every member (no star-only mode).
- `years`: 1 to 20 (default 10). `sandhiMonths`: 1 to 36 (default 12).

Sections of the answer (`sections`): A members; B the anchor's family houses (2, 3, 4, 5, 7, 9, 11) in D1
and D12, the house of each relation (bhavat bhavam) with its karaka in D1 and the varga for the relation
(D9, D7, D3, D12), and the house that stands for the anchor in each member's chart; C every pair: lagna
and Moon axes (supportive 1/1, 1/7, 5/9, 3/11; needs care 4/10, 6/8, 2/12), Moon-lord relation and planet
overlays; D shared patterns, ancestral factors and Raja / Dhana / Mahapurusha yogas; E the month-by-month
family timeline (supportive / mixed / pressured), its windows, every bhukti in range and the mahadasa
changes that fall close together; F Saturn, Jupiter, Rahu and Ketu from each Moon now and their sign
changes ahead; G property, children, education, spouse and foreign travel per member and where members
agree; H the summary. Every rule and variant is in `family_engine.FAMILY_RULES` and in `rules`.

Nothing about the years of life of anyone, no health reading, and no line that blames one member for
another's difficulty; a strained link reads "needs care in ...". `tests/test_family.py` checks this.

`/api/download/family/excel` gives the Family, Relations, Pairs, Patterns, Transits and Rules sheets
(headings in the report language) followed by the AI_Family sheets (schema `horoscopegen-family/1`);
`/api/download/family/pdf` gives the members' rasi charts and the same tables.

In Python: `family_engine.family([{'relation': 'Self', 'res': compute(...)}, ...])`,
`family_engine.tables(result)`, `generate_family_excel(result, lang)`, `generate_family_pdf(result, lang)`.

## Run locally

```bash
pip install -r requirements.txt
python app.py                 # http://localhost:5000
pip install pytest pandas     # test-only; pandas is used by one test and is not needed to run the API
python -m pytest -q tests
```

`EXTRA_ORIGINS` (comma-separated) adds allowed CORS origins for local testing.

Python 3.10 or later is needed (`flask-limiter` and `requests` require it).

## Deploy (Render)

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app` (`gunicorn.conf.py` sets the timeout)
- Python 3.10 or later.
- No environment variables are required. Two optional ones:
  - `RATE_LIMIT_ENABLED=false` switches the request limits off (the body size
    cap stays). Use it if the limits ever get in the way of real visitors.
  - `CLIENT_IP_HEADER` names the header that carries the visitor's address
    (default `CF-Connecting-IP`). Set it only if the hosting changes.
- No keys, passwords or other secrets belong in this repository. If the
  service ever needs one, set it as an environment variable in Render.

## Calculation notes

- Ephemeris: Swiss Ephemeris, built-in Moshier mode (no data files needed).
- Dasa and ALP year: 365.25 days.
- Sunrise / sunset: visible upper limb with standard refraction.
- Mandi: weekday ghati table (day: Sun 26, Mon 22, Tue 18, Wed 14, Thu 10, Fri 6,
  Sat 2; night: the value of the 5th weekday), scaled to the actual day or night
  length; its longitude is the lagna rising at that moment. Gulika is not computed.
- Rahu / Ketu own no houses in KP significators; the nodes' sign lord and
  conjunct planets are listed separately.
- Every report carries a Notes page stating the settings used.
- AI tables: the rule and the variant behind each derived value are listed in
  `enrich.RULES`, on the Notes sheet and in `AI_ReadMe`. Transit sign entries
  are found by stepping (never further than the body can travel towards a
  sign boundary, one day at most near a boundary) and bisecting; the tests
  compare this with a plain one-day search for 1900-2100.
- Stations (`AI_Stations`) are the moments the daily motion in longitude is
  zero. The motion changes slowly there, so read a station as a date; the
  tests find the same moments as the extremes of the longitude itself.
- `AI_TopicPromise` and `AI_TopicWindows` apply fixed lists of tests, the same
  for every chart; the tests recompute both from the other sheets alone.

## Licence

This project uses the Swiss Ephemeris under the GNU Affero General Public
License (AGPL-3.0), so this source code is published under the same licence.
See <https://www.astro.com/swisseph/> for the Swiss Ephemeris terms.
