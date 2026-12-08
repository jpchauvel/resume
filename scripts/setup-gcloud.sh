#!/usr/bin/env bash
#
# Set up the Google Cloud project for the Release PDFs workflow.
#
# Creates (idempotently — safe to re-run) everything the WIF
# authentication path needs:
#   - required APIs,
#   - the github-actions-sa service account + roles/run.developer,
#   - the github-pool workload identity pool,
#   - the github-provider OIDC provider for GitHub's token issuer,
#     scoped to the jpchauvel/resume repository via an attribute
#     condition,
#   - roles/iam.workloadIdentityUser on the service account for that
#     repository's principalSet.
#
# Note: as of 2026-12-08 the release workflow authenticates to Google
# with a 3-legged OAuth refresh token instead (see
# scripts/google_oauth_token.py) — consumer-account service accounts
# cannot create Drive content. This script remains for the WIF path,
# which is configured but unused.

set -e
set -o pipefail

PROJECT_ID="my-resume-517100"
PROJECT_NUMBER=$(gcloud projects describe "${PROJECT_ID}" --format="value(projectNumber)")
REPO="jpchauvel/resume"
POOL_ID="github-pool"
PROVIDER_ID="github-provider"
SA_NAME="github-actions-sa"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
POOL_RESOURCE="projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL_ID}"
PRINCIPAL="principalSet://iam.googleapis.com/${POOL_RESOURCE}/attribute.repository/${REPO}"
ISSUER="https://token.actions.githubusercontent.com"

# Enable the required Google Cloud APIs (idempotent).
gcloud services enable iamcredentials.googleapis.com \
  cloudresourcemanager.googleapis.com \
  sts.googleapis.com \
  iam.googleapis.com \
  --project="${PROJECT_ID}"

# Create the service account if it does not exist yet.
if gcloud iam service-accounts describe "${SA_EMAIL}" \
    --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "service account ${SA_EMAIL} already exists"
else
  gcloud iam service-accounts create "${SA_NAME}" \
    --project="${PROJECT_ID}" \
    --display-name="GitHub Actions Service Account"
fi

# Grant the service account its application role, unless already bound.
if gcloud projects get-iam-policy "${PROJECT_ID}" \
    --flatten="bindings[].members" \
    --filter="bindings.role:roles/run.developer AND bindings.members:serviceAccount:${SA_EMAIL}" \
    --format="value(bindings.role)" | grep -q .; then
  echo "roles/run.developer already granted to ${SA_EMAIL}"
else
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="roles/run.developer" --quiet >/dev/null
  echo "granted roles/run.developer to ${SA_EMAIL}"
fi

# Create the workload identity pool if it does not exist yet.
if gcloud iam workload-identity-pools describe "${POOL_ID}" \
    --location=global --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "workload identity pool ${POOL_ID} already exists"
else
  gcloud iam workload-identity-pools create "${POOL_ID}" \
    --project="${PROJECT_ID}" \
    --location=global \
    --display-name="GitHub Actions Pool"
fi

# Create the OIDC provider for GitHub Actions, scoped to this repository
# via the attribute condition, if it does not exist yet.
if gcloud iam workload-identity-pools providers describe "${PROVIDER_ID}" \
    --location=global --workload-identity-pool="${POOL_ID}" \
    --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "provider ${PROVIDER_ID} already exists"
else
  gcloud iam workload-identity-pools providers create-oidc "${PROVIDER_ID}" \
    --project="${PROJECT_ID}" \
    --location=global \
    --workload-identity-pool="${POOL_ID}" \
    --issuer-uri="${ISSUER}" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.workflow=assertion.workflow" \
    --attribute-condition="assertion.repository==\"${REPO}\"" \
    --display-name="GitHub (jpchauvel/resume)"
fi

# Allow that repository's workflows to impersonate the service account
# (Workload Identity User), unless the binding already exists.
if gcloud iam service-accounts get-iam-policy "${SA_EMAIL}" \
    --project="${PROJECT_ID}" \
    --flatten="bindings[].members" \
    --filter="bindings.role:roles/iam.workloadIdentityUser AND bindings.members:${PRINCIPAL}" \
    --format="value(bindings.role)" | grep -q .; then
  echo "roles/iam.workloadIdentityUser already granted to ${PRINCIPAL}"
else
  gcloud iam service-accounts add-iam-policy-binding "${SA_EMAIL}" \
    --project="${PROJECT_ID}" \
    --role="roles/iam.workloadIdentityUser" \
    --member="${PRINCIPAL}" --quiet >/dev/null
  echo "granted roles/iam.workloadIdentityUser to ${PRINCIPAL}"
fi

echo "Done. WIF provider resource:"
echo "  ${POOL_RESOURCE}/providers/${PROVIDER_ID}"
echo "Service account: ${SA_EMAIL}"
