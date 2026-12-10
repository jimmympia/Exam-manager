from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app import db, login_manager

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='teacher')
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    matieres = db.relationship('EnseignantMatiere', back_populates='enseignant', cascade='all, delete-orphan')
    notes_modifiees = db.relationship('NoteHistory', back_populates='modifie_par', foreign_keys='NoteHistory.modifie_par_id')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

class Examen(db.Model):
    __tablename__ = 'examens'
    id = db.Column(db.Integer, primary_key=True)
    type_examen = db.Column(db.String(50), nullable=False)
    annee = db.Column(db.Integer, nullable=False)
    session = db.Column(db.String(50), default='Normale')
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)
    est_actif = db.Column(db.Boolean, default=True)

    candidats = db.relationship('Candidat', back_populates='examen', cascade='all, delete-orphan')
    matieres = db.relationship('MatiereExamen', back_populates='examen', cascade='all, delete-orphan')

class Serie(db.Model):
    __tablename__ = 'series'
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(20), unique=True, nullable=False)

class Matiere(db.Model):
    __tablename__ = 'matieres'
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), unique=True, nullable=False)
    coefficient_defaut = db.Column(db.Float, default=1.0)

    examens = db.relationship('MatiereExamen', back_populates='matiere', cascade='all, delete-orphan')
    enseignants = db.relationship('EnseignantMatiere', back_populates='matiere', cascade='all, delete-orphan')

class MatiereExamen(db.Model):
    __tablename__ = 'matiere_examen'
    id = db.Column(db.Integer, primary_key=True)
    examen_id = db.Column(db.Integer, db.ForeignKey('examens.id'), nullable=False)
    matiere_id = db.Column(db.Integer, db.ForeignKey('matieres.id'), nullable=False)
    coefficient = db.Column(db.Float, nullable=False, default=1.0)
    serie_id = db.Column(db.Integer, db.ForeignKey('series.id'), nullable=True)

    examen = db.relationship('Examen', back_populates='matieres')
    matiere = db.relationship('Matiere', back_populates='examens')
    serie = db.relationship('Serie')

    __table_args__ = (db.UniqueConstraint('examen_id', 'matiere_id', 'serie_id', name='uq_matiere_examen_serie'),)

class EnseignantMatiere(db.Model):
    __tablename__ = 'enseignant_matiere'
    id = db.Column(db.Integer, primary_key=True)
    enseignant_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    matiere_id = db.Column(db.Integer, db.ForeignKey('matieres.id'), nullable=False)
    examen_id = db.Column(db.Integer, db.ForeignKey('examens.id'), nullable=True)

    enseignant = db.relationship('User', back_populates='matieres')
    matiere = db.relationship('Matiere', back_populates='enseignants')
    examen = db.relationship('Examen')

    __table_args__ = (db.UniqueConstraint('enseignant_id', 'matiere_id', 'examen_id', name='uq_ens_mat_exam'),)

class Candidat(db.Model):
    __tablename__ = 'candidats'
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100), nullable=False)
    numero_table = db.Column(db.String(4), nullable=False)
    examen_id = db.Column(db.Integer, db.ForeignKey('examens.id'), nullable=False)
    serie_id = db.Column(db.Integer, db.ForeignKey('series.id'), nullable=False)
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)

    examen = db.relationship('Examen', back_populates='candidats')
    serie = db.relationship('Serie')
    notes = db.relationship('Note', back_populates='candidat', cascade='all, delete-orphan')

    __table_args__ = (db.UniqueConstraint('numero_table', 'examen_id', name='uq_numero_examen'),)

    @property
    def nom_complet(self):
        return f"{self.nom} {self.prenom}"

    def moyenne(self):
        notes_valides = []
        total_coef = 0
        total_points = 0
        matieres_examen = MatiereExamen.query.filter(
            MatiereExamen.examen_id == self.examen_id,
            (MatiereExamen.serie_id == self.serie_id) | (MatiereExamen.serie_id.is_(None))
        ).all()
        if not matieres_examen:
            return None
        notes_dict = {n.matiere_id: n for n in self.notes}
        for me in matieres_examen:
            note = notes_dict.get(me.matiere_id)
            if note is None or note.valeur is None or note.est_absence:
                return None
            total_coef += me.coefficient
            total_points += note.valeur * me.coefficient
        if total_coef == 0:
            return None
        return round(total_points / total_coef, 2)

    def decision(self):
        moy = self.moyenne()
        if moy is None:
            return "Non classé"
        if moy >= 10:
            return "Admis"
        return "Ajourné"

    def est_classé(self):
        return self.moyenne() is not None

class Note(db.Model):
    __tablename__ = 'notes'
    id = db.Column(db.Integer, primary_key=True)
    candidat_id = db.Column(db.Integer, db.ForeignKey('candidats.id'), nullable=False)
    matiere_id = db.Column(db.Integer, db.ForeignKey('matieres.id'), nullable=False)
    valeur = db.Column(db.Float, nullable=True)
    est_absence = db.Column(db.Boolean, default=False)
    validee = db.Column(db.Boolean, default=False)
    saisie_par_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    date_saisie = db.Column(db.DateTime, default=datetime.utcnow)
    date_validation = db.Column(db.DateTime, nullable=True)

    candidat = db.relationship('Candidat', back_populates='notes')
    matiere = db.relationship('Matiere')
    saisie_par = db.relationship('User', foreign_keys=[saisie_par_id])

    __table_args__ = (db.UniqueConstraint('candidat_id', 'matiere_id', name='uq_note_candidat_matiere'),)

class NoteHistory(db.Model):
    __tablename__ = 'note_history'
    id = db.Column(db.Integer, primary_key=True)
    note_id = db.Column(db.Integer, db.ForeignKey('notes.id'), nullable=False)
    ancienne_valeur = db.Column(db.Float, nullable=True)
    nouvelle_valeur = db.Column(db.Float, nullable=True)
    etait_absence = db.Column(db.Boolean, default=False)
    est_absence = db.Column(db.Boolean, default=False)
    modifie_par_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    date_modification = db.Column(db.DateTime, default=datetime.utcnow)
    motif = db.Column(db.String(255), nullable=True)

    note = db.relationship('Note')
    modifie_par = db.relationship('User', back_populates='notes_modifiees', foreign_keys=[modifie_par_id])
