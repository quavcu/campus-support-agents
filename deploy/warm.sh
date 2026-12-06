#!/usr/bin/env bash
# Demo-day switch: keep every service "warm" (always running) so no student waits for a cold start.
#
# A "cold start" happens when a Cloud Run service has been idle and shut down: the next request
# must wait while Google starts a new copy (loads Python, ADK, our code). Normally that's fine
# and free. On demo day we'd rather pay a little to skip it.
#
# Usage (in Cloud Shell):
#     bash deploy/warm.sh on     # 1 hour before the demo
#     bash deploy/warm.sh off    # right after the demo  <-- don't forget, it costs money while on
#
# Cost while ON: about $0.08 per hour for all 6 services (idle copies are billed at a low rate:
# ~$0.0000025 per vCPU-second and per GiB-second). A full day left on is about $2.

set -euo pipefail  # Stop at the first error.

REGION="us-east4"
SERVICES="coordinator advising it-help library calendar-mcp tickets-mcp"

case "${1:-}" in
  on)  MIN=1 ;;  # Keep at least 1 copy running.
  off) MIN=0 ;;  # Back to normal: shut down when idle (costs nothing when nobody uses it).
  *)   echo "Usage: bash deploy/warm.sh on|off"; exit 1 ;;
esac

for name in $SERVICES; do
  # --min-instances: the smallest number of copies Cloud Run keeps running, even with no requests.
  gcloud run services update "$name" --region "$REGION" --min-instances "$MIN" --quiet >/dev/null
  echo "   $name: min-instances=$MIN"
done
echo "Done. Warm mode is $1."
