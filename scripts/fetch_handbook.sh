#!/usr/bin/env bash
# Shallow sparse clone: only the handbook sections in the week 9 corpus.
set -euo pipefail

DEST="data/raw/handbook"
if [ ! -d "$DEST/.git" ]; then
  git clone --depth 1 --filter=blob:none --sparse \
    https://gitlab.com/gitlab-com/content-sites/handbook.git "$DEST"
fi

git -C "$DEST" sparse-checkout set --no-cone \
  '/content/handbook/engineering/*.md' \
  '/content/handbook/engineering/workflow/' \
  '/content/handbook/engineering/deployments-and-releases/' \
  '/content/handbook/engineering/error-budgets/' \
  '/content/handbook/engineering/monitoring/' \
  '/content/handbook/engineering/careers/' \
  '/content/handbook/people-group/' \
  '/content/handbook/finance/' \
  '/content/handbook/legal/' \
  '!/content/handbook/legal/legacy/' \
  '/content/handbook/marketing/brand-experience/' \
  '/content/handbook/marketing/corporate-communications/' \
  '/content/handbook/marketing/digital-experience/'

git -C "$DEST" rev-parse HEAD > data/raw/handbook.commit
echo "Pinned handbook commit: $(cat data/raw/handbook.commit)"
