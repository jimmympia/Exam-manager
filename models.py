from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='teacher')
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, default=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Serie(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(20), unique=True, nullable=False)  # All, Esp, C, D, A4

class Classe(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(30), unique=True, nullable=False)  # 3eALL, 1ereC, TleD...
    type_examen = db.Column(db.String(50), nullable=False)       # BEPC, PROBATOIRE, BACCALAUREAT
    serie_nom = db.Column(db.String(20), nullable=False)         # All, Esp, C, D

class Matiere(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), unique=True, nullable=False)

class MatiereExamen(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    examen_id = db.Column(
        db.Integer,
        db.ForeignKey('examen.id'),
        nullable=False
    )
    matiere_id = db.Column(
        db.Integer,
        db.ForeignKey('matiere.id'),
        nullable=False
    )
    coefficient = db.Column(db.Float, default=1.0, nullable=False)

    examen = db.relationship('Examen')
    matiere = db.relationship('Matiere')

    __table_args__ = (
        db.UniqueConstraint(
            'examen_id',
            'matiere_id',
            name='uq_matiere_examen'
        ),
    )

class Examen(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    type_examen = db.Column(db.String(50), nullable=False)
    annee = db.Column(db.Integer, nullable=False)
    session = db.Column(db.String(50), default='Normale')
    est_actif = db.Column(db.Boolean, default=True)

class MatiereClasse(db.Model):
    """Coefficient d'une matière pour une classe donnée"""
    id = db.Column(db.Integer, primary_key=True)
    matiere_id = db.Column(db.Integer, db.ForeignKey('matiere.id'), nullable=False)
    classe_id = db.Column(db.Integer, db.ForeignKey('classe.id'), nullable=False)
    coefficient = db.Column(db.Float, default=1.0)
    matiere = db.relationship('Matiere')
    classe = db.relationship('Classe')

class EnseignantMatiere(db.Model):
    """Attribution enseignant ↔ matière (optionnel : par examen ou classe)"""
    id = db.Column(db.Integer, primary_key=True)
    enseignant_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    matiere_id = db.Column(db.Integer, db.ForeignKey('matiere.id'), nullable=False)
    examen_id = db.Column(db.Integer, db.ForeignKey('examen.id'), nullable=True)
    classe_id = db.Column(db.Integer, db.ForeignKey('classe.id'), nullable=True)
    matiere = db.relationship('Matiere')
    examen = db.relationship('Examen')
    classe = db.relationship('Classe')

class Candidat(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100), nullable=False)
    sexe = db.Column(db.String(1), nullable=False, default='M')  # M ou F
    numero_table = db.Column(db.String(4), nullable=False)
    examen_id = db.Column(db.Integer, db.ForeignKey('examen.id'), nullable=False)
    classe_id = db.Column(db.Integer, db.ForeignKey('classe.id'), nullable=False)

    examen = db.relationship('Examen', backref='candidats')
    classe = db.relationship('Classe')
    notes = db.relationship('Note', backref='candidat', cascade='all, delete-orphan')

    def moyenne(self):
        matieres_examen = MatiereExamen.query.filter_by(
            examen_id=self.examen_id
        ).all()

        coefficients_classe = {}
        matieres_classe = MatiereClasse.query.filter_by(
            classe_id=self.classe_id
        ).all()

        for mc in matieres_classe:
            coefficients_classe.setdefault(mc.matiere_id, mc.coefficient)

        if matieres_examen:
            matieres = []
            for me in matieres_examen:
                coef_classe = coefficients_classe.get(me.matiere_id)
                coefficient = (
                    coef_classe if coef_classe is not None
                    else me.coefficient
                )
                matieres.append((me.matiere_id, coefficient))
        else:
            matieres = [
                (mc.matiere_id, mc.coefficient)
                for mc in matieres_classe
            ]

        if not matieres:
            return None

        notes_dict = {n.matiere_id: n for n in self.notes}
        total_points = 0
        total_coef = 0

        for matiere_id, coefficient in matieres:
            note = notes_dict.get(matiere_id)

            if (
                note is None
                or note.est_absence
                or note.valeur is None
                or coefficient is None
                or coefficient <= 0
            ):
                return None

            total_points += note.valeur * coefficient
            total_coef += coefficient

        if total_coef <= 0:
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
