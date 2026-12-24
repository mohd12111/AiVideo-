#!/usr/bin/env bash
cd "$(dirname "${BASH_SOURCE[0]}")"
echo "Opening Open Video Studio at http://127.0.0.1:8765"
exec python3 ovs.py studio
