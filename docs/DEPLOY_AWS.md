# Deploying MedScan to AWS

Two pieces, both rebuilt automatically on every push to `main` once set up:

| Piece | Runs on | Address you get |
|---|---|---|
| Website (`frontend/`) | AWS Amplify | `https://<app-name>.amplify.app` (MedScan's is https://medscan.amplify.app) |
| Backend: website API + MCP server for agents (`backend/`) | AWS Lambda, as one container | `https://<id>.lambda-url.<region>.on.aws` |

GitHub Actions builds the backend's container and deploys it, so you don't need Docker on your laptop. Lambda only runs when a request comes in, so there's no server to look after and almost nothing to pay at small traffic.

The whole setup takes about 45 minutes, most of it waiting for the first build.

## 1. Create an AWS account (10 min)

1. Go to https://aws.amazon.com and choose **Create an AWS account**. You need an email, a phone number and a card (AWS uses it to check your identity).
2. Choose the **Free plan**. It can't charge you anything, and it covers everything MedScan uses: Lambda, Amplify, ECR, CloudShell. It lasts 6 months. If MedScan is live with Agensi by then, upgrade to the Paid plan before it ends, because a Free-plan account is closed when the period runs out. Lambda's always-free allowance (1 million requests a month) carries on after you upgrade.
3. Once you're in, do two safety steps:
   - Account menu (top right) → **Security credentials** → assign an **MFA device** to the root user.
   - Search for **Budgets** → **Create budget** → *Monthly cost budget*, $5, with an email alert.
4. In the region menu (top right), pick **Asia Pacific (Mumbai) ap-south-1** and use it for everything below.

## 2. One-time setup (5 min)

Run `deploy/aws/bootstrap-github.sh` once, either in CloudShell or on your laptop.

**In CloudShell:** click the CloudShell icon (`>_`) in the top bar of the AWS console and run:

```bash
git clone https://github.com/aasthathakkar/MedScan.git && cd MedScan
AWS_REGION=ap-south-1 bash deploy/aws/bootstrap-github.sh
```

**On your laptop:** a brand-new account can't open CloudShell until AWS finishes verifying it, which can take up to two days. The script runs just as well from your own terminal, signed in with your console login (AWS CLI 2.32 or later):

```bash
brew install awscli          # or update it
aws login                    # region: ap-south-1, then sign in in the browser
aws sts get-caller-identity  # shows your account number
AWS_REGION=ap-south-1 bash deploy/aws/bootstrap-github.sh   # from the MedScan folder
```

It creates:

- a deploy role that only GitHub Actions on this repo's `main` branch can use, and only to deploy MedScan
- the image repository (ECR) and the role the Lambda function runs as
- two API keys for the MCP server: `owner` (for you) and `agensi`

**Copy both `msk_...` keys into a password manager straight away, and don't paste them anywhere else** (chats, issues, screenshots). They are shown once and stored only as hashes.

At the end it prints what to add to GitHub.

## 3. Add secrets to GitHub (3 min)

GitHub → MedScan → **Settings → Secrets and variables → Actions**.

On the **Secrets** tab, add:

| Name | Value |
|---|---|
| `AWS_DEPLOY_ROLE_ARN` | printed by the script |
| `MEDSCAN_API_KEYS` | printed by the script |
| `SUPABASE_URL` | same as in `backend/.env` |
| `SUPABASE_SERVICE_KEY` | same as in `backend/.env` (the secret key) |

On the **Variables** tab, add:

| Name | Value |
|---|---|
| `AWS_REGION` | `ap-south-1` |

## 4. Deploy the backend (15 min, mostly waiting)

GitHub → **Actions** → **Deploy to AWS** → **Run workflow**.

The first run takes 10 to 15 minutes because PyTorch (needed for photo OCR) is large. Later runs are faster. When it finishes, the run's summary page shows:

- **Website API**: `https://<id>.lambda-url.ap-south-1.on.aws`
- **MCP endpoint**: the same address plus `/mcp`

Check it from your laptop:

```bash
curl https://<id>.lambda-url.ap-south-1.on.aws/
curl https://<id>.lambda-url.ap-south-1.on.aws/health
```

Both should answer with `"status":"ok"`.

## 5. Put the website on Amplify (10 min)

1. In the AWS console (Mumbai region), search for **Amplify** → **Create new app** → **GitHub** → authorise AWS for the MedScan repository, then pick `aasthathakkar/MedScan` and branch `main`.
2. Set **Root directory** to `frontend` (click **Edit** next to `./`). Leave the build settings Amplify detects: install `npm ci`, build `npm run build`, output `dist`. Leave **Add a database and authentication** unticked: MedScan uses Supabase.
3. Under **Add environment variables**, add these as plain variables (not secrets, because the website reads them while it builds):

   | Name | Value |
   |---|---|
   | `VITE_API_URL` | the Website API address from step 4, without a slash at the end |
   | `VITE_SUPABASE_URL` | same as in `frontend/.env` |
   | `VITE_SUPABASE_ANON_KEY` | same as in `frontend/.env` (the publishable key) |

4. **Create and deploy.** After a few minutes you get an address like `https://medscan.amplify.app`.

No rewrite rule is needed. `npm run build` ends with `frontend/scripts/spa-fallback.mjs`, which puts a copy of the app at every page address (`/auth/callback`, `/symptoms`, ...), so sign-in and refreshes work on any host.

**Changing a variable later:** the new value only reaches the website in a new build, and in the newer Amplify console **Redeploy** republishes the existing build without rebuilding. To rebuild, push a commit, even an empty one:

```bash
git commit --allow-empty -m "Rebuild website" && git push origin main
```

To check which backend a live build talks to:

```bash
JS=$(curl -s https://medscan.amplify.app/ | grep -o '/assets/index-[^"]*\.js' | head -1)
curl -s "https://medscan.amplify.app$JS" | grep -o 'localhost:8000\|[a-z0-9]*\.lambda-url[a-z0-9.-]*' | sort | uniq -c
```

## 6. Connect the pieces (5 min)

1. **Let the website call the API.** GitHub → Settings → Secrets and variables → Actions → **Variables** → add `CORS_ORIGINS` = your Amplify address (for example `https://medscan.amplify.app`, no slash at the end). Then **Actions → Deploy to AWS → Run workflow** again. Until this is set the API accepts calls from any site, so don't skip it.
2. **Let sign-in come back to the website.** Supabase → **Authentication → URL Configuration**:
   - **Site URL**: your Amplify address
   - **Redirect URLs**: add `https://<your-amplify-address>/auth/callback` (keep the localhost one for local work)
3. **Google sign-in** (if you use it): Google Cloud Console → **Credentials** → your OAuth client → add the Amplify address under **Authorised JavaScript origins**. The redirect URI stays the Supabase one.

## 7. Check everything

On the Amplify address:

- sign in with email and with Google
- Symptom Checker: "fever, headache" with Crocin and Combiflam under "Medicines you have"
- Scan: tap "Try scanning this strip" on Home. The first scan after a quiet period takes 10 to 20 seconds while the OCR model loads; after that it's quick.
- History shows what you just did

The MCP server, with your `owner` key:

```bash
curl -X POST https://<id>.lambda-url.ap-south-1.on.aws/v1/tools/get_medicine_info \
  -H "Authorization: Bearer msk_<your owner key>" -H "content-type: application/json" \
  -d '{"name": "Dolo 650"}'
```

## Day to day

- **Change code**: push to `main`. Amplify rebuilds the website; GitHub Actions tests and redeploys the backend when `backend/` changes.
- **New client key for the MCP server**: `python backend/scripts/manage_keys.py new <client-name>`, add the printed `name:hash` to the `MEDSCAN_API_KEYS` secret (comma separated), and re-run the workflow.
- **Revoke a client**: remove its entry from `MEDSCAN_API_KEYS` and re-run.
- **Replace all keys** (for example if one was shared by mistake): `rm deploy/aws/api_keys.txt`, run `AWS_REGION=ap-south-1 bash deploy/aws/bootstrap-github.sh` again, put the new `MEDSCAN_API_KEYS` line into the GitHub secret, and re-run the workflow. The old keys stop working as soon as the deploy finishes.
- **Usage per client** (for billing): see "Usage and billing" in [MCP.md](MCP.md).
- **Cost ceiling**: a new AWS account can run at most 10 copies of the backend at once, which already limits the bill. AWS doesn't let you reserve concurrency until it raises that account limit; after it does, add a repository variable `RESERVED_CONCURRENCY` (for example `5`) to set your own cap. The $5 budget alert from step 1 is the other safety net.

## What it costs

At testing volumes, close to nothing:

- Lambda: the free allowance is 1 million requests and 400,000 GB-seconds a month, which is roughly 130,000 requests at MedScan's memory size.
- ECR: the backend image is about 1.5 GB, and the last 3 are kept, so about $0.40 a month.
- Amplify: a few cents for builds and hosting at this traffic.
- Logs: one short line per call.

On the Free plan all of this comes out of the $100 sign-up credit.

## Without GitHub Actions

On any machine with the AWS CLI and Docker:

```bash
export SUPABASE_URL=... SUPABASE_SERVICE_KEY=...
python backend/scripts/manage_keys.py new owner
bash deploy/aws/deploy.sh
```

## Remove everything

```bash
aws lambda delete-function --function-name medscan-api
aws ecr delete-repository --repository-name medscan-api --force
aws logs delete-log-group --log-group-name /aws/lambda/medscan-api
```

Then delete the app in the Amplify console.
