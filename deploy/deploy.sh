#!/usr/bin/env bash
# Deploys the whole campus support system to Google Cloud Run.
#
# Run it in Google Cloud Shell (already signed in, already has gcloud):
#     bash deploy/deploy.sh
# It's safe to run again: each step skips or updates what already exists.
#
# What it creates (6 Cloud Run services, each with its OWN service account):
#   calendar-mcp  tickets-mcp            <- MCP tool servers (private)
#   advising  it-help  library           <- helper agents, A2A (private)
#   coordinator                          <- front desk + chat page (private; you open it with a proxy)
# Plus one Firestore database holding all the fake data (students, slots, tickets, books, events).

set -euo pipefail  # Stop at the first error, and treat unset variables as errors.

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
PROJECT_ID="campus-support-agents"  # Our Google Cloud project.
REGION="us-east4"                   # Northern Virginia data center (close to Richmond).
REPO="campus-agents"                # Artifact Registry folder that stores our container image.
# Each build gets its own version tag: the git commit ID (like "5e94dfc"), or the date and time
# if this folder isn't a git copy. Old versions stay in the registry, so we can roll back to one.
VERSION=$(git rev-parse --short HEAD 2>/dev/null || date +%Y%m%d-%H%M%S)
IMAGE="$REGION-docker.pkg.dev/$PROJECT_ID/$REPO/app:$VERSION"  # Full name of this build's image.
MODEL="gemini-3.8-flash"            # Gemini model all agents use.

gcloud config set project "$PROJECT_ID"  # Make every gcloud command below use our project.

# Each project has a number. Cloud Run URLs are built from it, so we can know every
# service's URL BEFORE deploying it: https://<service>-<project number>.<region>.run.app
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
url() { echo "https://$1-$PROJECT_NUMBER.$REGION.run.app"; }  # Usage: $(url advising)
sa() { echo "sa-$1@$PROJECT_ID.iam.gserviceaccount.com"; }     # Usage: $(sa advising)

# Settings every agent needs to call Gemini through our project (not the free API key).
GEMINI_ENV="GOOGLE_GENAI_USE_ENTERPRISE=1,GOOGLE_CLOUD_PROJECT=$PROJECT_ID,GOOGLE_CLOUD_LOCATION=global,GEMINI_MODEL=$MODEL"
# Settings EVERY service gets: send traces to Cloud Trace, and log message bodies (fake data only)
# so we can measure delays/sizes and build the message log. See agents/common/observability.py.
# OTEL_TRACES_SAMPLER=always_on: keep EVERY trace. (Cloud Run marks many incoming requests
# "not sampled", and by default OpenTelemetry obeys that and drops their spans.)
OBS_ENV="TRACE_TO_CLOUD=1,LOG_MESSAGES=1,OTEL_TRACES_SAMPLER=always_on"
# Services that keep data read/write Firestore instead of memory (see agents/common/datastore.py).
DATA_ENV="DATA_SOURCE=firestore"

# ---------------------------------------------------------------------------
echo "== 1. Turn on the Google Cloud services we use"
# ---------------------------------------------------------------------------
gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  aiplatform.googleapis.com iam.googleapis.com cloudbuild.googleapis.com \
  cloudtrace.googleapis.com logging.googleapis.com firestore.googleapis.com

# ---------------------------------------------------------------------------
echo "== 2. Build the container image and upload it"
# ---------------------------------------------------------------------------
# Create the image storage folder, only if it doesn't exist yet ("||" = "otherwise").
gcloud artifacts repositories describe "$REPO" --location "$REGION" >/dev/null 2>&1 || \
  gcloud artifacts repositories create "$REPO" --repository-format=docker --location "$REGION"
# Cloud Build builds the image from our Dockerfile on Google's servers and stores it
# in Artifact Registry. (Building with Docker inside Cloud Shell failed to upload:
# "connection refused" to the registry, so we let Google build it next to the registry.)
gcloud builds submit --tag "$IMAGE" .

# ---------------------------------------------------------------------------
echo "== 3. One service account (robot identity) per service"
# ---------------------------------------------------------------------------
for name in coordinator advising it-help library calendar-mcp tickets-mcp; do
  if ! gcloud iam service-accounts describe "$(sa $name)" >/dev/null 2>&1; then
    gcloud iam service-accounts create "sa-$name" --display-name "Campus $name"
    sleep 13  # Google allows only ~5 new service accounts per minute, so we pace ourselves.
  fi
done
sleep 15  # New service accounts take a few seconds to be visible everywhere.

# Only the 4 agents may call Gemini. The MCP servers can't.
for name in coordinator advising it-help library; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --quiet --condition=None \
    --member "serviceAccount:$(sa $name)" --role roles/aiplatform.user >/dev/null
done
# Every service may WRITE traces to Cloud Trace (it can't read anything with this role).
for name in coordinator advising it-help library calendar-mcp tickets-mcp; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --quiet --condition=None \
    --member "serviceAccount:$(sa $name)" --role roles/cloudtrace.agent >/dev/null
done

# Only the 3 services that keep data may use Firestore. "datastore.user" = read and write records,
# but NOT create/delete databases or change settings (that needs an admin role).
# The Coordinator, Advising and IT help agents never touch the database directly: they go through tools.
for name in calendar-mcp tickets-mcp library; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --quiet --condition=None \
    --member "serviceAccount:$(sa $name)" --role roles/datastore.user >/dev/null
done

# ---------------------------------------------------------------------------
echo "== 3b. Firestore database for all our fake data"
# ---------------------------------------------------------------------------
# Create the "(default)" database in Native mode, in our region, only if it doesn't exist yet.
# Small use like ours stays inside Firestore's free daily quota.
gcloud firestore databases describe --database="(default)" >/dev/null 2>&1 || \
  gcloud firestore databases create --database="(default)" --location="$REGION" --type=firestore-native
# Copy the fake starter data into it (uses YOUR Cloud Shell login, not a service account).
# This also resets starter records, like booked slots, to how they are in fake_data.py.
pip install --user --quiet google-cloud-firestore==2.34.2
GOOGLE_CLOUD_PROJECT="$PROJECT_ID" python3 scripts/seed_data.py

# ---------------------------------------------------------------------------
echo "== 4. Deploy the services"
# ---------------------------------------------------------------------------
# Shared options:
#   --no-allow-unauthenticated : private. Callers need an ID token AND the Invoker role.
#   --max-instances 1          : one copy only (caps cost; ticket numbering assumes one copy).
#   --cpu-boost                : extra CPU while a copy STARTS, so a "cold start" (first request
#                                after being idle) finishes sooner. Costs only a few seconds of CPU.
#   (For demo day, deploy/warm.sh keeps one copy always running, so there are no cold starts at all.)
COMMON=(--image "$IMAGE" --region "$REGION" --no-allow-unauthenticated --max-instances 1 --cpu-boost --quiet)

# MCP servers (tools).
gcloud run deploy calendar-mcp "${COMMON[@]}" --service-account "$(sa calendar-mcp)" \
  --command python --args mcp_servers/calendar/server.py --set-env-vars "$OBS_ENV,GOOGLE_CLOUD_PROJECT=$PROJECT_ID,$DATA_ENV"
gcloud run deploy tickets-mcp "${COMMON[@]}" --service-account "$(sa tickets-mcp)" \
  --command python --args mcp_servers/tickets/server.py --set-env-vars "$OBS_ENV,GOOGLE_CLOUD_PROJECT=$PROJECT_ID,$DATA_ENV"

# Helper agents (A2A). PUBLIC_URL goes into each Agent Card so the Coordinator knows where to call.
gcloud run deploy advising "${COMMON[@]}" --service-account "$(sa advising)" \
  --command python --args agents/serve_a2a.py,advising \
  --set-env-vars "$GEMINI_ENV,$OBS_ENV,PUBLIC_URL=$(url advising),CALENDAR_MCP_URL=$(url calendar-mcp)/mcp"
gcloud run deploy it-help "${COMMON[@]}" --service-account "$(sa it-help)" \
  --command python --args agents/serve_a2a.py,it_help \
  --set-env-vars "$GEMINI_ENV,$OBS_ENV,PUBLIC_URL=$(url it-help),TICKETS_MCP_URL=$(url tickets-mcp)/mcp"
gcloud run deploy library "${COMMON[@]}" --service-account "$(sa library)" \
  --command python --args agents/serve_a2a.py,library \
  --set-env-vars "$GEMINI_ENV,$OBS_ENV,PUBLIC_URL=$(url library),$DATA_ENV"

# Coordinator (uses the image's default command: the ADK chat page).
gcloud run deploy coordinator "${COMMON[@]}" --service-account "$(sa coordinator)" \
  --set-env-vars "$GEMINI_ENV,$OBS_ENV,ADVISING_A2A_URL=$(url advising),IT_HELP_A2A_URL=$(url it-help),LIBRARY_A2A_URL=$(url library),A2A_TIMEOUT_SECONDS=40"

# ---------------------------------------------------------------------------
echo "== 5. Who may call whom (least access)"
# ---------------------------------------------------------------------------
# allow <service> <caller>: give the caller's service account the Invoker role on that ONE service.
allow() {
  gcloud run services add-iam-policy-binding "$1" --region "$REGION" --quiet \
    --member "serviceAccount:$(sa $2)" --role roles/run.invoker >/dev/null
  echo "   $2 -> $1 allowed"
}
allow advising coordinator     # Coordinator may call the 3 helpers...
allow it-help coordinator
allow library coordinator
allow calendar-mcp advising    # ...Advising may call Calendar...
allow tickets-mcp it-help      # ...IT help may call Tickets. Nothing else is allowed.

echo
echo "Deployed image version: $VERSION"
echo "Done! Open the chat page with:"
echo "  gcloud run services proxy coordinator --region $REGION --port 8080"
echo "then click Web Preview (the eye icon) > Preview on port 8080."
