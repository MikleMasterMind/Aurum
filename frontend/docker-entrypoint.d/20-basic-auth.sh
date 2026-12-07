#!/bin/sh
# Runs automatically before nginx starts (official nginx image convention).
# Cabinet authentication is now enforced by FastAPI, including for direct
# API calls. Keep the compatibility fragment empty for nginx configurations
# from older deployments that still include it.
set -eu
: > /etc/nginx/basic-auth.conf
