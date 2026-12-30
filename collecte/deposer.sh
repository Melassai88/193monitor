#!/bin/bash
# Dépose les données relevées, puis demande à l'hébergeur de rafraîchir le site.
# On repart toujours de la dernière version en ligne et on n'y pose que les fichiers relevés à ce passage : aucun conflit possible.
deposer() {          # dans une fonction : le script est lu en entier avant que git ne remplace les fichiers
set -e
git add docs/data
git diff --cached --quiet && { echo "rien de nouveau"; exit 0; }
F=$(mktemp -d)
git diff --cached --name-only --diff-filter=d | tar -cf "$F/releve.tar" -T -
for k in 1 2 3 4 5; do
  git fetch -q origin main && git reset -q --hard origin/main && tar -xf "$F/releve.tar" && git add docs/data
  git diff --cached --quiet && { echo "déjà en ligne"; exit 0; }
  git -c user.name="193monitor" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -q -m "$1"
  git push -q origin HEAD:main && { gh api -X POST "repos/$GITHUB_REPOSITORY/pages/builds" --jq .status; exit 0; }
  sleep $((k * 5))
done
echo "dépôt impossible"; exit 1
}
deposer "$@"
