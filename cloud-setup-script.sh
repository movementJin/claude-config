#!/bin/bash
# Cloud environment setup script: paste this into the environment's
# "Setup script" field (claude.ai/code -> environment settings).
# It installs personal skills, CLAUDE.md and plugins into ~/.claude.
# 1) Use the checkout if this repo is attached to the session (works for private repos).
# 2) Otherwise clone it (the repo must be public for this path).
# Every step ends in "|| true" so a failure never blocks the session from starting.
if [ -f claude-config/install.sh ]; then
  bash claude-config/install.sh || true
else
  rm -rf /tmp/claude-config
  git clone --depth 1 https://github.com/movementJin/claude-config.git /tmp/claude-config \
    && bash /tmp/claude-config/install.sh || true
fi
