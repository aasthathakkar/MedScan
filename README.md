# MedScan

MedScan helps you work out whether a medicine you already have is the right one to take. You describe how you feel, tell it what's in your bag or cupboard, and it tells you which of those medicines fit your symptoms, whether any of them clash, and whether the strip is still in date.

> **Not medical advice.** MedScan doesn't diagnose anything or prescribe anything. It explains medicines you already own. If you're unsure, ask a doctor or pharmacist.

**Live:** https://medscan.amplify.app (sign in with Google or email)

**For AI agents:** an MCP server with the same medicine logic, on its own API keys. See [For AI agents (MCP)](#for-ai-agents-mcp).

## Why I built it

Picture someone living abroad, away from family, who falls sick on a weekend. They can't get a doctor's appointment, but they do have a pouch of medicines their parents packed from home: Crocin, Combiflam, some ORS, a strip of something with a half-faded label. The questions they have are simple. Can I take this for what I have? Is it expired? Is it okay to take two of these together?

Most people end up asking ChatGPT, and the answers are inconsistent and hard to trust. MedScan is built for exactly that moment. It only suggests medicines from a list I curated, it refuses to suggest anything for emergency symptoms, and it never leaves you at a dead end: even when it can't fully check a medicine, it tells you what it is and what to do next.

## What it does

**Symptom Checker.** Type your symptoms in English or Hinglish ("fever, headache", "bukhar aur sir dard"). Each suggested medicine gets a fit percentage for your symptoms and shows which of them it helps with and which it doesn't. Add the medicines you have and each one gets a verdict: good fit, partly helps, not for these symptoms, better not now, or ask a pharmacist (for a medicine it can describe but not score). If two of your medicines share an ingredient (Crocin and Combiflam are both paracetamol), it warns you.

**Emergency check.** Chest pain, trouble breathing, stroke signs, seizures, coughing or vomiting blood, poisoning and similar symptoms never get a medicine. You get a red card with buttons to call 112 or 108 instead. Anything about self-harm points to Tele-MANAS on 14416.

**Scan.** Take a photo of a strip. OCR reads the label and the expiry date, tells EXP apart from MFG, and says whether it's valid, expiring soon or expired. If the brand isn't one MedScan knows, it reads the composition line instead ("Each tablet contains Flunarizine 10 mg") and the prescription marking (Schedule H, H1, X, Rx), then tells you what the medicine is usually for. A Sibelium strip comes back as "Contains Flunarizine 10 mg, usually used for migraine prevention and vertigo, prescription only". Every scan ends with a short "What to do" list (don't take it, it's expired; only take it if a doctor prescribed it; it causes drowsiness; retake the photo) and a button that finds a pharmacy near you, in whatever country you're in. The Home page strip and the samples on the Scan page are real images sent to the real OCR, so you can try it without a strip in hand.

**Safety Check.** Enter a medicine, your age and anything else you take. It flags age limits (no aspirin under 16), known interactions, and duplicate ingredients across brands. For a medicine it can identify but has no interaction data for, it says what the medicine is and that it can't give an all-clear, instead of pretending it's safe.

**Medicines.** Search by generic name, brand or use, and read what each medicine is for, its side effects and its warnings.

**History.** Your symptom checks and scans are saved privately to your account.

The interface has a light and a dark theme. You switch between them by pulling the little cord hanging at the top right.

## How it fits together

```mermaid
flowchart LR
    U[Phone or laptop] --> W[Website<br/>React on AWS Amplify]
    W -->|HTTPS, signed-in requests| L
    A[AI agents<br/>Agensi, Claude, Cursor] -->|MCP or JSON, API key| L
    subgraph L[One container on AWS Lambda, Mumbai]
        API[Website API<br/>FastAPI] --> C[medscan_core<br/>emergency rules, symptom model,<br/>medicine database, OCR]
        MCP[MCP server<br/>/mcp and /v1/tools] --> C
    end
    W -->|sign-in| S[(Supabase<br/>auth + history)]
    API -->|save history| S
```

One Python package, `medscan_core`, holds everything medical: the emergency rules, the symptom model, the medicine database, the label reader and the OCR. The website API and the MCP server are thin layers on top of it, so a person on the website and an agent on Agensi always get the same answer. Both run in a single container on AWS Lambda, which only runs when a request comes in.

## How the symptom checker works

1. **Emergency rules run first.** A fixed list of patterns (`medscan_core/red_flags.py`) catches emergency symptoms before any model is involved. I didn't want a statistical model to be the only thing between someone with chest pain and an ambulance.
2. **The text is split into symptoms.** "Fever, headache and body ache since yesterday" becomes three phrases, and filler like "since yesterday" is ignored.
3. **A small model reads each phrase.** It's TF-IDF on words and character n-grams, feeding a logistic regression. It was trained on 221 phrases I wrote, covering 16 conditions plus an "other" class for anything out of scope. If the top answer is "other" or the model isn't confident, MedScan says so and suggests nothing.
4. **Medicines come from a curated table, never from the model.** The model only picks the condition. `medscan_core/symptom_data.py` maps each condition to its usual medicines, first choice first.
5. **Each medicine gets a fit score:**

   ```
   fit = certainty x first choice x (0.6 + 0.4 x share of your symptoms it covers)
   ```

   Prescription-only medicines are multiplied by 0.6, because the person using this may have no doctor to ask. Combination products are multiplied by 0.9, because a single ingredient is usually enough. Medicines below your age limit, and painkillers like ibuprofen when the complaint is your stomach, are left out, and the page tells you why.

So "fever" alone gives Paracetamol about 95%, "fever, headache" gives 96%, and "fever and cough" suggests one medicine for each symptom, each at around 77%.

**How well it does.** `backend/eval/` has 139 test questions, including Hinglish and out-of-scope ones, split into dev and test halves. The current model gets 97% on the test half and 92% on dev. My first model, trained on a WebMD review scrape, got 58% on the same test half; I've since removed it and the dataset from the repo. The caveat: I wrote both the training phrases and the test questions, so these numbers are a sanity check, not an independent benchmark.

```bash
cd backend && python eval/evaluate_symptoms.py
```

## The medicine database

MedScan works in two layers, and every answer says which one it came from.

**1. Full safety data: 26 medicines.** `data_medicines.py`, `data_ingredients.py` and `data_combinations.py` hold 26 generic medicines, 117 Indian brand names, and 5 combination brands (Combiflam, Ibugesic Plus, Flexon, Sinarest, D Cold Total) mapped to every ingredient they contain. For each one there's what it treats, side effects, warnings, the minimum age, known interactions and whether it needs a prescription. These are the medicines people actually carry: paracetamol, ibuprofen, cetirizine, pantoprazole, ORS and so on. Only this layer can be suggested by the Symptom Checker or get a "no major concerns" from the Safety Check.

**2. Ingredient index: 241 active ingredients.** `data_drug_index.py` covers the medicines MedScan won't suggest but should still recognise: blood pressure and diabetes medicines, antibiotics, thyroid, migraine and vertigo medicines, antidepressants, sleeping pills, inhalers, creams. Each entry has the drug class, what it's usually used for, whether it needs a prescription in India, and one caution where it matters ("causes drowsiness", "never with nitrate heart medicines"). With other spellings and salt forms (Amoxycillin, Flunarizine Dihydrochloride, Thyroxine Sodium) that's 371 names. 184 of the 241 are prescription only, and controlled ones like alprazolam, zolpidem and tramadol are flagged as habit-forming.

**How a label is matched.** Brands are keyed to their active ingredient, so an unfamiliar brand still resolves as long as its ingredient is printed on the strip, and active ingredients are a far smaller set to keep accurate than brand names. The label reader also catches small OCR misreadings ("Flunanzine" still matches flunarizine), but only when the first two letters match and the spelling is close, and a test checks that no two names in the index are close enough to be confused. When nothing can be read, the app says so and asks for a photo of the back of the strip.

**How it's kept.** All of it is plain Python files, written from standard pharmacology references and Indian prescription schedules, so any change can be reviewed line by line in a pull request. It's a focused reference for household medicines, not a complete drug database, and the app never claims otherwise.

## Tests

211 automated tests, all passing. GitHub Actions runs them on every push, and a failing test stops the deploy.

| File | Tests | What it covers |
|---|---|---|
| `test_red_flags.py` | 72 | Emergency symptoms in English and Hinglish never get a medicine; everyday phrases don't trigger false alarms |
| `test_core.py` | 51 | Brand lookup, combination brands, expiry parsing (EXP vs MFG, OCR noise), safety rules, the OCR pipeline |
| `test_label_reader.py` | 34 | Reading unknown strips: ingredients, strengths, Schedule H / Rx markings, OCR misspellings, advice, the ingredient index |
| `test_fit.py` | 26 | Fit scores, symptom splitting, age and stomach exclusions, "medicines you have" verdicts and duplicates |
| `test_serve.py` | 15 | The combined AWS server: website routes, MCP routes, API keys, CORS |
| `test_mcp_e2e.py` | 13 | A real MCP client talking to the real server |

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest
```

The symptom model is also scored separately on 139 test questions (see above): 97% on the test half (96% in scope, 100% out of scope) and 92% on dev.

## Privacy and security

**Your data**
- History lives in Supabase with Postgres Row Level Security. Every row has a `user_id`, and the policies only allow `auth.uid() = user_id`, so even a direct API call with the public key can't read someone else's history.
- The medicine list for "Medicines you have" stays in your own browser.
- Agent calls are logged with the client, the tool, whether it worked and how long it took. What the agent asked about (medicine names, label text, photos) isn't stored.

**Keys and secrets**
- The Supabase secret key lives only in the backend's AWS settings. It never reaches the website or the repo.
- Each agent client gets its own `msk_` API key. The server keeps only a SHA-256 hash of it and compares in constant time, so the keys themselves aren't stored anywhere. A key can be revoked on its own without touching the others.
- GitHub deploys to AWS through OpenID Connect: there are no AWS passwords or access keys in GitHub. The deploy role only works for this repo's `main` branch and can only update MedScan.

**The running service**
- The backend only accepts browser requests from the MedScan website (CORS), and the MCP and JSON tool routes refuse any request without a valid key.
- Photo uploads are capped at 10 MB and shrunk in the browser first.
- The container holds only the files it needs. Tests, eval data and `.env` files are kept out of it.
- A new AWS account can run at most 10 copies of the backend at once, and a budget alert emails me if spending starts. Usage logs are kept for 400 days for billing.
- Dependencies are audited: `pip-audit` finds nothing in the backend. npm reports advisories in React Router 6, but they cover server-side rendering and redirects to addresses taken from outside, and MedScan does neither.
## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18 + Vite, CSS modules, three.js for the 3D strip |
| Backend | FastAPI (Python) |
| Symptom model | scikit-learn: TF-IDF (word + character) and logistic regression |
| OCR | EasyOCR, then a label parser for name and expiry |
| Database and auth | Supabase (Postgres with RLS, email and Google sign-in) |
| Deployment | AWS Lambda (backend and MCP server), AWS Amplify (website), GitHub Actions |

## Project structure

```
MedScan/
├── backend/
│   ├── main.py                  # FastAPI routes
│   ├── supabase_db.py           # per-user history in Supabase
│   ├── train_symptom_model.py   # builds symptom_model.pkl from symptom_data.py
│   ├── requirements.txt
│   ├── medscan_core/
│   │   ├── symptoms.py          # splitting, fit score, your-medicines verdicts
│   │   ├── red_flags.py         # emergency rules (112 / 108 / 14416)
│   │   ├── symptom_data.py      # conditions, training phrases, condition -> medicines
│   │   ├── knowledge.py         # brand -> ingredient lookup over the data files
│   │   ├── safety.py            # age limits, interactions, duplicate ingredients
│   │   ├── label.py, ocr.py     # reading a strip photo, advice on what to do
│   │   ├── label_reader.py      # ingredients, strengths and Schedule H / Rx from label text
│   │   ├── data_drug_index.py   # 241 active ingredients: class, uses, prescription status
│   │   ├── expiry.py            # EXP vs MFG, valid / expiring soon / expired
│   │   └── data_medicines.py, data_ingredients.py, data_combinations.py
│   ├── medscan_mcp/             # MCP server for AI agents (API-key protected)
│   ├── serve.py                 # one server for AWS: website API + MCP server
│   ├── Dockerfile               # the container AWS Lambda runs
│   ├── eval/                    # 139 test questions + evaluate_symptoms.py
│   └── tests/                   # pytest suite (211 tests)
├── frontend/
│   ├── src/
│   │   ├── pages/               # Home, Symptoms, Scan, Check, Medicines, History, Auth
│   │   ├── components/          # Nav, ThemeCord (pull cord), Hero3D, UI, icons
│   │   ├── lib/                 # Supabase client, theme, expiry helpers, scan samples
│   │   └── api/client.js        # API calls, plus a mock mode for offline UI work
│   └── scripts/spa-fallback.mjs # copies the app to every page address after the build
├── deploy/aws/                  # one-time AWS setup + deploy scripts
├── docs/                        # DEPLOY_AWS.md, MCP.md
├── amplify.yml                  # AWS Amplify build settings for the website
└── README.md
```

## Running locally

You need Python 3.12 (the version I build and test with, since EasyOCR depends on PyTorch), Node 18 or later, and a free Supabase project.

### Supabase (one time)

In Supabase, open **SQL Editor** and run:

```sql
create table if not exists symptom_history (
    id            bigint generated always as identity primary key,
    user_id       uuid not null references auth.users(id) on delete cascade,
    query         text not null,
    top_medicine  text,
    results       jsonb not null default '[]',
    created_at    timestamptz not null default now()
);
create table if not exists scan_history (
    id             bigint generated always as identity primary key,
    user_id        uuid not null references auth.users(id) on delete cascade,
    medicine_name  text,
    expiry         text,
    expiry_status  text,
    created_at     timestamptz not null default now()
);
create index if not exists idx_symptom_history_user on symptom_history(user_id, created_at desc);
create index if not exists idx_scan_history_user    on scan_history(user_id, created_at desc);
alter table symptom_history enable row level security;
alter table scan_history    enable row level security;
create policy "users can view own symptom history"   on symptom_history for select using (auth.uid() = user_id);
create policy "users can insert own symptom history" on symptom_history for insert with check (auth.uid() = user_id);
create policy "users can delete own symptom history" on symptom_history for delete using (auth.uid() = user_id);
create policy "users can view own scan history"      on scan_history    for select using (auth.uid() = user_id);
create policy "users can insert own scan history"    on scan_history    for insert with check (auth.uid() = user_id);
create policy "users can delete own scan history"    on scan_history    for delete using (auth.uid() = user_id);
```

Then, under **Authentication**:

- turn on the Google provider if you want Google sign-in
- set **Site URL** to `http://localhost:5173`
- add `http://localhost:5173/auth/callback` to the redirect URLs

The medicine list no longer comes from Supabase, so an older project with a `medicines` table can keep it. Nothing reads it now.

### Backend

```bash
python3.12 -m venv venv && source venv/bin/activate
pip install -r backend/requirements.txt
```

Create `backend/.env`:

```
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_SERVICE_KEY=<secret key, sb_secret_... or the legacy service_role key>
```

Start it from inside `backend/`:

```bash
cd backend
uvicorn main:app --reload --port 8000
```

The first start prints `symptom_model.pkl not found -> training now...` and takes a few seconds. After that the model loads from the file. If you change `symptom_data.py`, delete `symptom_model.pkl` or run `python train_symptom_model.py` to rebuild it.

### Frontend

```bash
cd frontend && npm install
```

Create `frontend/.env`:

```
VITE_API_URL=http://localhost:8000
VITE_SUPABASE_URL=https://<project-ref>.supabase.co
VITE_SUPABASE_ANON_KEY=<publishable key, sb_publishable_... or the legacy anon key>
```

```bash
npm run dev
```

Open http://localhost:5173. Vite only reads `.env` when it starts, so restart it after editing that file. If `VITE_API_URL` is missing in dev, the frontend falls back to a mock API (`api/mock.js`), which is handy for UI work without the backend.

## API

| Method | Endpoint | Sign-in | What it does |
|---|---|---|---|
| GET  | `/` | No | Health check |
| POST | `/symptoms` | Yes | `{"text", "have": [...], "age"}` returns matches with fit, your-medicine verdicts, notes, and `urgent` for emergencies |
| POST | `/scan` | Yes | Photo upload returns name, ingredients with strengths, likely uses, prescription status, expiry and an `advice` list |
| POST | `/check` | No | `{"medicine", "age", "other_medicines"}` returns warnings, interactions and duplicate ingredients, or `about` for a medicine from the ingredient index |
| GET  | `/medicines` | No | The whole knowledge base |
| GET  | `/medicines/{name}` | No | One medicine, by generic or brand name |
| GET  | `/history` | Yes | Your own symptom checks and scans |

Signed-in routes expect `Authorization: Bearer <Supabase access token>`.

## Deployment

MedScan runs on AWS:

- **Website:** AWS Amplify builds `frontend/` and redeploys it on every push to `main`. The build copies the app to every page address (`frontend/scripts/spa-fallback.mjs`), so sign-in links and refreshes work without a hosting rewrite rule.
- **Backend:** one container on AWS Lambda serves both the website API and the MCP server. GitHub Actions tests it, builds it and deploys it whenever `backend/` changes.

The PyTorch that EasyOCR needs makes the image about 1.5 GB, so the container installs the CPU-only build. The first photo scan after a quiet period takes 10 to 20 seconds while the OCR model loads; after that it's quick. Photos are shrunk in the browser before upload, so a 6 MB phone photo goes up as about 0.6 MB.

The full walkthrough, from creating an AWS account to the live links, is in [docs/DEPLOY_AWS.md](docs/DEPLOY_AWS.md).

## For AI agents (MCP)

The same medicine logic is available to AI agents as an MCP server at `/mcp`, and as a plain JSON API at `/v1/tools`. Each client gets its own API key, and every call is logged per client for usage-based billing. The tools cover safety checks, medicine info, search, expiry and label reading, photo OCR, and the symptom checker with "medicines you have". Details are in [docs/MCP.md](docs/MCP.md).

## Limitations

- It's informational. It doesn't know your medical history, pregnancy, allergies or chronic conditions, so it can't replace a pharmacist.
- The model covers 16 everyday conditions. Anything else gets "see a doctor", which is on purpose.
- Full safety data covers 26 medicines. Another 241 ingredients are recognised with what they're for and whether they need a prescription, but without interaction data, so MedScan sends you to a pharmacist for those instead of giving an all-clear.
- OCR depends on the photo. Glare, blur and curved strips can hide the expiry date, and the app says so when it can't read it.
- The accuracy numbers come from test questions I wrote myself.

## License

Copyright (c) 2026 Aastha Thakkar. All rights reserved. You're welcome to read the code; please ask before reusing it.
