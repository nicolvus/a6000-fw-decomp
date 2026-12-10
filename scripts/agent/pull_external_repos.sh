#!/bin/sh
# Clona o actualiza los repositorios externos auditados en references/external/.
#
#   sh scripts/agent/pull_external_repos.sh
#
# Los clones quedan fuera de Git (references/external/* está ignorado): son
# material de consulta, con licencias GPL, Apache-2.0, MIT o sin licencia según
# el repo. El índice y el veredicto están en references/external/README.md y en
# docs/capture/e26-r90-repos-externos.md. Este script solo lee de GitHub.
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
DEST="$ROOT/references/external"
mkdir -p "$DEST"

REPOS="
RafalB82/sony-a6000-re
voxivoid/a6000-qemu
Oein/a5000-cfw
Kagander/a6k-emulator
ivica00/bionz-x-research
NCWU2017/sony-a6000-film-studio
bonyback1/sony-pmca-ricoh-mod
masterflai/pmca-re-reloaded
hyxieshi/a6100-pp
Kagander/a6000-Mods
vasilylun/SonyA6000-MinSS-mod
CliffVale/sony-a6000-firmware-research
"

for repo in $REPOS; do
    name=${repo#*/}
    dir="$DEST/$name"
    if [ -d "$dir/.git" ]; then
        echo "== pull $repo"
        git -C "$dir" pull --ff-only
    else
        echo "== clone $repo"
        git clone --depth 50 "https://github.com/$repo.git" "$dir"
    fi
    git -C "$dir" log -1 --format='   %h %ad %s' --date=short
done
