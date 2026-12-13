<div align="center">

# 💸 Expense Agent

**Log expenses to Google Sheets with a one-line Telegram message.**
Runs serverless on AWS Lambda, deployed (and torn down) from GitHub Actions.

![Python](https://img.shields.io/badge/python-3.12-blue?logo=python&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-bot-26A5E4?logo=telegram&logoColor=white)
![AWS Lambda](https://img.shields.io/badge/AWS-Lambda-FF9900?logo=awslambda&logoColor=white)
![Google Sheets](https://img.shields.io/badge/Google-Sheets-34A853?logo=googlesheets&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)
[![CI](https://github.com/mynameissalugu/expense-tracker-aws/actions/workflows/ci.yml/badge.svg)](https://github.com/mynameissalugu/expense-tracker-aws/actions/workflows/ci.yml)

</div>

---

## 📖 Table of contents

- [What it does](#-what-it-does)
- [How it works](#-how-it-works)
- [Project structure](#-project-structure)
- [Setup, part 1: Telegram, Google, Gemini](#-setup-part-1-telegram-google-gemini)
- [Setup, part 2: deploy to AWS with GitHub Actions](#%EF%B8%8F-setup-part-2-deploy-to-aws-with-github-actions)
- [Run locally instead](#-run-locally-instead-ollama)
- [Configuration](#%EF%B8%8F-configuration)
- [Usage examples](#-usage-examples)
- [Security](#-security)
- [Cost and cleanup](#-cost-and-cleanup)
- [Troubleshooting](#-troubleshooting)
- [License](#-license)

---

## ✨ What it does

Stop opening your spreadsheet every time you spend money. Send a short message
to your own Telegram bot and the expense lands in the right tab of your Google Sheet.

- 💬 **One-line entries**: `swiggy 450 food`
- 🗂️ **Automatic tab selection**: everyday purchases go to your daily tab; bills, rent
  and investments go to the month tab that matches the date
- 📅 **Smart dates**: `today`, `yesterday`, `2 days ago`, `last friday`, `2027-01-05`, `5/1/2027`
- ↩️ **Undo button** on every confirmation
- 🔒 **Only you can use it**: the bot ignores every Telegram user except yours
- ☁️ **Serverless**: no machine to keep running; deploy and destroy with one click

---

## 🔧 How it works

```
 You (Telegram)
      │  "swiggy 450 food"
      ▼
 Telegram ──webhook──► AWS Lambda (Function URL)
                           │  1. check secret header + your user ID
                           │  2. Gemini extracts item, category, amount
                           │  3. Python decides the date and the tab
                           ▼
                      Google Sheets API ──► new row  ✅  (reply with Undo button)
```

The model only extracts **item, category and amount** and guesses whether the entry
is *daily* or *monthly*. The **date and the tab are decided by plain Python code**, so
they are predictable and never invented by the model.

---

## 📁 Project structure

```
expense-agent/
├── lambda_function.py          # the bot (AWS Lambda webhook handler)
├── template.yaml               # AWS SAM/CloudFormation: function + public URL + settings
├── build.sh                    # builds package.zip for Lambda
├── requirements-lambda.txt     # Lambda dependencies
├── .github/
│   ├── dependabot.yml          # weekly updates for the GitHub Actions versions used
│   └── workflows/
│       ├── deploy.yml          # manual "deploy" / "destroy" workflow
│       ├── ci.yml              # lint + syntax check on every push
│       └── actions.lock        # optional: pinned action versions (see Security)
├── docs/
│   └── aws-setup.md            # one-time AWS setup (OIDC role + permissions)
├── local/                      # optional: run on your own machine with Ollama
│   ├── telegram_agent.py
│   ├── requirements.txt
│   └── .env.example
├── ruff.toml                   # lint settings used by CI
├── .gitignore
├── LICENSE
└── README.md
```

---

## 🚀 Setup, part 1: Telegram, Google, Gemini

### 0. Get the code

**Fork** this repository (recommended, so your secrets and deployments stay in your own
account), or clone it:

```bash
git clone https://github.com/mynameissalugu/expense-tracker-aws.git
```

If you fork, use *your* GitHub username and repo name wherever `docs/aws-setup.md`
mentions them: the AWS trust policy only accepts the repo you list.

### 1. Telegram bot

1. Open **@BotFather** in Telegram, send `/newbot`, and copy the **token**.
2. Open **@userinfobot** and copy your numeric **user ID**.

### 2. Let the bot edit your Google Sheet

1. In [Google Cloud Console](https://console.cloud.google.com), create a project.
2. Enable the **Google Sheets API** and the **Google Drive API**.
3. Create a **service account**, then add a **JSON key**. Keep this file private; you
   will paste its contents into a GitHub secret.
4. Copy the `client_email` from that JSON file and **share your Google Sheet with it as Editor**.
5. Copy the sheet ID from the URL: `docs.google.com/spreadsheets/d/`**`<SHEET_ID>`**`/edit`

Your sheet needs:
- a tab for everyday purchases (default name `Daily Expenses`)
- month tabs named like `Dec` for the base year and `Jan 2027` for other years
  (formats are configurable, see [Configuration](#%EF%B8%8F-configuration))
- a header row in each tab; columns are written **by position** (default `Date, Item, Category, Amount, Payment Mode, Paid To, Notes`)

### 3. Gemini API key

Create a key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey).
Free-tier limits and model names change often, so check the current ones in AI Studio
(if you get a 404, update `GeminiModel` in `template.yaml`).

---

## ☁️ Setup, part 2: deploy to AWS with GitHub Actions

Deploys and teardowns are manual, one-click runs from the **Actions** tab.
Nothing runs (or costs anything) until you deploy.

### One-time AWS setup

Follow **[docs/aws-setup.md](docs/aws-setup.md)**. It covers:

1. a private S3 bucket for the deployment package
2. an OIDC identity provider so GitHub can log in to AWS without stored keys
3. an IAM role with limited permissions, restricted to your repo and the `main` branch

### Add GitHub secrets and variables

Repo → **Settings → Secrets and variables → Actions**:

| Type | Name | Value |
|---|---|---|
| Secret | `AWS_ROLE_ARN` | ARN of the IAM role from `docs/aws-setup.md` |
| Secret | `GOOGLE_CREDS_JSON` | the **entire contents** of your service-account JSON file |
| Secret | `BOT_TOKEN` | Telegram bot token |
| Secret | `ALLOWED_USER_ID` | your numeric Telegram user ID |
| Secret | `SHEET_ID` | Google Sheet ID |
| Secret | `WEBHOOK_SECRET` | a random string: `openssl rand -hex 24` |
| Secret | `GEMINI_API_KEY` | your Gemini key |
| Variable | `AWS_REGION` | for example `ap-south-1` |
| Variable | `SAM_BUCKET` | name of the S3 bucket you created |

Optional settings (tab names, columns, base year, timezone, model) are the `Default`
values of the parameters in [`template.yaml`](template.yaml). Edit them there.

### Deploy

**Actions → Deploy or destroy expense bot → Run workflow → `deploy`.**

The workflow builds the package, creates the AWS stack (Lambda function + public
URL), and registers the URL as your Telegram webhook. When it is green, message your bot.

### Destroy

**Actions → Deploy or destroy expense bot → Run workflow → `destroy`.**

This removes the Telegram webhook and deletes the whole stack. The bot goes quiet
and nothing is left running in AWS.

---

## 💻 Run locally instead (Ollama)

No cloud needed: a local model parses your messages and the bot runs on your machine.

```bash
# 1. Install Ollama from https://ollama.com/download, then:
ollama pull qwen2.5:3b

# 2. Install and configure
cd local
pip3 install -r requirements.txt
cp .env.example .env              # fill in your values
# put your service-account key next to the script as local/creds.json

# 3. Run (Ollama app must be running)
python3 telegram_agent.py
```

Use only one mode at a time per bot: a Telegram bot can't use polling (local) and a
webhook (Lambda) simultaneously. Run `deleteWebhook` before switching back to local.

---

## ⚙️ Configuration

**Lambda mode:** secrets come from GitHub, other settings are parameters in `template.yaml`.

| Setting | Meaning | Default |
|---|---|---|
| `GeminiModel` | Gemini model name | `gemini-3.5-flash-lite` |
| `DailyTab` | Tab for everyday purchases | `Daily Expenses` |
| `BaseYear` | Year whose month tabs use the short name | `2026` |
| `MonthTabFormat` | `strftime` format for month tabs in `BaseYear` | `%b` → `Dec` |
| `MonthTabFormatOtherYear` | Format for other years | `%b %Y` → `Jan 2027` |
| `DailyCols` / `MonthlyCols` | Column order of each tab | `Date,Item,Category,Amount,Payment Mode,Paid To,Notes` |
| `AppTz` | Timezone used to decide what "today" is | `Asia/Kolkata` |

Columns are written **by position**, so the lists must match your header rows. Known
names are `Date`, `Item`, `Category`, `Amount`, `Payment Mode`, `Paid To` and `Notes`
(your original message); any other name is left blank. For
example, a tab with `Date | Item | Amount | Notes` uses `Date,Item,Amount,Notes`.

**Local mode:** the same settings live in `local/.env` (see `local/.env.example`).

---

## 💬 Usage examples

| You send | Saved to | Date |
|---|---|---|
| `swiggy 450 food` | Daily Expenses | today |
| `petrol 200 yesterday` | Daily Expenses | yesterday |
| `lunch 300 2 days ago` | Daily Expenses | 2 days back |
| `electricity bill 1800` | current month tab (e.g. `Dec`) | today |
| `rent 15000 5/1/2027` | `Jan 2027` | 2027-01-05 |
| `1000 phonepe to vihaa for books` | Daily Expenses | today |

The last example fills the extra columns: Item `books`, Payment Mode `PhonePe`,
Paid To `Vihaa`, and Notes holds your original message.

The bot replies with what it saved, plus an **↩️ Undo** button:

```
✅ Daily Expenses: 2026-12-12 · swiggy · food · 450.0
[ ↩️ Undo ]
```

---

## 🔐 Security

- ❌ **Never commit** secrets, `creds.json` or `package.zip` (all gitignored). Secrets live
  only in GitHub Actions secrets.
- 🔑 If your bot token leaks, send `/revoke` to @BotFather and update the GitHub secret.
- 🗝️ If the Google key leaks, delete it in Cloud Console and create a new one.
- 🛡️ The Lambda URL is public, but every request must carry the Telegram secret header
  (`WEBHOOK_SECRET`), and only `ALLOWED_USER_ID` can use the bot.
- 🙈 Keep your Google Sheet private; share it only with the service account.
- 🔒 The GitHub OIDC role is limited to this repo's `main` branch and to resources named
  `expense-bot-stack-*`.
- ⚠️ Free hosted LLM tiers may log prompts. Think before sending sensitive data.

### Optional: lock workflow dependencies

Workflows use third-party actions referenced by tag (for example `actions/checkout@v4`),
and a tag can be moved. A workflow lockfile pins every action, including the ones those
actions use, to an exact commit. [Dependabot](.github/dependabot.yml) is already
configured to propose version updates weekly.

```bash
gh extension install github/gh-actions-lock
gh actions-lock                  # run from the repo root, then review the diff
git add . && git commit -m "Lock workflow dependencies" && git push
```

Re-run `gh actions-lock` whenever you add or change a `uses:` line in a workflow, otherwise
the next run fails. The lockfile is `.github/workflows/actions.lock`; never edit it by hand.

---

## 💰 Cost and cleanup

- An idle Lambda function costs essentially nothing, and a bot used a few times a day stays
  within the monthly free allowance (check current AWS pricing for your account).
- Set an **AWS Budget alert** before you start.
- Run **destroy** when you finish testing. It deletes the function, URL, role and the
  CloudWatch log group (logs are also kept for only 7 days while deployed).
- Destroy does **not** delete the S3 bucket holding the deployment packages; remove it
  by hand if you want a clean slate.

---

## 🧰 Troubleshooting

<details>
<summary><b>"Credentials could not be loaded" in the deploy workflow</b></summary>

The workflow didn't get your role. Check that `AWS_ROLE_ARN` is a repository **secret**
(not a variable), that `AWS_REGION` is a repository **variable**, and that the step uses the
input name `role-to-assume`.
</details>

<details>
<summary><b>"Not authorized to perform sts:AssumeRoleWithWebIdentity"</b></summary>

The IAM trust policy doesn't match the token GitHub sends. GitHub now includes numeric IDs
in the subject, for example `repo:OWNER@OWNER_ID/REPO@REPO_ID:ref:refs/heads/main`.
See step 3 and 4 in [docs/aws-setup.md](docs/aws-setup.md). Names are case-sensitive.
</details>

<details>
<summary><b>Bot is silent, <code>getWebhookInfo</code> shows <code>403 Forbidden</code></b></summary>

The secret header didn't match. Redeploy (the workflow re-registers the webhook with the
current `WEBHOOK_SECRET`). If the response body is `{"Message":"Forbidden"}`, AWS is
blocking the Function URL itself: check the function's resource-based policy under
Configuration → Permissions.
</details>

<details>
<summary><b>Bot replies with a Gemini <code>404</code> error</b></summary>

The model name isn't available to your key. Change the `GeminiModel` default in
`template.yaml` to a current model from AI Studio and redeploy.
</details>

<details>
<summary><b>Bot replies with <code>429</code></b></summary>

You hit the Gemini free-tier rate limit. Wait a minute and retry.
</details>

<details>
<summary><b>"No tab named ..." error</b></summary>

The tab name must match your sheet (case and extra spaces are ignored). Check `DailyTab`,
`BaseYear` and the month format settings.
</details>

<details>
<summary><b>Rows land in the wrong place</b></summary>

`append_row` adds after the last row of the table. Keep totals and notes out of the area
directly below your data.
</details>

<details>
<summary><b>Deploy fails with <code>AccessDenied</code></b></summary>

The IAM role is missing a permission. The error names the action; add it to the role's
policy (see `docs/aws-setup.md`).
</details>

<details>
<summary><b>The bot filed an item under the wrong kind (daily vs monthly)</b></summary>

Tap **Undo**, or add examples to the `SYSTEM` prompt in `lambda_function.py`.
</details>

---

## 📄 License

Released under the [MIT License](LICENSE).