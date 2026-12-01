# Petit modèle pour le tri des termes (préenregistrement, 2026-12-01, 11 h 30)

Décision de l'auteur (01/12, 11 h 13 à 11 h 22) : une petite IA propre au domaine, entraînée sur nos données, branchée
sur le lecteur-local (pas sur le bot, déjà chargé). But à moyen terme : l'autonomie (le premier tri des termes ne
dépend plus d'un grand modèle). Écrit avant tout calcul ; aucun résultat regardé. Rien ne change dans la collecte.

## Données (`listes/valides.txt`, état du commit de ce préenregistrement)
2 635 décisions de l'auteur : 2 472 « + » (avec un rattachement) et 163 « - » (refusés, sans rattachement). Un
rattachement peut compter plusieurs compartiments séparés par « ; » (555 lignes) ; 654 chaînes distinctes.
Entrée du modèle : **le terme seul** (pas la note, pas les émetteurs, pas la langue).

## Deux tâches
1. **Refus** : le terme serait-il refusé (« - ») ? Les refus sont groupés (lignes 861 à 1030) : évaluation par
   validation croisée à 5 plis, tirage aléatoire stratifié, graine 20261201.
2. **Rattachement** (termes « + » seulement) : proposer 3 compartiments. Étiquettes : chaque élément du rattachement,
   au niveau **fiche** (partie avant le premier « : », par exemple `dette-emergents`) et au niveau **compartiment**
   (`dette-emergents:gisements`). Les rattachements `espace:pays:…` sont exclus de cette tâche (les pays sont déjà
   reconnus par le dictionnaire de lieux). Découpage **dans l'ordre du fichier** (les lots sont ajoutés à la suite) :
   80 % premiers pour l'apprentissage, 20 % derniers pour le test. Les termes du test dont aucun compartiment n'existe
   dans l'apprentissage (fiches nouvelles) sont comptés à part et sortent du critère.

## Modèles comparés (aucun réglage sur le test)
- **Repère simple** : les 3 compartiments les plus fréquents de l'apprentissage.
- **Repère lexical** : TF-IDF sur n-grammes de caractères (2 à 4) + k plus proches voisins (k = 10, cosinus, vote
  pondéré par la similarité).
- **Encodeur** : `intfloat/multilingual-e5-small` (environ 118 M de paramètres, sur processeur), préfixe « query: »,
  vecteurs normalisés, même k plus proches voisins (k = 10). Pour le refus : régression logistique (poids équilibrés)
  sur les mêmes vecteurs, et sur TF-IDF pour le repère.

## Mesures et critère (fixés avant calcul)
- Rattachement : **part des termes du test dont au moins un vrai compartiment figure dans les 3 proposés** (top-3),
  au niveau fiche et au niveau compartiment.
- Refus : rappel et précision sur les refusés, au seuil 0,5.
- **Critère « utile pour le premier tri »** : encodeur top-3 au niveau fiche ≥ 0,70 **et** au moins 5 points au-dessus
  du repère lexical ; refus : rappel ≥ 0,80 avec précision ≥ 0,50.
- Critère atteint → proposition à l'auteur : `proposer.py` ajoute aux candidats une colonne « proposition du petit
  modèle » (rattachement probable, refus probable). L'auteur valide toujours à la main (règle c).
- Critère non atteint → ajustement fin de l'encodeur sur les données d'apprentissage (GPU gratuit de Kaggle), nouveau
  préenregistrement avant tout calcul.

## Rapporté sans effet
Top-1 ; résultats par langue (en, fr, de, nom) ; termes du test à fiche nouvelle ; durée de calcul.

## Limites déclarées
Le terme seul est une entrée pauvre (un sigle ou un nom propre ne dit pas sa fiche) ; les lots ne sont pas datés terme
par terme, l'ordre du fichier sert de temps ; les refus sont peu nombreux (163) et surtout des rubriques de sites.

Un seul passage. Relance seulement pour une erreur de mesure prouvée, consignée ici avant.
Conflit d'intérêts déclaré : la procédure est rédigée par un modèle d'Anthropic.

## Résultat du passage unique (2026-12-01, run 46626563376, 45 s ; `resultats/petit-modele-tri-termes.json`)
**Critère non atteint, sur les deux tâches.**
- Rattachement, niveau fiche (392 termes de test ; 37 à fiche nouvelle, hors critère) : bon compartiment dans les 3
  propositions **0,29** pour l'encodeur, 0,20 pour le repère lexical, 0,10 pour le repère simple (seuil : 0,70).
  L'encodeur bat le repère lexical de 9 points, mais reste très loin du seuil. Par langue : de 0,26 (fr) à 0,35 (de).
- Rattachement, niveau compartiment : 375 des 429 termes de test ont un compartiment absent de l'apprentissage (les
  derniers lots ouvrent de nouvelles fiches) ; sur les 54 restants, 0,33. Mesure peu informative.
- Refus (163) : encodeur rappel 0,69, précision 0,27 (426 termes signalés) ; repère lexical 0,31 et 0,36.
**Lecture** : le terme seul ne porte pas assez d'information pour deviner sa fiche (sigles, noms propres, termes
partagés entre fiches). Suite prévue au préenregistrement : ajustement fin sur Kaggle. Alternative à soumettre à
l'auteur : enrichir l'entrée (note de rattachement, description Wikidata, titres d'articles où le terme apparaît),
nouveau préenregistrement dans les deux cas.
