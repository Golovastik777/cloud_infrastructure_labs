#!/bin/sh
# ./demo.sh vm-create | vm-show | untagged | budget | vm-delete
cd "$(dirname "$0")" && exec docker compose exec moto python /lab/scripts/demo.py "$@"
