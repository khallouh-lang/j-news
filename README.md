# J-News

Un lecteur de nouvelles pour téléphone : actualité, sport, jeux vidéo, cinéma et vidéos.

- `collecte.py` lit les flux publics toutes les heures et écrit `site/news.json`. Les sources sont dans la liste `SOURCES`.
- `site/` contient l'application. Elle affiche les titres et renvoie vers les sites d'origine.
- Les favoris et réglages restent sur le téléphone.
