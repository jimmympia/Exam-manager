import os
import random
from datetime import datetime
from functools import wraps

from flask import (Flask, render_template, redirect, url_for, flash,
                   request, send_file)
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, SelectField, FloatField, IntegerField, BooleanField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from config import Config
from models import (
    db, User, Serie, Classe, Matiere, Examen,
    MatiereClasse, EnseignantMatiere, Candidat, Note
)

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)

login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'warning'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ---------- Formulaires ----------
class LoginForm(FlaskForm):
    username = StringField('Identifiant', validators=[DataRequired()])
    password = PasswordField('Mot de passe', validators=[DataRequired()])
    submit = SubmitField('Se connecter')

class TeacherForm(FlaskForm):
    nom = StringField('Nom', validators=[DataRequired()])
    prenom = StringField('Prénom', validators=[DataRequired()])
    username = StringField('Identifiant', validators=[DataRequired()])
    password = PasswordField('Mot de passe', validators=[Optional()])
    submit = SubmitField('Enregistrer')

class MatiereForm(FlaskForm):
    nom = StringField('Nom', validators=[DataRequired()])
    coefficient = FloatField('Coefficient', validators=[DataRequired(), NumberRange(0.5, 10)], default=1.0)
    submit = SubmitField('Enregistrer')

class ExamenForm(FlaskForm):
    type_examen = SelectField('Type', choices=[('BEPC','BEPC'),('PROBATOIRE','Probatoire'),('BAC','Baccalauréat')])
    annee = IntegerField('Année', validators=[DataRequired()], default=2025)
    session = StringField('Session', default='Normale')
    submit = SubmitField('Créer')

class CandidatForm(FlaskForm):
    nom = StringField('Nom', validators=[DataRequired()])
    prenom = StringField('Prénom', validators=[DataRequired()])
    classe_id = SelectField('Classe', coerce=int)
    submit = SubmitField('Ajouter')

# ---------- Décorateurs ----------
def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('Accès réservé à l\'administrateur.', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def teacher_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'teacher':
            flash('Accès réservé aux enseignants.', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def generate_numero(examen_id):
    existing = {c.numero_table for c in Candidat.query.filter_by(examen_id=examen_id).all()}
    while True:
        num = f"{random.randint(1000, 9999)}"
        if num not in existing:
            return num

# ---------- Auth ----------
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data) and user.is_active:
            login_user(user)
            flash(f'Bienvenue {user.prenom} !', 'success')
            return redirect(url_for('dashboard'))
        flash('Identifiant ou mot de passe incorrect.', 'danger')
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Déconnecté.', 'info')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'admin':
        return render_template('dashboard.html',
            nb_enseignants=User.query.filter_by(role='teacher').count(),
            nb_candidats=Candidat.query.count(),
            nb_examens=Examen.query.count(),
            nb_matieres=Matiere.query.count(),
            examens=Examen.query.order_by(Examen.annee.desc()).limit(5).all())
    else:
        attributions = EnseignantMatiere.query.filter_by(enseignant_id=current_user.id).all()
        matieres_ids = [a.matiere_id for a in attributions]
        matieres = Matiere.query.filter(Matiere.id.in_(matieres_ids)).all() if matieres_ids else []
        return render_template('dashboard.html', matieres=matieres)
      
# ---------- Admin : Enseignants ----------
@app.route('/enseignants')
@login_required
@admin_required
def enseignants():
    teachers = User.query.filter_by(role='teacher').order_by(User.nom).all()
    return render_template('enseignants.html', teachers=teachers)

@app.route('/enseignants/ajouter', methods=['GET', 'POST'])
@login_required
@admin_required
def ajouter_enseignant():
    form = TeacherForm()
    if form.validate_on_submit():
        if User.query.filter_by(username=form.username.data).first():
            flash('Identifiant déjà utilisé.', 'warning')
        else:
            t = User(username=form.username.data, role='teacher',
                     nom=form.nom.data.upper(), prenom=form.prenom.data.title())
            t.set_password(form.password.data or 'prof123')
            db.session.add(t)
            db.session.commit()
            flash('Enseignant ajouté.', 'success')
            return redirect(url_for('enseignants'))
    return render_template('form.html', form=form, title='Ajouter un enseignant', back=url_for('enseignants'))

@app.route('/enseignants/<int:id>/supprimer', methods=['POST'])
@login_required
@admin_required
def supprimer_enseignant(id):
    t = User.query.get_or_404(id)
    if t.role == 'teacher':
        db.session.delete(t)
        db.session.commit()
        flash('Supprimé.', 'success')
    return redirect(url_for('enseignants'))

@app.route('/enseignants/<int:id>/matieres', methods=['GET', 'POST'])
@login_required
@admin_required
def attribuer_matieres(id):
    teacher = User.query.get_or_404(id)
    if request.method == 'POST':
        matiere_id = request.form.get('matiere_id', type=int)
        if matiere_id and not EnseignantMatiere.query.filter_by(enseignant_id=id, matiere_id=matiere_id).first():
            db.session.add(EnseignantMatiere(enseignant_id=id, matiere_id=matiere_id))
            db.session.commit()
            flash('Matière attribuée.', 'success')
        return redirect(url_for('attribuer_matieres', id=id))
    attributions = EnseignantMatiere.query.filter_by(enseignant_id=id).all()
    matieres = Matiere.query.order_by(Matiere.nom).all()
    return render_template('attribuer.html', teacher=teacher, attributions=attributions, matieres=matieres)

# ---------- Admin : Matières ----------
@app.route('/matieres')
@login_required
@admin_required
def matieres():
    return render_template('matieres.html', matieres=Matiere.query.order_by(Matiere.nom).all())

@app.route('/matieres/ajouter', methods=['GET', 'POST'])
@login_required
@admin_required
def ajouter_matiere():
    form = MatiereForm()
    if form.validate_on_submit():
        if Matiere.query.filter_by(nom=form.nom.data.strip()).first():
            flash('Matière déjà existante.', 'warning')
        else:
            db.session.add(Matiere(nom=form.nom.data.strip(), coefficient=form.coefficient.data))
            db.session.commit()
            flash('Matière ajoutée.', 'success')
            return redirect(url_for('matieres'))
    return render_template('form.html', form=form, title='Ajouter une matière', back=url_for('matieres'))
@app.route('/matieres/<int:id>/supprimer', methods=['POST'])
@login_required
@admin_required
def supprimer_matiere(id):
    db.session.delete(Matiere.query.get_or_404(id))
    db.session.commit()
    flash('Supprimée.', 'success')
    return redirect(url_for('matieres'))

# ---------- Admin : Examens ----------
@app.route('/examens')
@login_required
@admin_required
def examens():
    return render_template('examens.html', examens=Examen.query.order_by(Examen.annee.desc()).all())

@app.route('/examens/ajouter', methods=['GET', 'POST'])
@login_required
@admin_required
def ajouter_examen():
    form = ExamenForm()
    if form.validate_on_submit():
        e = Examen(type_examen=form.type_examen.data, annee=form.annee.data, session=form.session.data)
        db.session.add(e)
        db.session.commit()
        flash('Examen créé.', 'success')
        return redirect(url_for('examens'))
    return render_template('form.html', form=form, title='Créer un examen', back=url_for('examens'))

@app.route('/examens/<int:id>')
@login_required
@admin_required
def detail_examen(id):
    examen = Examen.query.get_or_404(id)
    candidats = Candidat.query.filter_by(examen_id=id).order_by(Candidat.nom).all()
    classes = sum(1 for c in candidats if c.est_classe())
    non_classes = len(candidats) - classes
    admis = sum(1 for c in candidats if c.decision() == 'Admis')
    return render_template('detail_examen.html', examen=examen, candidats=candidats,
                           classes=classes, non_classes=non_classes, admis=admis)

@app.route('/examens/<int:id>/matieres', methods=['GET', 'POST'])
@login_required
@admin_required
def matieres_examen(id):
    examen = Examen.query.get_or_404(id)
    if request.method == 'POST':
        matiere_id = request.form.get('matiere_id', type=int)
        coef = request.form.get('coefficient', type=float) or 1.0
        if matiere_id and not MatiereExamen.query.filter_by(examen_id=id, matiere_id=matiere_id).first():
            db.session.add(MatiereExamen(examen_id=id, matiere_id=matiere_id, coefficient=coef))
            db.session.commit()
            flash('Matière associée.', 'success')
        return redirect(url_for('matieres_examen', id=id))
    mes = MatiereExamen.query.filter_by(examen_id=id).all()
    matieres = Matiere.query.order_by(Matiere.nom).all()
    return render_template('matieres_examen.html', examen=examen, mes=mes, matieres=matieres)

@app.route('/examens/<int:examen_id>/candidats/ajouter', methods=['GET', 'POST'])
@app.route('/examens/<int:examen_id>/candidats/ajouter', methods=['GET', 'POST'])
@login_required
@admin_required
def ajouter_candidat(examen_id):
    examen = Examen.query.get_or_404(examen_id)
    form = CandidatForm()

    classes = Classe.query.filter_by(
        type_examen=examen.type_examen
    ).all()

    form.classe_id.choices = [
        (c.id, c.nom) for c in classes
    ]

    if form.validate_on_submit():
        num = generate_numero(examen_id)

        candidat = Candidat(
            nom=form.nom.data.upper(),
            prenom=form.prenom.data.title(),
            numero_table=num,
            examen_id=examen_id,
            classe_id=form.classe_id.data
        )

        db.session.add(candidat)
        db.session.commit()

        flash(f'Candidat ajouté. N° table : {num}', 'success')
        return redirect(url_for('detail_examen', id=examen_id))

    return render_template(
        'form.html',
        form=form,
        title='Ajouter un candidat',
        back=url_for('detail_examen', id=examen_id)
    )

@app.route('/candidats/<int:id>/supprimer', methods=['POST'])
@login_required
@admin_required
def supprimer_candidat(id):
    c = Candidat.query.get_or_404(id)
    eid = c.examen_id
    db.session.delete(c)
    db.session.commit()
    flash('Candidat supprimé.', 'success')
    return redirect(url_for('detail_examen', id=eid))

# ---------- Résultats & Stats ----------
@app.route('/examens/<int:id>/resultats')
@login_required
@admin_required
def resultats(id):
    examen = Examen.query.get_or_404(id)
    candidats = Candidat.query.filter_by(examen_id=id).order_by(Candidat.nom).all()
    mes = MatiereExamen.query.filter_by(examen_id=id).all()
    return render_template('resultats.html', examen=examen, candidats=candidats, mes=mes)

@app.route('/examens/<int:id>/statistiques')
@login_required
@admin_required
def statistiques(id):
    examen = Examen.query.get_or_404(id)
    candidats = Candidat.query.filter_by(examen_id=id).all()
    classes = [c for c in candidats if c.est_classe()]
    non_classes = [c for c in candidats if not c.est_classe()]
    admis = [c for c in classes if c.decision() == 'Admis']
    ajournes = [c for c in classes if c.decision() == 'Ajourné']
    return render_template('statistiques.html', examen=examen,
                           total=len(candidats), classes=len(classes),
                           non_classes=len(non_classes), admis=len(admis),
                           ajournes=len(ajournes))

# ---------- Enseignant : Saisie ----------
@app.route('/saisie', methods=['GET', 'POST'])
@login_required
@teacher_required
def saisie():
    attributions = EnseignantMatiere.query.filter_by(enseignant_id=current_user.id).all()
    matieres_ids = [a.matiere_id for a in attributions]
    examens = Examen.query.filter_by(est_actif=True).order_by(Examen.annee.desc()).all()

    examen_id = request.args.get('examen_id', type=int) or request.form.get('examen_id', type=int)
    matiere_id = request.args.get('matiere_id', type=int) or request.form.get('matiere_id', type=int)
    examen = Examen.query.get(examen_id) if examen_id else None
    matiere = Matiere.query.get(matiere_id) if matiere_id else None

    if matiere and matiere.id not in matieres_ids:
        flash('Matière non autorisée.', 'danger')
        return redirect(url_for('saisie'))

    matieres_dispo = []
    if examen and matieres_ids:
        mes_ids = [me.matiere_id for me in MatiereExamen.query.filter_by(examen_id=examen.id).all()]
        matieres_dispo = Matiere.query.filter(Matiere.id.in_(matieres_ids), Matiere.id.in_(mes_ids)).all()

    candidats, notes_existantes = [], {}
    if examen and matiere:
        candidats = Candidat.query.filter_by(examen_id=examen.id).order_by(Candidat.numero_table).all()
        for c in candidats:
            n = Note.query.filter_by(candidat_id=c.id, matiere_id=matiere.id).first()
            if n:
                notes_existantes[c.id] = n

    if request.method == 'POST'î and examen and matiere:
        action = request.form.get('action')
        if action == 'save_one':
            numero = request.form.get('numero_table', '').strip()
            valeur = request.form.get('valeur', '').strip()
            est_abs = 'est_absence' in request.form
            cand = Candidat.query.filter_by(examen_id=examen.id, numero_table=numero).first()
            if not cand:
                flash(f'N° {numero} introuvable.', 'danger')
            else:
                note = Note.query.filter_by(candidat_id=cand.id, matiere_id=matiere.id).first()
                if note and note.validee:
                    flash('Note déjà validée. Seul l\'admin peut modifier.', 'warning')
                else:
                    if not note:
                        note = Note(candidat_id=cand.id, matiere_id=matiere.id)
                        db.session.add(note)
                    if est_abs:
                        note.valeur = None
                        note.est_absence = True
                    else:
                        try:
                            val = float(valeur) if valeur else None
                            if val is not None and not (0 <= val <= 20):
                                flash('Note entre 0 et 20.', 'danger')
                                return redirect(url_for('saisie', examen_id=examen.id, matiere_id=matiere.id))
                            note.valeur = val
                            note.est_absence = False
                        except ValueError:
                            flash('Valeur invalide.', 'danger')
                            return redirect(url_for('saisie', examen_id=examen.id, matiere_id=matiere.id))
                    note.saisie_par_id = current_user.id
                    note.date_saisie = datetime.utcnow()
                    db.session.commit()
                    flash(f'Note enregistrée pour {numero}.', 'success')
            return redirect(url_for('saisie', examen_id=examen.id, matiere_id=matiere.id))
        elif action == 'validate_all':
            count = 0
            for c in candidats:
                n = notes_existantes.get(c.id)
                if n and not n.validee and (n.valeur is not None or n.est_absence):
                    n.validee = True
                    count += 1
            db.session.commit()
            flash(f'{count} note(s) validée(s).', 'success')
            return redirect(url_for('saisie', examen_id=examen.id, matiere_id=matiere.id))

    return render_template('saisie.html', examens=examens, examen=examen,
                           matieres_dispo=matieres_dispo, matiere=matiere,
                           candidats=candidats, notes_existantes=notes_existantes)

# ---------- Initialisation ----------
with app.app_context():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        admin = User(username='admin', role='admin', nom='ADMIN', prenom='Système')
        admin.set_password('admin123')
        db.session.add(admin)
    for s in ['All', 'Esp', 'C', 'D']:
        if not Serie.query.filter_by(nom=s).first():
            db.session.add(Serie(nom=s))
    db.session.commit()
@app.route('/setup-admin')
def setup_admin():
    """Route temporaire pour c7réer/réinitialiser l'admin"""
    admin = User.query.filter_by(username='admin').first()
    if admin:
        admin.set_password('admin123')
        db.session.commit()
        return "Mot de passe admin réinitialisé à : admin123"
    else:
        admin = User(username='admin', role='admin', nom='ADMIN', prenom='Système')
        admin.set_password('admin123')
        db.session.add(admin)
        # Créer les séries aussi
        for s in ['All', 'Esp', 'C', 'D']:
            if not Serie.query.filter_by(nom=s).first():
                db.session.add(Serie(nom=s))
        db.session.commit()
        return "Admin créé : admin / admin123"
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
