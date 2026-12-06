"""API do Yuki Jabuti — Flask + SQLite (pronta para o PythonAnywhere)."""
from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from config import Config
from sqlalchemy import inspect, text

from models import db
from routes import api


def create_app(config=Config):
    app = Flask(__name__)
    app.config.from_object(config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Defina a variável de ambiente SECRET_KEY (veja o README).")

    origens = [o.strip() for o in app.config["FRONTEND_ORIGIN"].split(",") if o.strip()]
    CORS(app, resources={r"/api/*": {"origins": origens}})

    db.init_app(app)
    app.register_blueprint(api)

    @app.errorhandler(HTTPException)
    def erro(e):
        msg = e.description if e.code in (400, 401, 404, 429) else "Algo deu errado no servidor."
        if e.code == 413:
            msg = "O arquivo enviado é grande demais."
        return jsonify({"erro": msg}), e.code

    with app.app_context():
        db.create_all()
        _migrar_schema()
    return app


def _migrar_schema():
    """Adds columns introduced after the initial SQLite schema without resetting data."""
    inspector = inspect(db.engine)
    additions = {
        "jabuti": {"foto_tipo": "VARCHAR(30)", "foto_versao": "INTEGER DEFAULT 0"},
        "registro": {"foto": "TEXT", "foto_tipo": "VARCHAR(30)"},
        "pet_foto": {"tipo": "VARCHAR(30)"},
    }
    for table, columns in additions.items():
        if not inspector.has_table(table):
            continue
        existing = {column["name"] for column in inspector.get_columns(table)}
        for name, definition in columns.items():
            if name not in existing:
                db.session.execute(text(
                    f'ALTER TABLE "{table}" ADD COLUMN "{name}" {definition}'
                ))
    # Registros antigos têm a mídia mas não o tipo: o tipo é o que diz se há arquivo.
    for table in ("jabuti", "registro"):
        db.session.execute(text(
            f"UPDATE \"{table}\" SET foto_tipo = lower(substr(foto, 6, instr(foto, ';') - 6)) "
            "WHERE foto IS NOT NULL AND foto != '' AND foto_tipo IS NULL AND instr(foto, ';') > 6"
        ))
    if inspector.has_table("pet_foto"):
        foto_columns = {column["name"] for column in inspector.get_columns("pet_foto")}
        tipo_anterior = "NULLIF(foto_tipo, '')" if "foto_tipo" in foto_columns else "NULL"
        db.session.execute(text(
            "UPDATE pet_foto SET tipo = COALESCE("
            f"{tipo_anterior}, "
            "CASE WHEN foto IS NOT NULL AND substr(foto, 1, 5) = 'data:' "
            "AND instr(foto, ';') > 6 "
            "THEN lower(substr(foto, 6, instr(foto, ';') - 6)) END, "
            "'image/jpeg') WHERE tipo IS NULL OR tipo = ''"
        ))
    db.session.commit()


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
