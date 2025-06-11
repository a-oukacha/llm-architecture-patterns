#!/usr/bin/env bash
set -e

PORT=3005
DIR="$(cd "$(dirname "$0")" && pwd)"

python3 -m http.server ${PORT} --directory "${DIR}"
