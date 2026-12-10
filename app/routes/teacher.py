from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from functools import wraps
from app import db
from app.models import Examen, Matiere, MatiereExamen, Candidat, Note, EnseignantMatiere
from datetime import datetime

teacher_bp = Blueprint('teacher', __name__)

def teacher_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'teacher':
            flash('Accès réservé aux enseignants.', 'danger')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function

@teacher_bp.route('/')
@teacher_bp.route('/dashboard')
@login_required
@teacher_required
def dashboard():
    attributions = EnseignantMatiere.query.filter_by(enseignant_id=current_user.id).all()
    matieres_ids = list({a.matiere_id for a in attributions})
    matieres = Matiere.query.filter(Matiere.id.in_(matieres_ids)).all() if matieres_ids else []
    examens = Examen.query.filter_by(est_actif=True).order_by(Examen.annee.desc()).all()
    return render_template('teacher/dashboard.html', matieres=matieres, examens=examens, attributions=attributions)

@teacher_bp.route('/saisie', methods=['GET', 'POST'])
@login_required
@teacher_required
def saisie_notes():
    attributions = EnseignantMatiere.query.filter_by(enseignant_id=current_user.id).all()
    matieres_ids = list({a.matiere_id for a in attributions})
    examens = Examen.query.filter_by(est_actif=True).order_by(Examen.annee.desc()).all()

    examen_id = request.args.get('examen_id', type=int) or request.form.get('examen_id', type=int)
    matiere_id = request.args.get('matiere_id', type=int) or request.form.get('matiere_id', type=int)

    examen = Examen.query.get(examen_id) if examen_id else None
    matiere = Matiere.query.get(matiere_id) if matiere_id else None

    if matiere and matiere.id not in matieres_ids:
        flash('Vous n\'êtes pas autorisé à saisir les notes de cette matière.', 'danger')
        return redirect(url_for('teacher.saisie_notes'))

    matieres_dispo = []
    if examen:
        mes_matieres = Matiere.query.filter(Matiere.id.in_(matieres_ids)).all()
        matieres_examen_ids = [me.matiere_id for me in MatiereExamen.query.filter_by(examen_id=examen.id).all()]
        matieres_dispo = [m for m in mes_matieres if m.id in matieres_examen_ids]

    candidats = []
    notes_existantes = {}
    if examen and matiere:
        candidats = Candidat.query.filter_by(examen_id=examen.id).order_by(Candidat.numero_table).all()
        for c in candidats:
            note = Note.query.filter_by(candidat_id=c.id, matiere_id=matiere.id).first()
            if note:
                notes_existantes[c.id] = note

    if request.method == 'POST' and examen and matiere:
        action = request.form.get('action')
        if action == 'save_one':
            numero = request.form.get('numero_table', '').strip()
            valeur = request.form.get('valeur', '').strip()
            est_absence = 'est_absence' in request.form
            candidat = Candidat.query.filter_by(examen_id=examen.id, numero_table=numero).first()
            if not candidat:
                flash(f'Aucun candidat avec le n° de table {numero} pour cet examen.', 'danger')
            else:
                note = Note.query.filter_by(candidat_id=candidat.id, matiere_id=matiere.id).first()
                if note and note.validee:
                    flash('Cette note est déjà validée. Seul l\'administrateur peut la modifier.', 'warning')
                else:
                    if not note:
                        note = Note(candidat_id=candidat.id, matiere_id=matiere.id)
                        db.session.add(note)
                    if est_absence:
                        note.valeur = None
                        note.est_absence = True
                    else:
                        try:
                            val = float(valeur) if valeur else None
                            if val is not None and (val < 0 or val > 20):
                                flash('La note doit être entre 0 et 20.', 'danger')
                                return redirect(url_for('teacher.saisie_notes', examen_id=examen.id, matiere_id=matiere.id))
                            note.valeur = val
                            note.est_absence = False
                        except ValueError:
                            flash('Valeur de note invalide.', 'danger')
                            return redirect(url_for('teacher.saisie_notes', examen_id=examen.id, matiere_id=matiere.id))
                    note.saisie_par_id = current_user.id
                    note.date_saisie = datetime.utcnow()
                    db.session.commit()
                    flash(f'Note enregistrée pour le n° {numero}.', 'success')
            return redirect(url_for('teacher.saisie_notes', examen_id=examen.id, matiere_id=matiere.id))

        elif action == 'validate_all':
            count = 0
            for c in candidats:
                note = notes_existantes.get(c.id)
                if note and not note.validee and (note.valeur is not None or note.est_absence):
                    note.validee = True
                    note.date_validation = datetime.utcnow()
                    count += 1
            db.session.commit()
            flash(f'{count} note(s) validée(s). Elles ne peuvent plus être modifiées.', 'success')
            return redirect(url_for('teacher.saisie_notes', examen_id=examen.id, matiere_id=matiere.id))

    return render_template('teacher/saisie_notes.html',
                           examens=examens, examen=examen,
                           matieres_dispo=matieres_dispo, matiere=matiere,
                           candidats=candidats, notes_existantes=notes_existantes)
