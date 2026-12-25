# Document assistant and ticket agent

Python, FastAPI on Azure Functions (container), Azure OpenAI, Azure AI Search, LangGraph, PostgreSQL, Docker, GitHub Actions.

## Deploy (once)
Needs an Azure subscription with Azure OpenAI quota, the Azure CLI, and Bash (Azure Cloud Shell works).

    az login
    NAME=hetaiflows ./infra/deploy.sh
    pip install -r requirements.txt
    set -a; source <(sed 's/^\([A-Z_]*\)=\(.*\)$/\1="\2"/' .env); set +a
    python scripts/ingest.py
    python scripts/evaluate.py "$ERP_BASE_URL"

The last step prints your real accuracy. Visitors then only need the link.
To remove everything and stop charges: az group delete -n hetaiflows-rg

## Local run
Copy .env.example to .env, fill in Azure OpenAI and Search, then `docker compose up --build` and open http://localhost:8080.
Run scripts/ingest.py once with the same variables.

## Tests
`python -m pytest tests` runs offline with a fake model and search.

## CI/CD
Set repository variable APP_NAME and secrets AZURE_CLIENT_ID, AZURE_TENANT_ID, AZURE_SUBSCRIPTION_ID (OIDC federated credential with Contributor on the resource group).

## Limits
- The ERP is a sample REST API with sample tables. Point ERP_BASE_URL at a real one and adapt app/agent.py.
- Access codes are simple shared secrets. Use Microsoft Entra ID for a real business.
- DAILY_LIMIT caps requests, not spend. Also set an Azure budget alert.
- Cost in /api/metrics covers answer tokens only, and needs PRICE_IN_PER_M and PRICE_OUT_PER_M.
- Time saved is an estimate from MANUAL_MINUTES.
