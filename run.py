import os
from pathlib import Path

Path(__file__).resolve().parent.joinpath('instance').mkdir(exist_ok=True)
Path(__file__).resolve().parent.joinpath('instance', 'uploads').mkdir(exist_ok=True)

from app import create_app

app = create_app()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
