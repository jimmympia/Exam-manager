from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from config import Config

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message_category = 'warning'
login_manager.login_message = "Veuillez vous connecter pour accéder à cette page."

def create_app(config_class=Config):
    application = Flask(__name__)
    application.config.from_object(config_class)

    db.init_app(application)
    login_manager.init_app(application)

    from app.routes.auth import auth_bp
    from app.routes.admin import admin_bp
    from app.routes.teacher import teacher_bp
    from app.routes.main import main_bp

    application.register_blueprint(auth_bp)
    application.register_blueprint(admin_bp, url_prefix='/admin')
    application.register_blueprint(teacher_bp, url_prefix='/teacher')
    application.register_blueprint(main_bp)

    with application.app_context():
        db.create_all()
        from app.models import User, Serie
        if not User.query.filter_by(username='admin').first():
            admin = User(
                username='admin',
                role='admin',
                nom='Administrateur',
                prenom='Système'
            )
            admin.set_password('admin123')
            db.session.add(admin)

        for s in ['All', 'Esp', 'C', 'D']:
            if not Serie.query.filter_by(nom=s).first():
                db.session.add(Serie(nom=s))

        db.session.commit()

    return application
