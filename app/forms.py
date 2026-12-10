from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, SelectField, FloatField, BooleanField, IntegerField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, ValidationError
from app.models import User

class LoginForm(FlaskForm):
    username = StringField('Nom d\'utilisateur', validators=[DataRequired(), Length(min=2, max=80)])
    password = PasswordField('Mot de passe', validators=[DataRequired()])
    submit = SubmitField('Se connecter')

class TeacherForm(FlaskForm):
    nom = StringField('Nom', validators=[DataRequired(), Length(max=100)])
    prenom = StringField('Prénom', validators=[DataRequired(), Length(max=100)])
    username = StringField('Identifiant (nom de connexion)', validators=[DataRequired(), Length(min=2, max=80)])
    password = PasswordField('Mot de passe', validators=[Optional(), Length(min=4)])
    submit = SubmitField('Enregistrer')

    def validate_username(self, field):
        user = User.query.filter_by(username=field.data).first()
        if user and (not hasattr(self, 'teacher_id') or user.id != getattr(self, 'teacher_id', None)):
            raise ValidationError('Cet identifiant est déjà utilisé.')

class MatiereForm(FlaskForm):
    nom = StringField('Nom de la matière', validators=[DataRequired(), Length(max=100)])
    coefficient_defaut = FloatField('Coefficient par défaut', validators=[DataRequired(), NumberRange(min=0.5, max=10)], default=1.0)
    submit = SubmitField('Enregistrer')

class ExamenForm(FlaskForm):
    type_examen = SelectField('Type d\'examen', choices=[
        ('BEPC', 'BEPC'),
        ('PROBATOIRE', 'Probatoire'),
        ('BAC', 'Baccalauréat')
    ], validators=[DataRequired()])
    annee = IntegerField('Année', validators=[DataRequired(), NumberRange(min=2020, max=2035)])
    session = StringField('Session', default='Normale', validators=[DataRequired(), Length(max=50)])
    submit = SubmitField('Créer l\'examen')

class CandidatForm(FlaskForm):
    nom = StringField('Nom', validators=[DataRequired(), Length(max=100)])
    prenom = StringField('Prénom', validators=[DataRequired(), Length(max=100)])
    serie_id = SelectField('Série', coerce=int, validators=[DataRequired()])
    submit = SubmitField('Ajouter le candidat')

class MatiereExamenForm(FlaskForm):
    matiere_id = SelectField('Matière', coerce=int, validators=[DataRequired()])
    coefficient = FloatField('Coefficient', validators=[DataRequired(), NumberRange(min=0.5, max=10)], default=1.0)
    serie_id = SelectField('Série (laisser vide = toutes)', coerce=int, validators=[Optional()])
    submit = SubmitField('Associer la matière')

class AssignMatiereForm(FlaskForm):
    matiere_id = SelectField('Matière', coerce=int, validators=[DataRequired()])
    examen_id = SelectField('Examen (optionnel)', coerce=int, validators=[Optional()])
    submit = SubmitField('Attribuer')
