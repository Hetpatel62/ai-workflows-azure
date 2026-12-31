# AI Workflows: Document Assistant and Ticket Agent

Two small AI systems for a business, built on Azure and sharing one codebase:

1. **Document assistant (RAG):** answers questions from company documents, cites its sources, and says "I don't know" when the documents don't support an answer.
2. **Ticket agent:** reads an incoming support or quote request, extracts the details, checks an ERP through a REST API, drafts a reply, and waits for a person to approve it before anything is sent.

Live demo: `<add your link here>` (sample data only, please don't enter personal information)

## How it works

```
Browser ──► Azure Functions (FastAPI, Docker container)
              ├─ /api/ask ──► Azure AI Search (keyword + vector, filtered by role)
              │                └─► Azure OpenAI ──► answer + citations, or "I don't know"
              ├─ /api/tickets, /api/webhooks/ticket
              │     └─► LangGraph: extract → ERP lookup → draft → WAIT FOR APPROVAL → send webhook
              ├─ /api/erp/*  sample ERP REST API
              └─ /api/metrics  latency, tokens, declined answers, time saved
            PostgreSQL: ERP tables, tickets, logs, metrics, daily usage, LangGraph checkpoints
```

## What it covers

**Document assistant**
- Hybrid retrieval (keyword and vector) in Azure AI Search.
- Access control: each chunk is tagged public, staff or manager. The server decides the caller's role from an access code and filters the search, so restricted text never reaches the model.
- "I don't know" handling: the model must return which sources it used. If it says the question isn't answerable, or cites nothing that was retrieved, the answer is declined.
- Accuracy measurement: `scripts/evaluate.py` runs a question set against the deployed app, including questions that should be declined and role-restricted questions.
- Monitoring: response time, token counts, declined answers and optional cost estimate at `/api/metrics`.

**Ticket agent**
- LangGraph workflow with a durable human approval step (state is stored in PostgreSQL, so approval can happen later).
- Structured extraction with a schema, and ERP facts fetched through a REST API with retries.
- Error handling: if the ERP is down, the ticket goes to manual handling instead of producing a guess. Webhook delivery is retried and uses an idempotency key.
- Safety: refunds need a manager, a ticket can only be decided once, inbound webhooks need a valid HMAC signature, and ticket text is treated as untrusted data.
- Logging per ticket, and an estimated time-saved figure.

**Platform:** Python 3.11, Docker, GitHub Actions (tests, image build, deploy), a daily request cap so a public link can't run up the bill.

## Results

Fill these in after you deploy and run the evaluation. Don't publish numbers you haven't measured.

| Measure | Result |
| --- | --- |
| Evaluation questions passed | `x / 8` (`python scripts/evaluate.py <url>`) |
| Average answer time | `x ms` (from `/api/metrics`) |
| Estimated time saved per ticket | `x min`, based on an assumed 6 minutes by hand |

The bundled evaluation set is small and uses three sample documents, so treat the score as a smoke test, not real-world accuracy.

## Run it

You need an Azure subscription with Azure OpenAI access, the Azure CLI and Bash (Azure Cloud Shell works). This creates paid resources, so set a budget alert first.

```bash
az login
NAME=yourname ./infra/deploy.sh      # creates everything and writes .env
pip install -r requirements.txt
set -a; source <(sed 's/^\([A-Z_]*\)=\(.*\)$/\1="\2"/' .env); set +a
python scripts/ingest.py             # indexes docs/ into Azure AI Search
python scripts/evaluate.py "$ERP_BASE_URL"
```

Remove everything and stop charges: `az group delete -n yourname-rg`

Local run: copy `.env.example` to `.env`, fill in the Azure values, then `docker compose up --build` and open http://localhost:8080.

Tests: `python -m pytest tests` (offline, with a fake model and search).

## CI/CD

`.github/workflows/ci-cd.yml` runs on every pull request and push to `main`: the offline tests, then a real build of the container started with PostgreSQL and checked over HTTP. On `main` it then builds an image tagged with the commit, pushes it to your registry, and switches the Function App to it. The deploy job is skipped until you turn it on. No Azure password is stored in GitHub.

**Turn on deploys** (after `infra/deploy.sh` has created the resources; use the same `NAME`):

```bash
NAME=yourname
SUB=$(az account show --query id -o tsv)
APP_ID=$(az ad app create --display-name "$NAME-github" --query appId -o tsv)
az ad sp create --id "$APP_ID"
az role assignment create --assignee "$APP_ID" --role Contributor --scope "/subscriptions/$SUB/resourceGroups/$NAME-rg"
az ad app federated-credential create --id "$APP_ID" --parameters '{
  "name": "github-production",
  "issuer": "https://token.actions.githubusercontent.com",
  "subject": "repo:Hetpatel62@180785375/ai-workflows-azure@1510892587:environment:production",
  "audiences": ["api://AzureADTokenExchange"]
}'
echo "AZURE_CLIENT_ID=$APP_ID  AZURE_TENANT_ID=$(az account show --query tenantId -o tsv)  AZURE_SUBSCRIPTION_ID=$SUB"
```

Then in GitHub:

1. Settings > Environments: create `production` and add yourself as a required reviewer if you want to approve each deploy.
2. Settings > Secrets and variables > Actions > Variables: add the three values printed above, plus `AZURE_APP_NAME` (your `NAME`) and `AZURE_DEPLOY` = `true`.

The pipeline updates only the app image. App settings and the search index are still managed by `infra/deploy.sh` and `scripts/ingest.py`. To roll back, run `az functionapp config container set` with an earlier image tag.

## Add your own documents

Put files in `docs/` named `audience__name.md`, where audience is `public`, `staff` or `manager`, then run `python scripts/ingest.py`.

## Limits

- The ERP is a sample REST API over sample tables. Point `ERP_BASE_URL` at a real system and adapt `app/agent.py`.
- Access codes are shared secrets. A real deployment should use Microsoft Entra ID.
- The daily cap limits requests, not spend. Use an Azure budget alert too.
- Cost in `/api/metrics` only counts answer tokens and needs `PRICE_IN_PER_M` and `PRICE_OUT_PER_M`.
- Time saved is an estimate from `MANUAL_MINUTES`, not a measurement of real work.
- The offline tests check code paths with a fake model. They do not measure answer quality.

## Project layout

```
app/            API, RAG, LangGraph agent, database, model and search clients
scripts/        ingest.py (build the index), evaluate.py (measure accuracy)
eval/           evaluation questions
docs/           sample documents
infra/          Azure deployment script
tests/          offline tests
.github/        CI/CD workflow
```
