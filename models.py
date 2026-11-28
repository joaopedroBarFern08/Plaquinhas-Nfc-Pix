from database import db
from datetime import datetime


class QRCode(db.Model):
    __tablename__ = "qrcodes"

    id = db.Column(db.Integer, primary_key=True)

    codigo = db.Column(
        db.String(30),
        unique=True,
        nullable=False,
        index=True
    )

    tipo_chave_pix = db.Column(
        db.String(20),
        nullable=True
    )

    chave_pix = db.Column(
        db.String(150),
        nullable=True
    )

    nome_pix = db.Column(
        db.String(100),
        nullable=True
    )

    cidade_pix = db.Column(
        db.String(100),
        nullable=True
    )

    tipo = db.Column(
        db.String(30),
        nullable=False
    )

    cliente = db.Column(
        db.String(150),
        nullable=True
    )

    destino = db.Column(
        db.Text,
        nullable=True
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="disponivel"
    )

    acessos = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    criado_em = db.Column(
        db.DateTime,
        default=datetime.now
    )

    ativado_em = db.Column(
        db.DateTime,
        nullable=True
    )

    ultimo_acesso = db.Column(
        db.DateTime,
        nullable=True
    )