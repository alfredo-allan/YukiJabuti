from datetime import date
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import deferred

db = SQLAlchemy()


def _iso(d):
    return d.isoformat() if d else None


# As mídias (base64) ficam no banco, mas NUNCA vão dentro das listas/JSON:
# a coluna é "deferred" (só é lida quando o arquivo é pedido) e o JSON leva
# apenas o endereço do arquivo. Mandar vídeos inteiros no JSON travava o site.
def _media_url(caminho, tipo, versao=None):
    if not tipo:
        return None
    return f"/api{caminho}" + (f"?v={versao}" if versao else "")


class Jabuti(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(60), nullable=False)
    especie = db.Column(db.String(20), nullable=False, default="piranga")
    sexo = db.Column(db.String(20), default="nao-sei")
    nascimento = db.Column(db.Date)
    chegada = db.Column(db.Date, default=date.today)
    tutor = db.Column(db.String(60), default="")
    microchip = db.Column(db.String(40), default="")
    foto = deferred(db.Column(db.Text))  # data URL; servida em /api/jabutis/<id>/foto
    foto_tipo = db.Column(db.String(30))
    foto_versao = db.Column(db.Integer, default=0)
    criado_em = db.Column(db.Date, default=date.today)

    registros = db.relationship(
        "Registro", backref="jabuti", cascade="all, delete-orphan",
        order_by="(Registro.data, Registro.id)",
    )
    fotos = db.relationship(
        "PetFoto", backref="jabuti", cascade="all, delete-orphan",
        order_by="(PetFoto.data, PetFoto.id)",
    )

    @property
    def codigo(self):
        return f"JB-{self.id:04d}"

    def to_dict(self, com_registros=False, resumo=None):
        if resumo is None:
            medidas = [r for r in self.registros if r.peso_g is not None or r.comprimento_cm is not None]
            peso = next((r.peso_g for r in reversed(self.registros) if r.peso_g is not None), None)
            tam = next((r.comprimento_cm for r in reversed(self.registros) if r.comprimento_cm is not None), None)
            total_registros = len(self.registros)
            total_medidas = len(medidas)
        else:
            peso = resumo["peso_atual_g"]
            tam = resumo["tamanho_atual_cm"]
            total_registros = resumo["total_registros"]
            total_medidas = resumo["total_medidas"]
        d = {
            "id": self.id,
            "codigo": self.codigo,
            "nome": self.nome,
            "especie": self.especie,
            "sexo": self.sexo,
            "nascimento": _iso(self.nascimento),
            "chegada": _iso(self.chegada),
            "tutor": self.tutor,
            "microchip": self.microchip,
            "foto": _media_url(f"/jabutis/{self.id}/foto", self.foto_tipo, self.foto_versao or 1),
            "foto_tipo": self.foto_tipo,
            "criado_em": _iso(self.criado_em),
            "total_registros": total_registros,
            "total_medidas": total_medidas,
            "peso_atual_g": peso,
            "tamanho_atual_cm": tam,
        }
        if com_registros:
            d["registros"] = [r.to_dict() for r in self.registros]
        return d


class Ajuste(db.Model):
    """Chave/valor do servidor (ex.: hash da senha que a tutora criou)."""
    chave = db.Column(db.String(40), primary_key=True)
    valor = db.Column(db.Text, nullable=False)


class Registro(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    jabuti_id = db.Column(db.Integer, db.ForeignKey("jabuti.id"), nullable=False)
    data = db.Column(db.Date, nullable=False, default=date.today)
    peso_g = db.Column(db.Float)
    comprimento_cm = db.Column(db.Float)
    comeu = db.Column(db.Boolean, default=False)
    banho = db.Column(db.Boolean, default=False)
    sol = db.Column(db.Boolean, default=False)
    humor = db.Column(db.String(20), default="feliz")
    observacao = db.Column(db.String(300), default="")
    foto = deferred(db.Column(db.Text))
    foto_tipo = db.Column(db.String(30))

    def to_dict(self):
        return {
            "id": self.id,
            "data": _iso(self.data),
            "peso_g": self.peso_g,
            "comprimento_cm": self.comprimento_cm,
            "comeu": self.comeu,
            "banho": self.banho,
            "sol": self.sol,
            "humor": self.humor,
            "observacao": self.observacao,
            "foto": _media_url(f"/registros/{self.id}/foto", self.foto_tipo),
            "foto_tipo": self.foto_tipo,
        }


class PetFoto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    jabuti_id = db.Column(db.Integer, db.ForeignKey("jabuti.id"), nullable=False)
    foto = deferred(db.Column(db.Text, nullable=False))
    tipo = db.Column(db.String(30), nullable=False, default="image/jpeg")
    legenda = db.Column(db.String(200), default="")
    data = db.Column(db.Date, nullable=False, default=date.today)

    def to_dict(self):
        return {
            "id": self.id,
            "jabuti_id": self.jabuti_id,
            "foto": _media_url(f"/fotos/{self.id}/arquivo", self.tipo),
            "tipo": self.tipo,
            "media_type": self.tipo,
            "legenda": self.legenda,
            "data": _iso(self.data),
        }
