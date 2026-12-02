#!/bin/bash
set -euo pipefail
exec /usr/bin/python3 -I "${BASH_SOURCE[0]%/*}/ops.py" diagnose "$@"
