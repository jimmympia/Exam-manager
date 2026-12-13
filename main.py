import os
import random
import math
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
    MatiereClasse, MatiereExamen, EnseignantMatiere, Candidat, Note
)

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)

login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'warning'

@login_manager.user_loader
def load_user(user_id):
    return User.query.filter_by(
        id=int(user_id),
        is_active=True
    ).first()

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
        if not current_user.is_authenticated or current_user.role not in ('admin', 'teacher'):
            flash('Accès réservé aux utilisateurs autorisés.', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def generate_numero(examen_id):
    existing = {
        c.numero_table
        for c in Candidat.query.filter_by(examen_id=examen_id).all()
    }

    disponibles = [
        str(num)
        for num in range(1000, 10000)
        if str(num) not in existing
    ]

    return random.choice(disponibles) if disponibles else None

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
    attributions = EnseignantMatiere.query.filter(
        EnseignantMatiere.enseignant_id == current_user.id,
        EnseignantMatiere.examen_id.isnot(None),
        EnseignantMatiere.classe_id.isnot(None)
    ).all()

    if current_user.role == 'admin':
        return render_template(
            'dashboard.html',
            nb_enseignants=User.query.filter_by(role='teacher').count(),
            nb_candidats=Candidat.query.count(),
            nb_examens=Examen.query.count(),
            nb_matieres=Matiere.query.count(),
            examens=Examen.query.order_by(Examen.annee.desc()).limit(5).all(),
            attributions=attributions
        )

    return render_template(
        'dashboard.html',
        attributions=attributions
    )

# ---------- Admin : Enseignants ----------
@app.route('/enseignants')
@login_required
@admin_required
def enseignants():
    teachers = User.query.filter_by(role='teacher').order_by(User.nom).all()
    admins = User.query.filter_by(role='admin').order_by(User.nom).all()
    return render_template(
        'enseignants.html',
        teachers=teachers,
        admins=admins
    )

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
    t = User.query.filter_by(id=id, role='teacher').first_or_404()
    t.is_active = False
    db.session.commit()
    flash('Compte enseignant désactivé. Son historique est conservé.', 'success')
    return redirect(url_for('enseignants'))

@app.route('/enseignants/<int:id>/matieres', methods=['GET', 'POST'])
@login_required
@admin_required
def attribuer_matieres(id):
    teacher = User.query.filter(
        User.id == id,
        User.role.in_(('teacher', 'admin'))
    ).first_or_404()

    if request.method == 'POST':
        examen_id = request.form.get('examen_id', type=int)
        classe_id = request.form.get('classe_id', type=int)
        matiere_id = request.form.get('matiere_id', type=int)

        examen = Examen.query.get(examen_id) if examen_id else None
        classe = Classe.query.get(classe_id) if classe_id else None
        matiere = Matiere.query.get(matiere_id) if matiere_id else None

        if not examen or not classe or not matiere:
            flash('Veuillez sélectionner un examen, une classe et une matière valides.', 'warning')
        elif classe.type_examen != examen.type_examen:
            flash('Cette classe ne correspond pas au type de cet examen.', 'warning')
        elif not MatiereExamen.query.filter_by(
            examen_id=examen.id,
            matiere_id=matiere.id
        ).first():
            flash('Cette matière n’est pas associée à cet examen.', 'warning')
        else:
            existe = EnseignantMatiere.query.filter_by(
                enseignant_id=teacher.id,
                examen_id=examen.id,
                classe_id=classe.id,
                matiere_id=matiere.id
            ).first()

            if existe:
                flash('Cette attribution existe déjà.', 'warning')
            else:
                attribution = EnseignantMatiere(
                    enseignant_id=teacher.id,
                    examen_id=examen.id,
                    classe_id=classe.id,
                    matiere_id=matiere.id
                )
                db.session.add(attribution)
                db.session.commit()
                flash('Attribution enregistrée.', 'success')

        return redirect(url_for('attribuer_matieres', id=teacher.id))

    attributions = EnseignantMatiere.query.filter_by(
        enseignant_id=teacher.id
    ).all()
    matieres = Matiere.query.order_by(Matiere.nom).all()
    examens = Examen.query.order_by(Examen.annee.desc()).all()
    classes = Classe.query.order_by(Classe.nom).all()

    return render_template(
        'attribuer.html',
        teacher=teacher,
        attributions=attributions,
        matieres=matieres,
        examens=examens,
        classes=classes
    )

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
            db.session.add(Matiere(nom=form.nom.data.strip()))
            db.session.commit()
            flash('Matière ajoutée.', 'success')
            return redirect(url_for('matieres'))
    return render_template('form.html', form=form, title='Ajouter une matière', back=url_for('matieres'))
@app.route('/matieres/<int:id>/supprimer', methods=['POST'])
@login_required
@admin_required
def supprimer_matiere(id):
    matiere = Matiere.query.get_or_404(id)

    utilisee = (
        MatiereExamen.query.filter_by(matiere_id=id).first()
        or MatiereClasse.query.filter_by(matiere_id=id).first()
        or EnseignantMatiere.query.filter_by(matiere_id=id).first()
        or Note.query.filter_by(matiere_id=id).first()
    )

    if utilisee:
        flash(
            'Impossible de supprimer cette matière : elle est déjà utilisée '
            'dans un examen, une classe, une attribution ou des notes.',
            'danger'
        )
    else:
        db.session.delete(matiere)
        db.session.commit()
        flash('Matière supprimée.', 'success')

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
        coefficient_brut = request.form.get('coefficient', '').strip()

        matiere = Matiere.query.get(matiere_id) if matiere_id else None

        try:
            coef = float(coefficient_brut)
        except (TypeError, ValueError):
            coef = None

        if not matiere:
            flash('Veuillez sélectionner une matière valide.', 'danger')
        elif coef is None or not math.isfinite(coef) or coef < 0.5:
            flash('Le coefficient doit être un nombre valide supérieur ou égal à 0,5.', 'danger')
        elif MatiereExamen.query.filter_by(
            examen_id=id, matiere_id=matiere.id
        ).first():
            flash('Cette matière est déjà associée à cet examen.', 'warning')
        else:
            db.session.add(MatiereExamen(
                examen_id=id,
                matiere_id=matiere.id,
                coefficient=coef
            ))
            db.session.commit()
            flash('Matière associée.', 'success')

        return redirect(url_for('matieres_examen', id=id))

    mes = MatiereExamen.query.filter_by(examen_id=id).all()
    matieres = Matiere.query.order_by(Matiere.nom).all()

    return render_template(
        'matieres_examen.html',
        examen=examen,
        mes=mes,
        matieres=matieres
    )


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
        classe = Classe.query.filter_by(
            id=form.classe_id.data,
            type_examen=examen.type_examen
        ).first()

        if not classe:
            flash("La classe sélectionnée ne correspond pas à cet examen.", "danger")
            return redirect(url_for('ajouter_candidat', examen_id=examen_id))

        num = generate_numero(examen_id)

        if num is None:
            flash("Tous les numéros de table sont déjà utilisés pour cet examen.", "danger")
            return redirect(url_for('detail_examen', id=examen_id))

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
    attributions = EnseignantMatiere.query.filter(
        EnseignantMatiere.enseignant_id == current_user.id,
        EnseignantMatiere.examen_id.isnot(None),
        EnseignantMatiere.classe_id.isnot(None)
    ).all()

    examen_id = (
        request.args.get('examen_id', type=int)
        or request.form.get('examen_id', type=int)
    )
    classe_id = (
        request.args.get('classe_id', type=int)
        or request.form.get('classe_id', type=int)
    )
    matiere_id = (
        request.args.get('matiere_id', type=int)
        or request.form.get('matiere_id', type=int)
    )

    examens_ids = {a.examen_id for a in attributions}
    examens = Examen.query.filter(
        Examen.id.in_(examens_ids),
        Examen.est_actif.is_(True)
    ).order_by(Examen.annee.desc()).all() if examens_ids else []

    examen = Examen.query.filter_by(
        id=examen_id, est_actif=True
    ).first() if examen_id else None

    if examen and examen.id not in examens_ids:
        flash('Examen non autorisé.', 'danger')
        return redirect(url_for('saisie'))

    classes_ids = {
        a.classe_id for a in attributions
        if examen and a.examen_id == examen.id
    }
    classes = Classe.query.filter(
        Classe.id.in_(classes_ids)
    ).order_by(Classe.nom).all() if classes_ids else []

    classe = Classe.query.filter(
        Classe.id == classe_id,
        Classe.id.in_(classes_ids)
    ).first() if classe_id and classes_ids else None

    if classe_id and not classe:
        flash('Classe non autorisée pour cet examen.', 'danger')
        return redirect(url_for('saisie', examen_id=examen.id) if examen else url_for('saisie'))

    matieres_ids = {
        a.matiere_id for a in attributions
        if examen and classe
        and a.examen_id == examen.id
        and a.classe_id == classe.id
    }

    matieres_examen_ids = {
        me.matiere_id for me in MatiereExamen.query.filter_by(
            examen_id=examen.id
        ).all()
    } if examen else set()

    matieres_ids &= matieres_examen_ids
    matieres_dispo = Matiere.query.filter(
        Matiere.id.in_(matieres_ids)
    ).order_by(Matiere.nom).all() if matieres_ids else []

    matiere = Matiere.query.filter(
        Matiere.id == matiere_id,
        Matiere.id.in_(matieres_ids)
    ).first() if matiere_id and matieres_ids else None

    if matiere_id and not matiere:
        flash('Matière non autorisée pour cette classe et cet examen.', 'danger')
        return redirect(url_for(
            'saisie', examen_id=examen.id, classe_id=classe.id
        ) if examen and classe else url_for('saisie'))

    candidats = []
    notes_existantes = {}

    if examen and classe and matiere:
        candidats = Candidat.query.filter_by(
            examen_id=examen.id,
            classe_id=classe.id
        ).order_by(Candidat.numero_table).all()

        for candidat in candidats:
            note = Note.query.filter_by(
                candidat_id=candidat.id,
                matiere_id=matiere.id
            ).first()
            if note:
                notes_existantes[candidat.id] = note

    if request.method == 'POST':
        autorisation = EnseignantMatiere.query.filter_by(
            enseignant_id=current_user.id,
            examen_id=examen.id if examen else None,
            classe_id=classe.id if classe else None,
            matiere_id=matiere.id if matiere else None
        ).first() if examen and classe and matiere else None

        if not autorisation:
            flash('Vous ne disposez pas de cette attribution.', 'danger')
            return redirect(url_for('saisie'))

        action = request.form.get('action')

        if action == 'save_one':
            numero = request.form.get('numero_table', '').strip()
            valeur = request.form.get('valeur', '').strip()
            est_abs = 'est_absence' in request.form

            candidat = Candidat.query.filter_by(
                examen_id=examen.id,
                classe_id=classe.id,
                numero_table=numero
            ).first()

            if not candidat:
                flash(f'N° {numero} introuvable dans cette classe.', 'danger')
            else:
                note = Note.query.filter_by(
                    candidat_id=candidat.id,
                    matiere_id=matiere.id
                ).first()

                if note and note.validee:
                    flash("Note déjà validée. Seul l'administrateur peut la modifier.", 'warning')
                else:
                    if est_abs:
                        nouvelle_valeur = None
                    else:
                        try:
                            nouvelle_valeur = float(valeur) if valeur else None
                        except ValueError:
                            flash('Valeur invalide.', 'danger')
                            return redirect(url_for(
                                'saisie', examen_id=examen.id,
                                classe_id=classe.id, matiere_id=matiere.id
                            ))

                        if nouvelle_valeur is not None and not 0 <= nouvelle_valeur <= 20:
                            flash('Note entre 0 et 20.', 'danger')
                            return redirect(url_for(
                                'saisie', examen_id=examen.id,
                                classe_id=classe.id, matiere_id=matiere.id
                            ))

                    if not note:
                        note = Note(
                            candidat_id=candidat.id,
                            matiere_id=matiere.id
                        )
                        db.session.add(note)

                    note.valeur = nouvelle_valeur
                    note.est_absence = est_abs
                    note.saisie_par_id = current_user.id
                    note.date_saisie = datetime.utcnow()
                    db.session.commit()
                    flash(f'Note enregistrée pour {numero}.', 'success')

        elif action == 'validate_all':
            count = 0
            for candidat in candidats:
                note = notes_existantes.get(candidat.id)
                if note and not note.validee and (
                    note.valeur is not None or note.est_absence
                ):
                    note.validee = True
                    count += 1

            db.session.commit()
            flash(f'{count} note(s) validée(s).', 'success')

        return redirect(url_for(
            'saisie', examen_id=examen.id,
            classe_id=classe.id, matiere_id=matiere.id
        ))

    return render_template(
        'saisie.html',
        examens=examens,
        examen=examen,
        classes=classes,
        classe=classe,
        matieres_dispo=matieres_dispo,
        matiere=matiere,
        candidats=candidats,
        notes_existantes=notes_existantes
    )

# ---------- Initialisation ----------
with app.app_context():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        admin = User(username='admin', role='admin', nom='ADMIN', prenom='Système')
        admin.set_password('admin123')
        db.session.add(admin)
    for s in ['All', 'Esp', 'A', 'C', 'D']:
        if not Serie.query.filter_by(nom=s).first():
            db.session.add(Serie(nom=s))

    classes_initiales = [
        ('3eALL', 'BEPC', 'All'),
        ('3eESP', 'BEPC', 'Esp'),
        ('1ereA', 'PROBATOIRE', 'A'),
        ('1ereC', 'PROBATOIRE', 'C'),
        ('1ereD', 'PROBATOIRE', 'D'),
        ('TleA', 'BAC', 'A'),
        ('TleC', 'BAC', 'C'),
        ('TleD', 'BAC', 'D'),
    ]

    for nom, type_examen, serie_nom in classes_initiales:
        if not Classe.query.filter_by(nom=nom).first():
            db.session.add(Classe(
                nom=nom,
                type_examen=type_examen,
                serie_nom=serie_nom
            ))

    db.session.commit()
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
