#!/usr/bin/env bash
set -eo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
cd "$SPACE_ECO_ROOT/src"
opp_makemake -f --make-so --deep -o SpaceEco -M release \
    -I"$SPACE_ECO_INET_ROOT/src" -L"$SPACE_ECO_INET_ROOT/src" -lINET
make MODE=release -j"${SPACE_ECO_BUILD_JOBS:-2}"
