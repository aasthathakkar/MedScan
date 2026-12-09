# MedScan

MedScan helps you work out whether a medicine you already have is the right one to take. You describe how you feel, tell it what's in your bag or cupboard, and it tells you which of those medicines fit your symptoms, whether any of them clash, and whether the strip is still in date.

> **Not medical advice.** MedScan doesn't diagnose anything or prescribe anything. It explains medicines you already own. If you're unsure, ask a doctor or pharmacist.

**Live demo:** coming with the AWS deploy.

## Why I built it

Picture someone living abroad, away from family, who falls sick on a weekend. They can't get a doctor's appointment, but they do have a pouch of medicines their parents packed from home: Crocin, Combiflam, some ORS, a strip of something with a half-faded label. The questions they have are simple. Can I take this for what I have? Is it expired? Is it okay to take two of these together?

Most people end up asking ChatGPT, and the answers are inconsistent and hard to trust. MedScan is built for exactly that moment. It only ever talks about medicines from a list I curated, it refuses to suggest anything for emergency symptoms, and it tells you plainly when it isn't sure.

## What it does

**Symptom Checker.** Type your symptoms in English or Hinglish ("fever, headache", "bukhar aur sir dard"). Each suggested medicine gets a fit percentage for your symptoms and shows which of them it helps with and which it doesn't. Add the medicines you have and each one gets a verdict: good fit, partly helps, not for these symptoms, better not now, or not in our database. If two of your medicines share an ingredient (Crocin and Combiflam are both paracetamol), it warns you.

**Emergency check.** Chest pain, trouble breathing, stroke signs, seizures, coughing or vomiting blood, poisoning and similar symptoms never get a medicine. You get a red card with buttons to call 112 or 108 instead. Anything about self-harm points to Tele-MANAS on 14416.

**Scan.** Take a photo of a strip. OCR reads the name and the expiry date, tells EXP apart from MFG, and says whether it's valid, expiring soon or expired. The Home page strip and the samples on the Scan page are real images sent to the real OCR, so you can try it without a strip in hand.

**Safety Check.** Enter a medicine, your age and anything else you take. It flags age limits (no aspirin under 16), known interactions, and duplicate ingredients across brands.

**Medicines.** Search by generic name, brand or use, and read what each medicine is for, its side effects and its warnings.

**History.** Your symptom checks and scans are saved privately to your account.

The interface has a light and a dark theme. You switch between them by pulling the little cord hanging at the top right.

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

**How well it does.** `backend/eval/` has 139 test questions, including Hinglish and out-of-scope ones, split into dev and test halves. The current model gets 97% on the test half and 92% on dev. The old WebMD-trained model got 58% on the same test half. The caveat: I wrote both the training phrases and the test questions, so these numbers are a sanity check, not an independent benchmark.

```bash
cd backend && python eval/evaluate_symptoms.py
```

## Knowledge base

`backend/medscan_core/` holds 26 generic medicines, 117 brand names, and 5 combination brands (Combiflam, Ibugesic Plus, Flexon, Sinarest, D Cold Total) mapped to all of their ingredients. Brands are keyed to their active ingredient. An unfamiliar brand still resolves as long as its ingredient is in the list, and active ingredients are a much smaller set to keep accurate than brand names.

The data is plain Python files (`data_medicines.py`, `data_ingredients.py`, `data_combinations.py`), so anyone can review a change in a pull request.

## Privacy

History lives in Supabase with Postgres Row Level Security. Every row has a `user_id`, and the policies only allow `auth.uid() = user_id`, so even a direct API call with the public key can't read someone else's history. The backend's secret key never reaches the frontend. The medicine list for "Medicines you have" is stored only in your own browser.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18 + Vite, CSS modules, three.js for the 3D strip |
| Backend | FastAPI (Python) |
| Symptom model | scikit-learn: TF-IDF (word + character) and logistic regression |
| OCR | EasyOCR, then a label parser for name and expiry |
| Database and auth | Supabase (Postgres with RLS, email and Google sign-in) |
| Deployment | AWS (in progress) |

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
│   │   ├── label.py, ocr.py     # reading a strip photo
│   │   ├── expiry.py            # EXP vs MFG, valid / expiring soon / expired
│   │   └── data_medicines.py, data_ingredients.py, data_combinations.py
│   ├── eval/                    # 139 test questions + evaluate_symptoms.py
│   └── train_model.py, evaluate_model.py, model.pkl, tfidf.pkl, webmd.csv
│                                # the old WebMD model, kept only for comparison
├── frontend/
│   └── src/
│       ├── pages/               # Home, Symptoms, Scan, Check, Medicines, History, Auth
│       ├── components/          # Nav, ThemeCord (pull cord), Hero3D, UI, icons
│       ├── lib/                 # Supabase client, theme, expiry helpers, scan samples
│       └── api/client.js        # API calls, plus a mock mode for offline UI work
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
| POST | `/scan` | Yes | Photo upload returns name, ingredients, expiry and status |
| POST | `/check` | No | `{"medicine", "age", "other_medicines"}` returns warnings, interactions and duplicate ingredients |
| GET  | `/medicines` | No | The whole knowledge base |
| GET  | `/medicines/{name}` | No | One medicine, by generic or brand name |
| GET  | `/history` | Yes | Your own symptom checks and scans |

Signed-in routes expect `Authorization: Bearer <Supabase access token>`.

## Deployment

I'm moving MedScan to AWS: the frontend as a static site, and the backend as a container. The old Netlify and Railway configs are gone from the repo. I'll add the steps and the live link here once it's up.

One thing to plan for: EasyOCR pulls in PyTorch, which makes the backend image large. On AWS I'll install the CPU-only build of PyTorch to keep it manageable.

## Limitations

- It's informational. It doesn't know your medical history, pregnancy, allergies or chronic conditions, so it can't replace a pharmacist.
- The model covers 16 everyday conditions. Anything else gets "see a doctor", which is on purpose.
- The knowledge base is 26 generics. A brand whose ingredient isn't listed shows "not in our database" rather than a guess.
- OCR depends on the photo. Glare, blur and curved strips can hide the expiry date, and the app says so when it can't read it.
- The accuracy numbers come from test questions I wrote myself.

## Roadmap

- Deploy on AWS and add the live link.
- Grow the knowledge base, starting with the medicines people most often carry abroad.
- Check expiry for the medicines you have straight from the Symptom Checker, without a separate scan.
- An installable app (PWA), so it works from a phone's home screen.

## License

Educational project. Not for clinical or commercial use.
