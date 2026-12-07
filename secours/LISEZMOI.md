# Secours

Tout ce qui sert à reprendre le serveur si Oracle disparaît (2026-12-07).

- `../telephone/` : le téléphone serveur (copie de chaque nuit de la sauvegarde, chez soi). Installation : `docs/tel.html`.
- `verifier_restauration.py` et le workflow « Secours : essai de restauration du serveur » : chaque mois (et à la
  demande), réinstallation complète sur une machine GitHub vierge à partir de la sauvegarde, vérification en quatre
  niveaux (complète, récente, lisible, utilisable), bilan dans la page du workflow et dans `docs/restauration.json`
  (comptes seulement : ce dépôt est public). Les données restaurées sont effacées juste après.
- La procédure de réinstallation elle-même : `serveur/RESTAURER.md` du dépôt du bot.

Secret nécessaire dans ce dépôt : `HF_TOKEN_LECTURE` (clé Hugging Face en lecture seule).
