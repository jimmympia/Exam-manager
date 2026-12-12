from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='teacher')  # admin / teacher
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, default=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Serie(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(20), unique=True, nullable=False)

class Matiere(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), unique=True, nullable=False)
    coefficient = db.Column(db.Float, default=1.0)

class Examen(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    type_examen = db.Column(db.String(50), nullable=False)  # BEPC, PROBATOIRE, BAC
    annee = db.Column(db.Integer, nullable=False)
    session = db.Column(db.String(50), default='Normale')
    est_actif = db.Column(db.Boolean, default=True)

class MatiereExamen(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    examen_id = db.Column(db.Integer, db.ForeignKey('examen.id'), nullable=False)
    matiere_id = db.Column(db.Integer, db.ForeignKey('matiere.id'), nullable=False)
    coefficient = db.Column(db.Float, default=1.0)

class EnseignantMatiere(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    enseignant_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    matiere_id = db.Column(db.Integer, db.ForeignKey('matiere.id'), nullable=False)

class Candidat(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100), nullable=False)
    numero_table = db.Column(db.String(4), nullable=False)
    examen_id = db.Column(db.Integer, db.ForeignKey('examen.id'), nullable=False)
    serie_id = db.Column(db.Integer, db.ForeignKey('serie.id'), nullable=False)

    examen = db.relationship('Examen', backref='candidats')
    serie = db.relationship('Serie')
    notes = db.relationship('Note', backref='candidat', cascade='all, delete-orphan')

    def moyenne(self):
        matieres = MatiereExamen.query.filter_by(examen_id=self.examen_id).all()
        if not matieres:
            return None
        notes_dict = {n.matiere_id: n for n in self.notes}
        total_points = 0
        total_coef = 0
        for me in matieres:
            note = notes_dict.get(me.matiere_id)
            if note is None or note.est_absence or note.valeur is None:
                return None  # Non classé
            total_points += note.valeur * me.coefficient
            total_coef += me.coefficient
        if total_coef == 0:
            return None
        return round(total_points / total_coef, 2)

    def decision(self):
        moy = self.moyenne()
        if moy is None:
            return "Non classé"
        return "Admis" if moy >= 10 else "Ajourné"

    def est_classe(self):
        return self.moyenne() is not None

class Note(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    candidat_id = db.Column(db.Integer, db.ForeignKey('candidat.id'), nullable=False)
    matiere_id = db.Column(db.Integer, db.ForeignKey('matiere.id'), nullable=False)
    valeur = db.Column(db.Float, nullable=True)
    est_absence = db.Column(db.Boolean, default=False)
    validee = db.Column(db.Boolean, default=False)
    saisie_par_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    date_saisie = db.Column(db.DateTime, default=datetime.utcnow)

    matiere = db.relationship('Matiere')
