#!/usr/bin/env bash
# Copies the aggregated data into the home site repo and formats it to match.
#
# Usage: ./sync_to_home.sh [path/to/home]   (default: ../../home)
#
# Run aggregate_results.py first. This only copies files; commit and open a
# PR in the home repo yourself.

set -euo pipefail

script_dir="$(cd "$(dirname "$0")" && pwd)"
home_repo="$(cd "${1:-$script_dir/../../home}" && pwd)"
src="$script_dir/data/main"
dest="$home_repo/src/assets/artHistoryJobs"

if [[ ! -d "$dest" ]]; then
  echo "Not found: $dest (pass the home repo path as the first argument)" >&2
  exit 1
fi

cp "$src/aggregated_data.csv" "$dest/aggregated_data.csv"
cp "$src/main_data_by_school.json" "$dest/jobsByCountry.json"

# The site keeps jobsByCountry.json formatted by Prettier
(cd "$home_repo" && npx --no-install prettier --write --log-level warn \
  src/assets/artHistoryJobs/jobsByCountry.json)

echo "Copied to $dest"
git -C "$home_repo" status --short -- src/assets/artHistoryJobs
