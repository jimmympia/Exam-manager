# ExamManager

Application de gestion anonyme des notes d'examens (BEPC, Probatoire, BAC).

## Déploiement sur Render

1. New → Web Service → connecter ce dépôt
2. Build Command : `pip install -r requirements.txt`
3. Start Command : `gunicorn run:app --bind 0.0.0.0:$PORT`
4. Ajouter variable `SECRET_KEY` (Generate)
5. Create Web Service

## Compte admin par défaut
- Identifiant : `admin`
- Mot de passe : `admin123`

Changez le mot de passe après le premier login.
