#!/usr/bin/env bash

set -e
set -o pipefail

export PROJECT_ID="my-resume-517100"
export PROJECT_NUMBER=$(gcloud projects describe "${PROJECT_ID}" --format="value(projectNumber)")
export REPO="jpchauvel/resume"
export POOL_ID="github-pool"
export PROVIDER_ID="github-provider"
export SA_NAME="github-actions-sa"

# Enable Required Google Cloud APIs
gcloud services enable iamcredentials.googleapis.com \
  cloudresourcemanager.googleapis.com \
  sts.googleapis.com \
  iam.googleapis.com \
  --project="${PROJECT_ID}"

# Create the Service Account
gcloud iam service-accounts create "${SA_NAME}" \
  --project="${PROJECT_ID}" \
  --display-name="GitHub Actions Service Account"

# Grant this service account the specific IAM role it needs for your workflow (for example, roles/storage.objectViewer or roles/run.developer):
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/run.developer"

# Create the Workload Identity Pool
gcloud iam workload-identity-pools create "${POOL_ID}" \
  --project="${PROJECT_ID}" \
  --location="global" \
  --display-name="GitHub Actions Pool"
