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

## Essai 2 : entrée enrichie par le contexte (préenregistrement, 2026-12-01, 11 h 45, décision de l'auteur à 11 h 30)
L'auteur décide : le contexte d'abord, l'ajustement fin ensuite (essai 3, préenregistré à part). Écrit avant tout
calcul sur l'entrée enrichie ; seules les **couvertures** ont été comptées (pas de résultat).
- **Entrée** : `terme | description Wikidata | émetteurs | jusqu'à 5 titres d'articles`, les éléments absents omis.
  - description Wikidata : le seul texte entre parenthèses après `wikidata:Q…` dans la note (391 termes). **Le reste
    de la note est exclu** : il dit souvent la décision (« rubrique maison », « proposé d'après la fiche »).
  - émetteurs : la 6ᵉ colonne de `valides.txt` (domaines où le terme a été vu au moment de la proposition ; 1 624).
  - titres : ceux des articles où le collecteur a relevé le terme (`comptes/situations.jsonl`, champ `termes`),
    retrouvés par leur lien dans le puits du bot (`registre/puits/*.jsonl.gz` ; 2 912 situations sur 7 528 ont un
    titre ; 869 termes sur 2 635 ont au moins un titre). Les 5 plus récents, par ordre de date.
- **Même découpage, mêmes graines, mêmes k, mêmes seuils** que l'essai 1. Concurrents : repère lexical sur l'entrée
  enrichie, encodeur sur l'entrée enrichie. Le critère compare l'encodeur enrichi au repère lexical enrichi.
- **Rapporté** : le gain sur l'encodeur à terme seul (essai 1 : 0,29) ; les résultats séparés pour les termes avec et
  sans titre.
- **Limite** : les titres ont été collectés après la décision pour les premiers lots ; en usage réel, les titres
  existent au moment de la proposition (le candidat est vu dans des articles), donc l'information est disponible.

## Résultat de l'essai 2 (2026-12-01, run 46635407425 ; `resultats/petit-modele-tri-termes-contexte.json`)
**Critère non atteint ; l'entrée enrichie fait moins bien que le terme seul.**
- Rattachement, fiche (392) : encodeur **0,11** (essai 1 : 0,29), repère lexical 0,17 (essai 1 : 0,20).
  Avec titre (129) : encodeur 0,19, lexical 0,21 ; sans titre (263) : encodeur 0,07, lexical 0,14.
- Refus : encodeur rappel 0,87, précision 0,25 (577 signalés) ; lexical 0,74 et 0,27.
**Cause constatée après coup (description, sans recalcul)** : la colonne « émetteurs » n'est pas un contexte mais une
étiquette de lot. Elle n'a que 46 valeurs distinctes, dont 4 couvrent 1 243 termes (`wikidata.org` 403,
`correctiv.org` 399, `indices` 264, `globalvoices.org` 177). Les plus proches voisins se regroupent par lot de
validation, et les lots du test ne sont pas ceux de l'apprentissage. Le choix de cette colonne était une erreur de
conception (de Claude) ; le résultat est gardé tel quel, sans relance.
Pour l'essai 3 : retirer la colonne « émetteurs » ; garder terme, description Wikidata et titres.

## Essai 3 : ajustement fin de l'encodeur (préenregistrement, 2026-12-01, 12 h 40, décision de l'auteur à 12 h 24)
Écrit avant tout calcul de l'essai 3. Sur les machines de GitHub (processeur), sans carte graphique ni compte Kaggle :
le modèle est petit (118 M) et les entrées courtes, l'ajustement tient en quelques dizaines de minutes.
- **Entrée** : `terme | description Wikidata | jusqu'à 5 titres` (essai 2 **sans** la colonne « émetteurs »).
  128 jetons au plus, préfixe « query: ».
- **Modèle ajusté** : `intfloat/multilingual-e5-small`, moyenne des vecteurs de jetons, une couche linéaire de sortie.
  - Rattachement : une sortie par fiche vue dans l'apprentissage, perte BCE multi-étiquettes ; 4 époques, lots de 16,
    AdamW, taux 3e-5 pour l'encodeur et 1e-3 pour la couche de sortie, graine 20261201, aucun réglage sur le test.
    Proposition = les 3 fiches de plus forte probabilité.
  - Refus : une sortie binaire, perte BCE pondérée (poids des refus = nombre d'acceptés / nombre de refus) ; 2 époques ;
    validation croisée 5 plis (mêmes plis que les essais 1 et 2), seuil 0,5.
- **Témoins, même entrée** : encodeur **non ajusté** + 10 plus proches voisins (comme l'essai 1) ; encodeur non ajusté
  + régression logistique (une par fiche) ; repère lexical.
- **Mêmes découpage, mesures et seuils** qu'aux essais 1 et 2 (top-3 au niveau fiche ≥ 0,70 et au moins 5 points
  au-dessus du repère lexical ; refus : rappel ≥ 0,80 et précision ≥ 0,50).
- **Rapporté** : l'apport de l'ajustement (ajusté contre non ajusté, même entrée) ; avec et sans titre ; par langue ;
  durée. Un seul passage.

## Résultat de l'essai 3 (2026-12-01, run 46637249351, 59 min ; `resultats/petit-modele-tri-termes-ajuste.json`)
**Critère non atteint.** Rattachement, fiche (392 termes de test, 67 fiches) :
- encodeur **ajusté 0,07**, en dessous du repère simple de l'essai 1 (0,10) ;
- témoins sur la même entrée (terme, Wikidata, titres) : non ajusté + voisins 0,18 ; non ajusté + logistique 0,21 ;
  lexical 0,18. Pour rappel, essai 1 (terme seul, non ajusté + voisins) : 0,29.
Refus (163) : ajusté rappel **0,77**, précision **0,46** (269 signalés) : le plus proche du seuil (0,80 et 0,50),
sans l'atteindre.
**Lecture** :
1. L'ajustement a dégradé le rattachement (− 10 points contre le même encodeur non ajusté). Un apprentissage raté
   (sortie quasi constante sur 67 fiches déséquilibrées) est possible mais **non prouvé** : les probabilités n'ont pas
   été gardées. Pas de relance.
2. Les titres concaténés n'aident pas : le même encodeur non ajusté passe de 0,29 (terme seul) à 0,18 avec contexte.
3. Le repère simple à 0,10 montre que les lots du test portent sur d'autres fiches que ceux de l'apprentissage :
   deviner la fiche d'un terme d'un lot nouveau est difficile par nature.
Piste close pour le rattachement sous cette forme. Seul le refus s'approche d'un usage (pré-filtre des rubriques).

## Essai 4 : substrat élargi, inventaire et données simulées (préenregistrement, 2026-12-01, 13 h 45)
Hypothèse de l'auteur (13 h 36) : le substrat d'apprentissage est trop maigre ; des cas produits par Claude
transféreraient sa compétence de classement au petit modèle. Décision de l'auteur à 13 h 38. Écrit **avant** la
production des données simulées et avant tout calcul.
- **Substrats comparés** (l'entrée est toujours le **terme seul**, meilleure entrée des essais 1 à 3) :
  - S1 : décisions de l'auteur, part d'apprentissage (comme l'essai 1) ;
  - S2 : S1 + l'**inventaire des fiches** (`listes/inventaire-fiches.csv`, 2 721 éléments validés, étiquette = fiche ;
    texte de l'élément tronqué à 200 caractères) ;
  - S3 : S2 + les **données simulées** ;
  - S4 : données simulées seules (mesure de ce que Claude transmet).
- **Données simulées** (`listes/simules-claude.jsonl`) : pour chacune des 69 fiches de l'inventaire, environ 25 à 30
  termes plausibles (acteurs, sigles, lieux, expressions ; en anglais, français et allemand), produits par Claude
  **à partir des seuls noms de fiches et de compartiments**, sans lire `valides.txt`. Réserve déclarée : Claude a vu
  plus tôt dans la journée quelques lignes de `valides.txt` (exemples de refus, les 12 rattachements les plus
  fréquents, le terme « EPL »).
- **Test inchangé** : les 20 % les plus récents des décisions de l'auteur, niveau fiche, top-3, mêmes 392 termes.
  Jamais de note sur des données simulées. Les pseudo-fiches `à identifier` et `émetteur` restent dans le test
  telles quelles.
- **Apprentissage** : encodeur `multilingual-e5-small` non ajusté + régression logistique une par fiche (meilleur
  témoin de l'essai 3) ; et, pour S3 seulement, encodeur ajusté (mêmes réglages que l'essai 3), avec **précision
  top-3 sur l'apprentissage et probabilités du test gardées** pour diagnostiquer un apprentissage raté.
- **Critère** : le meilleur bras ≥ 0,70 et au moins 5 points au-dessus du repère lexical (TF-IDF caractères +
  voisins, appris sur S1). **Rapporté** : le gain S2 − S1, S3 − S2 (apport propre des données simulées), S4 seul.
- Refus non mesuré dans cet essai (les données simulées ne contiennent pas de refus). Un seul passage.

## Résultat de l'essai 4 (2026-12-01, run 46649152788, 38 min ; `resultats/petit-modele-tri-termes-substrat.json`)
**Critère non atteint, de justesse** (meilleur bras 0,696 pour un seuil de 0,70 ; pas d'arrondi).
Top-3 au niveau fiche, 392 termes de test, encodeur non ajusté + logistique :
- S1 décisions seules **0,32** ; S2 + inventaire **0,39** ; S3 + données simulées **0,63** ; **S4 données simulées
  seules 0,70 (0,696)** ; repère lexical 0,20. Encodeur ajusté sur S3 : 0,50 (0,80 sur l'apprentissage : il apprend,
  mais généralise moins bien que la logistique).
**Lecture** :
1. L'hypothèse de l'auteur est confirmée sur le fond : le substrat était trop maigre. Les données simulées font
   passer de 0,32 à 0,63-0,70, soit le doublement du score.
2. Les données simulées seules font mieux que mélangées aux décisions : les anciens lots tirent le modèle vers les
   fiches des anciens lots.
3. **Réserve (constat descriptif, sans recalcul)** : 87 des 429 termes de test sont identiques à un terme simulé
   (« Rheinmetall », « gallium », « Mauna Loa »…). Ce n'est pas une fuite (`valides.txt` n'a pas été lu pour produire les
   données), mais une partie du score vient de noms canoniques que Claude a trouvés de lui-même ; le score sur des
   termes réellement nouveaux est probablement plus bas.
Pas de relance. Suite à décider par l'auteur : test **prospectif** sur les prochains lots validés (termes jamais vus
par personne au moment de la prévision).

## Essai 5 : données simulées enrichies et test prospectif (préenregistrement, 2026-12-01, 15 h 10)
Décision de l'auteur (14 h 31) : enrichir encore les exemples simulés, y compris des situations pas encore
rencontrées, puis passer au test prospectif. Écrit avant toute prédiction.
- **Données v2** (`listes/simules-claude-v2.jsonl`, empreinte des deux fichiers `40864f3c86eefcff`) : 3 720 termes,
  5 par compartiment pour les 744 compartiments de l'inventaire, et 414 termes « anticipation » (6 par fiche :
  crises, ruptures, événements pas encore survenus). Produits par Claude à partir des seuls noms de fiches et de
  compartiments, sans lire `valides.txt`. **Pas de nouvelle mesure sur les 392 termes de test des essais 1 à 4** (pour
  ne pas régler le modèle sur ce test).
- **Modèle figé** : encodeur `multilingual-e5-small` non ajusté + une régression logistique par fiche, appris sur les
  données simulées v1 et v2 seules (meilleur bras de l'essai 4), entrée = le terme seul.
- **Prédiction** (`petit_modele_prospectif.py predire`, chaque jour) : pour chaque terme marqué « ? » dans un fichier
  de `listes/` et **pas encore décidé** dans `valides.txt`, 3 fiches proposées, horodatées, écrites une seule fois dans
  `resultats/petit-modele-prospectif.jsonl` (journal en ajout seul). Les propositions ne sont pas montrées dans les
  fichiers de candidats pendant le test, pour ne pas influencer la décision de l'auteur.
- **Évaluation** (`evaluer`) : décisions « + » de l'auteur prises après la prédiction, rattachement hors `espace:`.
  **Critère : top-3 au niveau fiche ≥ 0,70 sur les 100 premiers termes jugés.** Rapporté : top-1, nombre de termes
  proposés puis refusés.
- Atteint → proposition à l'auteur d'afficher la colonne « proposition du petit modèle » dans les candidats. Non
  atteint → retour à l'auteur, sans réglage sur ces 100 termes.
- Limite : le rythme dépend des nouveaux lots de candidats ; 100 termes jugés peuvent demander plusieurs semaines.
- Correction avant toute prédiction (2026-12-01, 15 h 00) : les candidats sont lus dans `candidats.txt`,
  `termes-proposes.txt` et `tri-propose.txt` seulement (`fondements-proposes.txt` contient des relations, pas des termes).
- Page de validation (2026-12-01, 15 h 20, demande de l'auteur) : `docs/valider.html` enregistre les décisions de
  l'auteur directement dans `valides.txt` (jeton GitHub gardé dans son navigateur). Elle n'affiche jamais les
  propositions du modèle et **bloque la décision d'un terme tant que le modèle n'a pas fait la sienne** (le journal
  n'est lu que pour la liste des termes déjà proposés). Le passage du modèle suit désormais chaque passage de « proposer ».
- Tri délégué (2026-12-01, 17 h, demande de l'auteur à 16 h 24 : 3 518 candidats, « c'est trop ») : 150 termes tirés au
  hasard (graine 20261201) sont laissés à l'auteur ; Claude tranche les 3 365 autres (1 117 « + », 2 248 « − »), notés
  « décision de Claude » dans `valides.txt` et **exclus du test** (Claude a aussi produit les données d'apprentissage :
  ses décisions ne mesureraient que son accord avec lui-même). Le test ne compte que les décisions de l'auteur.
- Incident (2026-12-01, 16 h 39) : la page de validation a écrasé `valides.txt` (au-delà de 1 Mo, l'API GitHub renvoie
  un contenu vide). Fichier restauré à l'identique + les 170 décisions de l'auteur ; page corrigée (lecture par blob,
  taille vérifiée, refus de tout enregistrement qui raccourcirait le fichier).
- Premier bilan (170 décisions de l'auteur, termes Wikidata pris dans l'ordre de la page, **pas au hasard**, rattachement
  pré-rempli visible) : 158 jugés, top-3 0,83 sur les 100 premiers, 0,696 sur l'ensemble.
- 16 h 50 : l'auteur délègue aussi les 144 termes tirés au hasard restants (« Je te laisse trier ») ; décidés par Claude,
  donc hors test. **Il n'y a donc plus d'échantillon au hasard jugé par l'auteur** : le test ne repose que sur des choix
  non aléatoires. Deux validations de l'auteur dues à un rattachement pré-rempli erroné (« Le Met » → bancs_ia,
  « Maladie de Moschcowitz » → TTP) sont corrigées en « − » avec son accord ; elles sortent du test. Les deux étaient
  des échecs du modèle : le bilan passe de 0,696 à 0,705 sur l'ensemble (156 jugés), 83/100 inchangé sur les 100 premiers.
  Le chiffre d'avant correction reste le chiffre de référence.

### Amendement 1 (2026-12-01, 17 h, avant tout tirage) : échantillon hebdomadaire au hasard

- Accord de l'auteur (16 h 52) : chaque semaine, **20 termes tirés au hasard** lui sont présentés sur `docs/semaine.html`.
- Tirage : `petit_modele_prospectif.py tirer`, une fois par semaine ISO, parmi les termes **déjà proposés par le modèle**
  (journal) et non décidés, hors déchets évidents filtrés par règle fixe (identifiants hexadécimaux, chemins « /… »,
  rubriques « a > b », catégories arXiv). Graine = la semaine (« 2026-W49 ») : tirage reproductible.
- Réponse de l'auteur : garder oui / non ; si oui, **une fiche** choisie dans la liste complète des fiches (pas une liste
  courte : une liste courte construite à partir des propositions du modèle les ferait voir). Compartiment facultatif.
- Les propositions du modèle ne sont jamais affichées sur cette page.
- Mesure : top-3 au niveau de la fiche, calculée **séparément** sur les seuls termes de l'échantillon au hasard
  (« hasard » dans le bilan). Critère inchangé : top-3 ≥ 0,70 sur les 100 premiers termes « + » jugés au hasard.
  Au rythme prévu (≈ 8 « + » par semaine), compter environ trois mois. Bilan intermédiaire possible, non décisif.
- Les 20 termes de la semaine ne sont jamais triés par Claude.

### Amendement 2 (2026-12-01, 17 h 25, accord de l'auteur à 17 h 18) : mise en service du rattachement

- La page de validation affiche désormais, pour chaque terme, les 3 fiches proposées par le petit modèle, et signale
  quand le rattachement pré-rempli (Wikidata ou autre) n'est dans aucune d'elles (cas « Le Met », « Moschcowitz »).
- Les décisions prises en voyant ces propositions sont notées « proposition du petit modèle visible » et **sortent du
  test**, comme celles de Claude. Le tri délégué de Claude s'appuie aussi sur ces propositions.
- La mesure ne repose plus que sur l'échantillon hebdomadaire au hasard (amendement 1), où le modèle reste invisible.
- La tâche 1 (rattachement) est considérée comme en service ; son verdict viendra de l'échantillon au hasard. Tâche
  suivante : le refus (préenregistrement à part, avant tout calcul).

### Amendement 3 (2026-12-01, 17 h 50, avant tout tirage ; accord de l'auteur à 17 h 40) : rythme quotidien
- 20 termes tirés au hasard **chaque jour** (graine = la date UTC) au lieu de chaque semaine ; mêmes règles que
  l'amendement 1 (vivier, filtre de déchets, page `docs/semaine.html`, modèle invisible, Claude ne tranche jamais ces
  termes). Fichier `listes/echantillon.json` (un lot par jour).
- Pas de nouveau tirage tant que 40 termes tirés ou plus attendent la décision de l'auteur (pas d'accumulation).
- Les termes non décidés restent dans l'échantillon : ils ne sont jamais remplacés ni triés par quelqu'un d'autre.
- Critère inchangé (top-3 ≥ 0,70 sur les 100 premiers « oui » au hasard). Les « non » de l'auteur sur ces termes
  constituent les données propres de la tâche 2 (refus) ; nouvel examen proposé vers 150 décisions.
- Rappel quotidien à l'auteur (tâche planifiée, lecture seule du dépôt public).

### Amendement 4 (2026-12-02, 0 h 50, avant toute décision de l'auteur sur l'échantillon au hasard) : suivi continu
- En plus du critère fixe (top-3 ≥ 0,70 sur les 100 premiers « oui » au hasard), un test **valide à tout moment**
  (paris contre le seuil 0,70, capital mélangé sur 7 fractions, deux côtés à α = 0,025 chacun, inégalité de Ville ;
  Waudby-Smith et Ramdas 2023 ; idée relevée dans BranchCert, arXiv 2611.41181). Les termes sont pris dans l'ordre
  des décisions (ordre des lignes de valides.txt).
- Si un capital atteint 40 avant 100 termes, le verdict (« au-dessus » ou « sous » le seuil) est **définitif** et le
  test s'arrête ; sinon le critère fixe à 100 termes tranche, comme prévu.
- Vérifié sur données simulées avant usage : taux de fausse alerte à p = 0,70 sur 100 termes : 1,8 % (sous 5 %) ;
  verdict après 16 termes pour p = 0,90 ou p = 0,40 ; pas de verdict anticipé pour p = 0,83 ou 0,55.
