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

## Résultat du passage unique (2026-12-01, run 46690686253, 50 s ; `resultats/petit-modele-refus.json`)
**Critère non atteint.**
- Encodeur, seuil 0,5 : rappel 0,67, précision 0,09 (1 219 termes signalés pour 171 refus) ; AUC 0,70.
- Repère lexical : rappel 0,73, précision 0,08 ; AUC 0,61. Règle fixe : rien (3 termes signalés, aucun refusé).
- Encodeur + simulés (sans effet) : AUC 0,75, précision 0,12. Au seuil 0,9, presque rien n'est signalé.
**Lecture.** Les étiquettes d'apprentissage et de test ne suivent pas la même règle :
- l'auteur garde les rubriques **thématiques** génériques (« Sport », « Industry », « Education », « Presse ») en
  « + » « étiquette seule » (règle du 2026-11-22, 2 h 45), et refuse les **noms d'émissions ou de rubriques maison**
  (« Débat du jour », « Pourquoi RFI dit ça ? ») ;
- le tri délégué de Claude n'a jamais appliqué « étiquette seule » (0 ligne) : il a refusé les rubriques thématiques
  avec les rubriques maison. Le modèle a appris cette règle-là ; ses « faux refus » les plus sûrs sont précisément
  les rubriques thématiques que l'auteur garde.
Erreur de Claude dans le tri délégué, sans rapport avec la capacité du modèle. Pas de rattrapage sur ces données.

## Essai 2 (préenregistrement, 2026-12-01, 17 h 50, accord de l'auteur à 17 h 29)
Cause de l'échec de l'essai 1 : étiquettes d'apprentissage contraires à la règle de l'auteur du 2026-11-22. Avant tout
nouveau calcul, Claude a repris ses 2 303 refus : **349** rubriques thématiques génériques passent en « + » « étiquette
seule » avec un rattachement (exemples : « Empresas », « Health and Medicine », « Vaccination », « Defense Policy ») ;
les rubriques maison, noms d'émissions, chemins, personnes privées, lieux et sujets hors fiches restent refusés.
Reprise faite en lisant les termes, **sans** regarder les scores ni les erreurs du modèle terme par terme au-delà des
20 exemples publiés dans le résultat de l'essai 1 (dont seuls des termes du test, non modifiés). Le test (décisions
de l'auteur) est inchangé.
- Apprentissage : 3 312 termes distincts, 1 949 refus (1 954 lignes). Test : 2 767 termes, 171 refus.
- Même entrée, mêmes modèles, mêmes seuils, **même critère** que l'essai 1. Un seul passage ; sortie
  `resultats/petit-modele-refus-2.json`.
- Limite : la reprise vise justement le désaccord révélé par l'essai 1 ; un succès dirait que le modèle suit la règle
  de l'auteur une fois les étiquettes corrigées, pas qu'il a été testé sur des données neuves. La preuve neuve viendra
  de l'échantillon hebdomadaire au hasard (les « non » de l'auteur y comptent aussi).

## Résultat de l'essai 2 (2026-12-01, run 46692512371 ; `resultats/petit-modele-refus-2.json`)
**Critère non atteint ; quasi aucun changement.** Encodeur, seuil 0,5 : rappel 0,63, précision 0,10 ; AUC 0,70
(essai 1 : 0,67, 0,09, 0,70). Lexical : AUC 0,61. Encodeur + simulés (sans effet) : AUC 0,76, précision 0,13.
**Lecture.** La reprise « étiquette seule » était juste pour la carte mais n'était pas la cause principale. Les deux
refus ne désignent pas la même chose :
- les refus de l'auteur portent surtout sur des noms **ambigus à compter** (« Banque mondiale », « Congress », « EC »,
  sigles et alias Wikidata : « compterait autre chose que l'acteur ») et des émissions (« Débat du jour ») ;
- ceux de Claude portent sur des rubriques de presse, des signatures, des lieux et des personnes peu connues ; le
  modèle refuse donc les noms propres et mots allemands que l'auteur garde (« gernot döllner », « Kamoa-Kakula »).
Le refus de l'auteur dépend de l'usage du terme dans le comptage, pas de sa forme : le terme seul ne suffit pas, et le
tri de Claude ne l'enseigne pas. **Piste close sur ces données** ; pas de nouvel essai. Les « non » de l'échantillon
hebdomadaire au hasard (même flux, même juge) serviront de données propres ; nouvel examen à soumettre à l'auteur
quand il y en aura assez (ordre de grandeur : 150 décisions).
