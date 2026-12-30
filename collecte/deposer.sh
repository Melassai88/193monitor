#!/bin/bash
# Dépose les données relevées, puis demande à l'hébergeur de rafraîchir le site.
set -e
git add docs/data
git diff --cached --quiet && { echo "rien de nouveau"; exit 0; }
git -c user.name="193monitor" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -q -m "$1"
for k in 1 2 3 4 5; do
  # si quelqu'un d'autre vient de déposer les mêmes fichiers, on garde les siens : le passage suivant rattrape
  if ! git -c user.name="193monitor" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" pull -q --rebase; then
    git rebase --abort; git fetch -q; git reset -q --hard origin/main; echo "relevé déjà déposé par un autre passage"; exit 0
  fi
  git push -q && break
  sleep $((k * 5))
done
gh api -X POST "repos/$GITHUB_REPOSITORY/pages/builds" --jq .status
