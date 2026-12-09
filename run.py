import os
from pathlib import Path
from app import create_app

Path(__file__).resolve().parent.joinpath('instance').mkdir(exist_ok=True)
Path(__file__).resolve().parent.joinpath('instance', 'uploads').mkdir(exist_ok=True)

app = create_app()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=os.environ.get('FLASK_DEBUG', '0') == '1', host='0.0.0.0', port=port)
