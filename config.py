import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'change-me-in-production-exam-2024'

    DATABASE_URL = os.environ.get('DATABASE_URL', '')
    if DATABASE_URL.lower().startswith('postgresql://'):
        DATABASE_URL = 'postgresql+psycopg2://' + DATABASE_URL.split('://', 1)[1]

    SQLALCHEMY_DATABASE_URI = DATABASE_URL or f'sqlite:///{BASE_DIR / "exam.db"}'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
