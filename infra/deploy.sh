#!/usr/bin/env bash
# One-time Azure setup. Creates PAID resources. Needs: az login. Run from the project root.
set -euo pipefail
: "${NAME:?set NAME to a unique lowercase name, 3-18 letters/digits}"
LOC="${LOC:-canadacentral}"; AI_LOC="${AI_LOC:-eastus2}"; RG="$NAME-rg"
rand() { openssl rand -hex 24; }
PGPASS="Aa1$(rand)"; ERP_KEY=$(rand); HOOK=$(rand); STAFF=$(rand); MANAGER=$(rand)
az extension add -n containerapp --upgrade
for p in Microsoft.App Microsoft.Web Microsoft.Search Microsoft.CognitiveServices Microsoft.DBforPostgreSQL; do az provider register -n $p --wait; done
az group create -n $RG -l $LOC
az storage account create -g $RG -n ${NAME}st -l $LOC --sku Standard_LRS
az acr create -g $RG -n ${NAME}acr --sku Basic --admin-enabled true
az acr build -r ${NAME}acr -t app:v1 .
az search service create -g $RG -n ${NAME}-search -l $LOC --sku basic
az cognitiveservices account create -g $RG -n ${NAME}-ai -l $AI_LOC --kind OpenAI --sku S0 --custom-domain ${NAME}-ai
deploy() { az cognitiveservices account deployment create -g $RG -n ${NAME}-ai --deployment-name "$1" --model-name "$1" --model-version "$2" --model-format OpenAI --sku-name GlobalStandard --sku-capacity 10; }
deploy gpt-5.4-mini 2026-03-17
deploy text-embedding-3-small 1
az postgres flexible-server create -g $RG -n ${NAME}-pg -l $LOC --admin-user app --admin-password "$PGPASS" --tier Burstable --sku-name Standard_B1ms --storage-size 32 --public-access 0.0.0.0 --yes
az postgres flexible-server db create -g $RG -s ${NAME}-pg -d app
az containerapp env create -g $RG -n ${NAME}-env -l $LOC
SERVER=${NAME}acr.azurecr.io
az functionapp create -g $RG -n $NAME --storage-account ${NAME}st --environment ${NAME}-env --workload-profile-name Consumption \
  --functions-version 4 --runtime python --image $SERVER/app:v1 --registry-server $SERVER \
  --registry-username ${NAME}acr --registry-password "$(az acr credential show -n ${NAME}acr --query 'passwords[0].value' -o tsv)"
AI_KEY=$(az cognitiveservices account keys list -g $RG -n ${NAME}-ai --query key1 -o tsv)
SEARCH_KEY=$(az search admin-key show -g $RG --service-name ${NAME}-search --query primaryKey -o tsv)
HOST=$(az functionapp show -g $RG -n $NAME --query defaultHostName -o tsv)
cat > .env <<ENV
AZURE_OPENAI_ENDPOINT=https://${NAME}-ai.openai.azure.com
AZURE_OPENAI_API_KEY=$AI_KEY
CHAT_DEPLOYMENT=gpt-5.4-mini
EMBED_DEPLOYMENT=text-embedding-3-small
AZURE_SEARCH_ENDPOINT=https://${NAME}-search.search.windows.net
AZURE_SEARCH_API_KEY=$SEARCH_KEY
AZURE_SEARCH_INDEX=docs
DATABASE_URL=postgresql+psycopg://app:$PGPASS@${NAME}-pg.postgres.database.azure.com:5432/app?sslmode=require
ERP_BASE_URL=https://$HOST
ERP_API_KEY=$ERP_KEY
WEBHOOK_SECRET=$HOOK
STAFF_CODE=$STAFF
MANAGER_CODE=$MANAGER
PUBLIC_APPROVAL=true
DAILY_LIMIT=200
MANUAL_MINUTES=6
ENV
mapfile -t SETTINGS < .env
az functionapp config appsettings set -g $RG -n $NAME --settings "${SETTINGS[@]}" -o none
echo "Live at https://$HOST  (secrets are in .env, never commit it)"
