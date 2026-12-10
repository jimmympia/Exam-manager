from flask import Blueprint, render_template, redirect, url_for, flash, request, send_file
from flask_login import login_required, current_user
from functools import wraps
from app import db
from app.models import (User, Examen, Serie, Matiere, MatiereExamen, Candidat,
                        Note, EnseignantMatiere, NoteHistory)
from app.forms import (TeacherForm, MatiereForm, ExamenForm, CandidatForm,
                       MatiereExamenForm, AssignMatiereForm)
from datetime import datetime
import random
import io
from openpyxl import load_workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm

admin_bp = Blueprint('admin', __name__)

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('Accès réservé à l\'administrateur.', 'danger')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function

def generate_numero_table(examen_id):
    existing = {c.numero_table for c in Candidat.query.filter_by(examen_id=examen_id).all()}
    while True:
        num = f"{random.randint(1000, 9999)}"
        if num not in existing:
            return num

@admin_bp.route('/')
@admin_bp.route('/dashboard')
@login_required
@admin_required
def dashboard():
    nb_enseignants = User.query.filter_by(role='teacher').count()
    nb_candidats = Candidat.query.count()
    nb_examens = Examen.query.count()
    nb_matieres = Matiere.query.count()
    examens = Examen.query.order_by(Examen.annee.desc()).limit(5).all()
    return render_template('admin/dashboard.html',
                           nb_enseignants=nb_enseignants, nb_candidats=nb_candidats,
                           nb_examens=nb_examens, nb_matieres=nb_matieres, examens=examens)

@admin_bp.route('/enseignants')
@login_required
@admin_required
def enseignants():
    teachers = User.query.filter_by(role='teacher').order_by(User.nom).all()
    return render_template('admin/enseignants.html', teachers=teachers)

@admin_bp.route('/enseignants/ajouter', methods=['GET', 'POST'])
@login_required
@admin_required
def ajouter_enseignant():
    form = TeacherForm()
    if form.validate_on_submit():
        teacher = User(username=form.username.data, role='teacher',
                       nom=form.nom.data.upper(), prenom=form.prenom.data.title())
        teacher.set_password(form.password.data or 'enseignant123')
        db.session.add(teacher)
        db.session.commit()
        flash(f'Enseignant {teacher.nom} {teacher.prenom} ajouté.', 'success')
        return redirect(url_for('admin.enseignants'))
    return render_template('admin/enseignant_form.html', form=form, title='Ajouter un enseignant')

@admin_bp.route('/enseignants/<int:id>/modifier', methods=['GET', 'POST'])
@login_required
@admin_required
def modifier_enseignant(id):
    teacher = User.query.get_or_404(id)
    if teacher.role != 'teacher':
        flash('Utilisateur invalide.', 'danger')
        return redirect(url_for('admin.enseignants'))
    form = TeacherForm(obj=teacher)
    form.teacher_id = teacher.id
    if form.validate_on_submit():
        teacher.nom = form.nom.data.upper()
        teacher.prenom = form.prenom.data.title()
        teacher.username = form.username.data
        if form.password.data:
            teacher.set_password(form.password.data)
        db.session.commit()
        flash('Enseignant modifié.', 'success')
        return redirect(url_for('admin.enseignants'))
    return render_template('admin/enseignant_form.html', form=form, title='Modifier l\'enseignant')

@admin_bp.route('/enseignants/<int:id>/supprimer', methods=['POST'])
@login_required
@admin_required
def supprimer_enseignant(id):
    teacher = User.query.get_or_404(id)
    if teacher.role == 'teacher':
        db.session.delete(teacher)
        db.session.commit()
        flash('Enseignant supprimé.', 'success')
    return redirect(url_for('admin.enseignants'))

@admin_bp.route('/enseignants/<int:id>/matieres', methods=['GET', 'POST'])
@login_required
@admin_required
def attribuer_matieres(id):
    teacher = User.query.get_or_404(id)
    form = AssignMatiereForm()
    form.matiere_id.choices = [(m.id, m.nom) for m in Matiere.query.order_by(Matiere.nom).all()]
    form.examen_id.choices = [(0, 'Tous les examens')] + [(e.id, f"{e.type_examen} {e.annee}") for e in Examen.query.order_by(Examen.annee.desc()).all()]
    if form.validate_on_submit():
        examen_id = form.examen_id.data if form.examen_id.data != 0 else None
        exists = EnseignantMatiere.query.filter_by(enseignant_id=teacher.id, matiere_id=form.matiere_id.data, examen_id=examen_id).first()
        if not exists:
            db.session.add(EnseignantMatiere(enseignant_id=teacher.id, matiere_id=form.matiere_id.data, examen_id=examen_id))
            db.session.commit()
            flash('Matière attribuée.', 'success')
        else:
            flash('Cette attribution existe déjà.', 'warning')
        return redirect(url_for('admin.attribuer_matieres', id=id))
    attributions = EnseignantMatiere.query.filter_by(enseignant_id=teacher.id).all()
    return render_template('admin/attribuer_matieres.html', teacher=teacher, form=form, attributions=attributions)

@admin_bp.route('/enseignants/matiere/<int:id>/supprimer', methods=['POST'])
@login_required
@admin_required
def supprimer_attribution(id):
    em = EnseignantMatiere.query.get_or_404(id)
    teacher_id = em.enseignant_id
    db.session.delete(em)
    db.session.commit()
    flash('Attribution supprimée.', 'success')
    return redirect(url_for('admin.attribuer_matieres', id=teacher_id))

@admin_bp.route('/matieres')
@login_required
@admin_required
def matieres():
    return render_template('admin/matieres.html', matieres=Matiere.query.order_by(Matiere.nom).all())

@admin_bp.route('/matieres/ajouter', methods=['GET', 'POST'])
@login_required
@admin_required
def ajouter_matiere():
    form = MatiereForm()
    if form.validate_on_submit():
        if Matiere.query.filter_by(nom=form.nom.data.strip()).first():
            flash('Cette matière existe déjà.', 'warning')
        else:
            db.session.add(Matiere(nom=form.nom.data.strip(), coefficient_defaut=form.coefficient_defaut.data))
            db.session.commit()
            flash('Matière ajoutée.', 'success')
            return redirect(url_for('admin.matieres'))
    return render_template('admin/matiere_form.html', form=form, title='Ajouter une matière')

@admin_bp.route('/matieres/<int:id>/modifier', methods=['GET', 'POST'])
@login_required
@admin_required
def modifier_matiere(id):
    matiere = Matiere.query.get_or_404(id)
    form = MatiereForm(obj=matiere)
    if form.validate_on_submit():
        matiere.nom = form.nom.data.strip()
        matiere.coefficient_defaut = form.coefficient_defaut.data
        db.session.commit()
        flash('Matière modifiée.', 'success')
        return redirect(url_for('admin.matieres'))
    return render_template('admin/matiere_form.html', form=form, title='Modifier la matière')

@admin_bp.route('/matieres/<int:id>/supprimer', methods=['POST'])
@login_required
@admin_required
def supprimer_matiere(id):
    db.session.delete(Matiere.query.get_or_404(id))
    db.session.commit()
    flash('Matière supprimée.', 'success')
    return redirect(url_for('admin.matieres'))

@admin_bp.route('/examens')
@login_required
@admin_required
def examens():
    return render_template('admin/examens.html', examens=Examen.query.order_by(Examen.annee.desc()).all())

@admin_bp.route('/examens/ajouter', methods=['GET', 'POST'])
@login_required
@admin_required
def ajouter_examen():
    form = ExamenForm()
    if form.validate_on_submit():
        examen = Examen(type_examen=form.type_examen.data, annee=form.annee.data, session=form.session.data)
        db.session.add(examen)
        db.session.commit()
        flash(f'Examen {examen.type_examen} {examen.annee} créé.', 'success')
        return redirect(url_for('admin.examens'))
    return render_template('admin/examen_form.html', form=form, title='Créer un examen')

@admin_bp.route('/examens/<int:id>')
@login_required
@admin_required
def detail_examen(id):
    examen = Examen.query.get_or_404(id)
    candidats = Candidat.query.filter_by(examen_id=id).order_by(Candidat.nom, Candidat.prenom).all()
    classés = sum(1 for c in candidats if c.est_classé())
    non_classés = len(candidats) - classés
    admis = sum(1 for c in candidats if c.decision() == 'Admis')
    return render_template('admin/detail_examen.html', examen=examen, candidats=candidats,
                           matieres_examen=MatiereExamen.query.filter_by(examen_id=id).all(),
                           classés=classés, non_classés=non_classés, admis=admis)

@admin_bp.route('/examens/<int:id>/matieres', methods=['GET', 'POST'])
@login_required
@admin_required
def gerer_matieres_examen(id):
    examen = Examen.query.get_or_404(id)
    form = MatiereExamenForm()
    form.matiere_id.choices = [(m.id, m.nom) for m in Matiere.query.order_by(Matiere.nom).all()]
    form.serie_id.choices = [(0, 'Toutes les séries')] + [(s.id, s.nom) for s in Serie.query.all()]
    if form.validate_on_submit():
        serie_id = form.serie_id.data if form.serie_id.data != 0 else None
        exists = MatiereExamen.query.filter_by(examen_id=id, matiere_id=form.matiere_id.data, serie_id=serie_id).first()
        if not exists:
            db.session.add(MatiereExamen(examen_id=id, matiere_id=form.matiere_id.data,
                                         coefficient=form.coefficient.data, serie_id=serie_id))
            db.session.commit()
            flash('Matière associée.', 'success')
        else:
            flash('Association déjà existante.', 'warning')
        return redirect(url_for('admin.gerer_matieres_examen', id=id))
    return render_template('admin/matieres_examen.html', examen=examen, form=form,
                           matieres_examen=MatiereExamen.query.filter_by(examen_id=id).all())

@admin_bp.route('/examens/matiere/<int:id>/supprimer', methods=['POST'])
@login_required
@admin_required
def supprimer_matiere_examen(id):
    me = MatiereExamen.query.get_or_404(id)
    examen_id = me.examen_id
    db.session.delete(me)
    db.session.commit()
    flash('Association supprimée.', 'success')
    return redirect(url_for('admin.gerer_matieres_examen', id=examen_id))

@admin_bp.route('/examens/<int:examen_id>/candidats/ajouter', methods=['GET', 'POST'])
@login_required
@admin_required
def ajouter_candidat(examen_id):
    examen = Examen.query.get_or_404(examen_id)
    form = CandidatForm()
    if examen.type_examen == 'BEPC':
        series = Serie.query.filter(Serie.nom.in_(['All', 'Esp'])).all()
    else:
        series = Serie.query.filter(Serie.nom.in_(['All', 'Esp', 'C', 'D'])).all()
    form.serie_id.choices = [(s.id, s.nom) for s in series]
    if form.validate_on_submit():
        numero = generate_numero_table(examen_id)
        candidat = Candidat(nom=form.nom.data.upper(), prenom=form.prenom.data.title(),
                            numero_table=numero, examen_id=examen_id, serie_id=form.serie_id.data)
        db.session.add(candidat)
        db.session.commit()
        flash(f'Candidat ajouté. N° de table : {numero}', 'success')
        return redirect(url_for('admin.detail_examen', id=examen_id))
    return render_template('admin/candidat_form.html', form=form, examen=examen, title='Ajouter un candidat')

@admin_bp.route('/candidats/<int:id>/supprimer', methods=['POST'])
@login_required
@admin_required
def supprimer_candidat(id):
    candidat = Candidat.query.get_or_404(id)
    examen_id = candidat.examen_id
    db.session.delete(candidat)
    db.session.commit()
    flash('Candidat supprimé.', 'success')
    return redirect(url_for('admin.detail_examen', id=examen_id))

@admin_bp.route('/examens/<int:id>/import', methods=['GET', 'POST'])
@login_required
@admin_required
def import_candidats(id):
    examen = Examen.query.get_or_404(id)
    if request.method == 'POST':
        file = request.files.get('file')
        if file and file.filename.endswith('.xlsx'):
            try:
                wb = load_workbook(file)
                ws = wb.active
                count = 0
                for row in ws.iter_rows(min_row=2, values_only=True):
                    if not row[0] or not row[1]:
                        continue
                    nom = str(row[0]).strip().upper()
                    prenom = str(row[1]).strip().title()
                    serie_nom = str(row[2]).strip() if row[2] else 'All'
                    serie = Serie.query.filter_by(nom=serie_nom).first() or Serie.query.filter_by(nom='All').first()
                    numero = generate_numero_table(id)
                    db.session.add(Candidat(nom=nom, prenom=prenom, numero_table=numero,
                                            examen_id=id, serie_id=serie.id))
                    count += 1
                db.session.commit()
                flash(f'{count} candidats importés.', 'success')
            except Exception as e:
                flash(f'Erreur import : {str(e)}', 'danger')
        else:
            flash('Fichier Excel (.xlsx) requis.', 'warning')
        return redirect(url_for('admin.detail_examen', id=id))
    return render_template('admin/import_candidats.html', examen=examen)

@admin_bp.route('/notes/<int:note_id>/modifier', methods=['GET', 'POST'])
@login_required
@admin_required
def modifier_note(note_id):
    note = Note.query.get_or_404(note_id)
    if request.method == 'POST':
        ancienne = note.valeur
        etait_abs = note.est_absence
        try:
            val = request.form.get('valeur')
            est_abs = 'est_absence' in request.form
            if est_abs:
                note.valeur = None
                note.est_absence = True
            else:
                note.valeur = float(val) if val else None
                note.est_absence = False
                if note.valeur is not None and (note.valeur < 0 or note.valeur > 20):
                    flash('Note entre 0 et 20.', 'danger')
                    return redirect(url_for('admin.modifier_note', note_id=note_id))
            db.session.add(NoteHistory(note_id=note.id, ancienne_valeur=ancienne, nouvelle_valeur=note.valeur,
                                       etait_absence=etait_abs, est_absence=note.est_absence,
                                       modifie_par_id=current_user.id, motif=request.form.get('motif', 'Modif admin')))
            db.session.commit()
            flash('Note modifiée.', 'success')
            return redirect(url_for('admin.detail_examen', id=note.candidat.examen_id))
        except ValueError:
            flash('Valeur invalide.', 'danger')
    return render_template('admin/modifier_note.html', note=note)

@admin_bp.route('/examens/<int:id>/resultats')
@login_required
@admin_required
def resultats(id):
    examen = Examen.query.get_or_404(id)
    serie_id = request.args.get('serie', type=int)
    query = Candidat.query.filter_by(examen_id=id)
    if serie_id:
        query = query.filter_by(serie_id=serie_id)
    candidats = query.order_by(Candidat.nom, Candidat.prenom).all()
    matieres_examen = MatiereExamen.query.filter_by(examen_id=id).all()
    matieres_dict = {}
    for me in matieres_examen:
        if me.matiere.nom not in matieres_dict:
            matieres_dict[me.matiere.nom] = me
    return render_template('admin/resultats.html', examen=examen, candidats=candidats,
                           matieres=list(matieres_dict.values()), series=Serie.query.all(), serie_id=serie_id)

@admin_bp.route('/examens/<int:id>/statistiques')
@login_required
@admin_required
def statistiques(id):
    examen = Examen.query.get_or_404(id)
    candidats = Candidat.query.filter_by(examen_id=id).all()
    classés = [c for c in candidats if c.est_classé()]
    non_classés = [c for c in candidats if not c.est_classé()]
    admis = [c for c in classés if c.decision() == 'Admis']
    ajournes = [c for c in classés if c.decision() == 'Ajourné']
    stats_series = {}
    for s in Serie.query.all():
        cands = [c for c in candidats if c.serie_id == s.id]
        if cands:
            cl = [c for c in cands if c.est_classé()]
            stats_series[s.nom] = {'total': len(cands), 'classés': len(cl),
                                   'non_classés': len(cands)-len(cl),
                                   'admis': sum(1 for c in cl if c.decision()=='Admis'),
                                   'ajournes': sum(1 for c in cl if c.decision()=='Ajourné')}
    stats_matieres = {}
    for me in MatiereExamen.query.filter_by(examen_id=id).all():
        notes = Note.query.join(Candidat).filter(
            Candidat.examen_id==id, Note.matiere_id==me.matiere_id,
            Note.est_absence==False, Note.valeur!=None).all()
        if notes:
            vals = [n.valeur for n in notes]
            stats_matieres[me.matiere.nom] = {'max': max(vals), 'min': min(vals),
                                              'moyenne': round(sum(vals)/len(vals), 2), 'nb': len(vals)}
    return render_template('admin/statistiques.html', examen=examen, total=len(candidats),
                           classés=len(classés), non_classés=len(non_classés),
                           admis=len(admis), ajournes=len(ajournes),
                           stats_series=stats_series, stats_matieres=stats_matieres)

@admin_bp.route('/examens/<int:id>/export_pdf')
@login_required
@admin_required
def export_pdf(id):
    examen = Examen.query.get_or_404(id)
    candidats = Candidat.query.filter_by(examen_id=id).order_by(Candidat.nom, Candidat.prenom).all()
    matieres_examen = MatiereExamen.query.filter_by(examen_id=id).all()
    matieres = sorted(list({me.matiere for me in matieres_examen}), key=lambda m: m.nom)
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), leftMargin=1*cm, rightMargin=1*cm, topMargin=1.5*cm, bottomMargin=1.5*cm)
    styles = getSampleStyleSheet()
    elements = []
    title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=14, alignment=1)
    elements.append(Paragraph(f"Résultats - {examen.type_examen} {examen.annee} ({examen.session})", title_style))
    elements.append(Spacer(1, 0.5*cm))
    header = ['N°', 'Nom', 'Prénom', 'Série', 'N° Table'] + [m.nom[:12] for m in matieres] + ['Moy.', 'Décision']
    data = [header]
    for i, c in enumerate(candidats, 1):
        row = [str(i), c.nom, c.prenom, c.serie.nom, c.numero_table]
        notes_dict = {n.matiere_id: n for n in c.notes}
        for m in matieres:
            n = notes_dict.get(m.id)
            if n is None: row.append('-')
            elif n.est_absence: row.append('ABS')
            else: row.append(str(n.valeur) if n.valeur is not None else '-')
        moy = c.moyenne()
        row.append(str(moy) if moy is not None else '-')
        row.append(c.decision())
        data.append(row)
    table = Table(data, repeatRows=1)
    style = TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a365d')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
        ('TOPPADDING', (0, 0), (-1, 0), 8),
    ])
    for i, c in enumerate(candidats, 1):
        if c.decision() == 'Admis':
            style.add('BACKGROUND', (0, i), (-1, i), colors.HexColor('#c6f6d5'))
        elif c.decision() == 'Non classé':
            style.add('BACKGROUND', (0, i), (-1, i), colors.HexColor('#feebc8'))
    table.setStyle(style)
    elements.append(table)
    doc.build(elements)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True,
                     download_name=f"resultats_{examen.type_examen}_{examen.annee}.pdf",
                     mimetype='application/pdf')
