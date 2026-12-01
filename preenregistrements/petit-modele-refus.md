# Petit modèle, tâche 2 : le refus (préenregistrement, 2026-12-01, 17 h 30)

Accord de l'auteur (17 h 20). Tâche prévue dès le préenregistrement du matin (`petit-modele-tri-termes.md`, tâche 1
« Refus ») ; la tâche « rattachement » est en service (amendement 2). Écrit avant tout calcul : seuls les effectifs
ci-dessous ont été comptés.

## Question
Le terme doit-il être refusé (« − » : déchet, rubrique de site, identifiant, ou hors du périmètre des fiches) ?

## Données (`listes/valides.txt`, état du commit de ce préenregistrement)
- **Apprentissage = décisions de Claude** (tri délégué du 2026-12-01) : 2 303 « − », 1 025 « + ». C'est la
  distillation voulue par l'auteur : transférer le tri de Claude au petit modèle.
- **Test = décisions de l'auteur** (hors celles prises en voyant le modèle) : 175 « − », 2 628 « + ». Aucun terme
  commun avec l'apprentissage (vérifié : 0). Les termes du test identiques, à la casse près, à un terme
  d'apprentissage seraient retirés et comptés à part.
- Limite déclarée : les deux ensembles ne viennent pas des mêmes lots (l'auteur a surtout jugé des termes proposés
  d'après les fiches ou Wikidata ; Claude, le lot de presse du 1ᵉʳ décembre). Le test mesure donc aussi ce décalage.
  Les refus de l'auteur sont groupés dans quelques lots.

## Entrée
**Le terme seul** (pas la source, pas les émetteurs : l'essai 2 a montré qu'une colonne peut n'être qu'une étiquette
de lot).

## Modèles (aucun réglage sur le test)
- **Repère « règle »** : la règle fixe de déchets de l'amendement 1 (`DECHET` dans `petit_modele_prospectif.py`).
- **Repère lexical** : TF-IDF sur n-grammes de caractères (2 à 4) + régression logistique (poids équilibrés).
- **Encodeur** : `intfloat/multilingual-e5-small` figé, préfixe « query: », vecteurs normalisés + régression
  logistique (poids équilibrés, max_iter 2000).
- Variante rapportée sans effet : encodeur dont l'apprentissage ajoute en « + » les termes simulés
  (`listes/simules-claude*.jsonl`).

## Mesures et critère (fixés avant calcul)
- Seuil 0,5 : rappel et précision sur les refusés ; aire sous la courbe ROC.
- **Critère** (repris du matin) : encodeur **rappel ≥ 0,80 avec précision ≥ 0,50**, et aire ROC au moins 0,05
  au-dessus du repère lexical.
- Rapporté sans effet : précision et rappel au seuil 0,9 (usage envisagé : refus automatique seulement quand le
  modèle est très sûr) ; exemples des 20 pires erreurs dans chaque sens.

## Suite selon le résultat
- Critère atteint → nouveau préenregistrement pour une mise en service (refus proposé dans la page, jamais
  appliqué seul tant que l'échantillon au hasard n'a pas tranché).
- Non atteint → pas de rattrapage sur ces données ; piste suivante soumise à l'auteur (ajustement fin sur les données
  de Claude, ou entrée enrichie par la source).

Un seul passage. Relance seulement pour une erreur de mesure prouvée, consignée ici avant.
Conflit d'intérêts déclaré : la procédure est rédigée par un modèle d'Anthropic, et les étiquettes d'apprentissage
sont des décisions de Claude.

Précision avant calcul (17 h 40) : une ligne par terme distinct (la dernière décision retenue), d'où les effectifs
effectifs du passage : apprentissage 3 312 termes (2 298 refus), test 2 767 termes (171 refus), 0 terme commun.
