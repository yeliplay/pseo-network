#!/usr/bin/env bash
# Install:  crontab -e  ->  17 */6 * * *  cd "/mnt/d/programatic seo" && bash ops/cron.sh
# WSL note: machine must stay awake; enable systemd cron or keep a WSL session open.
set -u
cd "$(dirname "$0")/.." || exit 1
python3 ops/run.py >> ops/run.log 2>&1
