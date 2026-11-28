import os
import secrets
import io
import zipfile

from datetime import datetime
from functools import wraps
from urllib.parse import urlsplit

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    abort,
    send_file,
    flash
)

from dotenv import load_dotenv
from PIL import Image
import qrcode

from database import db
from models import QRCode

import unicodedata
from decimal import Decimal, InvalidOperation


load_dotenv()

app = Flask(__name__)

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
IS_PRODUCTION = APP_ENV == "production"

secret_key = os.getenv("SECRET_KEY")
if IS_PRODUCTION and (not secret_key or len(secret_key) < 32):
    raise RuntimeError(
        "Defina SECRET_KEY em produção com pelo menos 32 caracteres."
    )

admin_user = os.getenv("ADMIN_USER", "admin")
admin_password = os.getenv("ADMIN_PASSWORD", "admin")
if IS_PRODUCTION and (
    not admin_user
    or admin_user == "admin"
    or not admin_password
    or admin_password == "admin"
):
    raise RuntimeError(
        "Defina ADMIN_USER e ADMIN_PASSWORD antes de iniciar em produção."
    )

app.config.update(
    SECRET_KEY=secret_key or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=IS_PRODUCTION,
)

database_url = os.getenv("DATABASE_URL", "sqlite:///qrcodes.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)


BASE_URL = os.getenv(
    "BASE_URL",
    "http://127.0.0.1:5000"
).rstrip("/")
if IS_PRODUCTION:
    parsed_base_url = urlsplit(BASE_URL)
    if parsed_base_url.scheme != "https" or not parsed_base_url.netloc:
        raise RuntimeError(
            "Em produção, BASE_URL precisa ser um endereço HTTPS válido."
        )


ADMIN_USER = admin_user

ADMIN_PASSWORD = admin_password


QR_FOLDER = os.path.join(app.root_path, "static", "qrcodes")
IMPRESSOES_FOLDER = os.path.join(app.root_path, "static", "impressoes")
ARTES_FOLDER = os.path.join(app.root_path, "artes")


os.makedirs(QR_FOLDER, exist_ok=True)
os.makedirs(IMPRESSOES_FOLDER, exist_ok=True)
os.makedirs(ARTES_FOLDER, exist_ok=True)


# ============================================================
# MODELOS
# ============================================================

ARTES = {
    "instagram_claro": {
        "nome": "Instagram - Claro",
        "arquivo": "instagram_claro.png",
        "prefixo": "IG",
        "cor_qr": "preto",
        "qr_x": 660,
        "qr_y": 630,
        "qr_tamanho": 440
    },

    "instagram_escuro": {
        "nome": "Instagram - Escuro",
        "arquivo": "instagram_escuro.png",
        "prefixo": "IG",
        "cor_qr": "branco",
        "qr_x": 660,
        "qr_y": 630,
        "qr_tamanho": 440
    },

    "whatsapp_claro": {
        "nome": "WhatsApp - Claro",
        "arquivo": "whatsapp_claro.png",
        "prefixo": "WA",
        "cor_qr": "preto",
        "qr_x": 660,
        "qr_y": 630,
        "qr_tamanho": 440
    },

    "whatsapp_escuro": {
        "nome": "WhatsApp - Escuro",
        "arquivo": "whatsapp_escuro.png",
        "prefixo": "WA",
        "cor_qr": "branco",
        "qr_x": 660,
        "qr_y": 630,
        "qr_tamanho": 440
    },

    "google_claro": {
        "nome": "Google Avaliações - Claro",
        "arquivo": "google_claro.png",
        "prefixo": "GO",
        "cor_qr": "preto",
        "qr_x": 660,
        "qr_y": 630,
        "qr_tamanho": 440
    },

    "google_escuro": {
        "nome": "Google Avaliações - Escuro",
        "arquivo": "google_escuro.png",
        "prefixo": "GO",
        "cor_qr": "branco",
        "qr_x": 660,
        "qr_y": 630,
        "qr_tamanho": 440
    },

    "pix_claro": {
        "nome": "Pix - Claro",
        "arquivo": "pix_claro.png",
        "prefixo": "PX",
        "cor_qr": "preto",
        "qr_x": 660,
        "qr_y": 630,
        "qr_tamanho": 440
    },

    "pix_escuro": {
        "nome": "Pix - Escuro",
        "arquivo": "pix_escuro.png",
        "prefixo": "PX",
        "cor_qr": "branco",
        "qr_x": 660,
        "qr_y": 630,
        "qr_tamanho": 440
    }
}

def normalizar_chave_pix(chave, tipo):

    chave = chave.strip()

    # CELULAR
    if tipo == "telefone":

        numeros = "".join(
            c for c in chave
            if c.isdigit()
        )

        # Caso tenha digitado +55 ou 55
        if numeros.startswith("55") and len(numeros) >= 12:
            numeros = numeros[2:]

        return "+55" + numeros


    # CPF / CNPJ
    if tipo in ("cpf", "cnpj"):

        return "".join(
            c for c in chave
            if c.isdigit()
        )


    # E-MAIL
    if tipo == "email":

        return chave.lower()


    # CHAVE ALEATÓRIA
    if tipo == "aleatoria":

        return chave


    raise ValueError(
        "Tipo de chave Pix inválido."
    )


def eh_pix(qr):
    return qr.tipo.startswith("pix")

def campo_emv(id_campo, valor):
    valor = str(valor)
    tamanho = len(valor.encode("utf-8"))
    return f"{id_campo}{tamanho:02d}{valor}"


def limpar_texto_pix(texto, limite):
    """
    Remove acentos e caracteres problemáticos para os campos
    de nome/cidade do BR Code.
    """
    texto = unicodedata.normalize("NFKD", texto)
    texto = texto.encode("ASCII", "ignore").decode("ASCII")
    texto = texto.upper().strip()

    # Mantém letras, números e espaços
    texto = "".join(
        c for c in texto
        if c.isalnum() or c == " "
    )

    return texto[:limite]


def crc16_pix(payload):
    """
    CRC-16/CCITT-FALSE
    Polinômio 0x1021
    Valor inicial 0xFFFF
    """
    crc = 0xFFFF

    for byte in payload.encode("utf-8"):
        crc ^= byte << 8

        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF

    return f"{crc:04X}"


def gerar_pix_copia_cola(
    chave,
    nome,
    cidade,
    valor,
    txid="***"
):
    chave = chave.strip()

    nome = limpar_texto_pix(nome, 25)
    cidade = limpar_texto_pix(cidade, 15)

    try:
        valor_decimal = Decimal(
            str(valor).replace(".", "").replace(",", ".")
        ).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError("Valor Pix inválido.")

    if valor_decimal <= 0:
        raise ValueError("O valor deve ser maior que zero.")

    # Merchant Account Information
    merchant_account = (
        campo_emv("00", "br.gov.bcb.pix")
        + campo_emv("01", chave)
    )

    # Additional Data Field
    additional_data = campo_emv("05", txid)

    payload = ""

    # Payload Format Indicator
    payload += campo_emv("00", "01")

    # Merchant Account Information
    payload += campo_emv("26", merchant_account)

    # Merchant Category Code
    payload += campo_emv("52", "0000")

    # Transaction Currency = BRL
    payload += campo_emv("53", "986")

    # Valor
    payload += campo_emv(
        "54",
        f"{valor_decimal:.2f}"
    )

    # País
    payload += campo_emv("58", "BR")

    # Nome
    payload += campo_emv("59", nome)

    # Cidade
    payload += campo_emv("60", cidade)

    # TXID
    payload += campo_emv(
        "62",
        additional_data
    )

    # Campo CRC
    payload += "6304"

    crc = crc16_pix(payload)

    return payload + crc
# ============================================================
# LOGIN
# ============================================================

def login_required(func):

    @wraps(func)
    def wrapper(*args, **kwargs):

        if not session.get("admin"):
            return redirect(
                url_for(
                    "login",
                    next=request.url
                )
            )

        return func(*args, **kwargs)

    return wrapper


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        usuario = request.form.get(
            "usuario",
            ""
        )

        senha = request.form.get(
            "senha",
            ""
        )

        if (
            secrets.compare_digest(usuario, ADMIN_USER)
            and
            secrets.compare_digest(senha, ADMIN_PASSWORD)
        ):

            session["admin"] = True

            destino = request.args.get("next")

            if destino:
                return redirect(destino)

            return redirect(
                url_for("dashboard")
            )

        flash(
            "Usuário ou senha incorretos.",
            "erro"
        )

    return render_template("login.html")


@app.route("/logout")
def logout():

    session.clear()

    return redirect(
        url_for("login")
    )


# ============================================================
# GERAR CÓDIGO
# ============================================================

def gerar_codigo(tipo):

    prefixo = ARTES[tipo]["prefixo"]

    while True:

        codigo = (
            prefixo
            + "-"
            + secrets.token_hex(4).upper()
        )

        existe = QRCode.query.filter_by(
            codigo=codigo
        ).first()

        if not existe:
            return codigo


# ============================================================
# GERAR QR
# ============================================================

def gerar_qrcode(codigo, tipo):

    url = f"{BASE_URL}/q/{codigo}"

    config = ARTES[tipo]
    cor_qr = config["cor_qr"]

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=15,
        border=4
    )

    qr.add_data(url)
    qr.make(fit=True)

    # Gera preto ou branco
    fill_color = "white" if cor_qr == "branco" else "black"

    imagem = qr.make_image(
        fill_color=fill_color,
        back_color="red"  # cor temporária para remover depois
    ).convert("RGBA")

    pixels = imagem.load()

    # Remove o fundo vermelho, deixando transparente
    for y in range(imagem.height):
        for x in range(imagem.width):

            r, g, b, a = pixels[x, y]

            if r > 200 and g < 80 and b < 80:
                pixels[x, y] = (255, 255, 255, 0)

    caminho = os.path.join(
        QR_FOLDER,
        f"{codigo}.png"
    )

    imagem.save(caminho, "PNG")

    return caminho


# ============================================================
# CRIAR IMPRESSÃO
# ============================================================

def criar_impressao(codigo, tipo):

    config = ARTES[tipo]

    modelo_path = os.path.join(
        ARTES_FOLDER,
        config["arquivo"]
    )

    if not os.path.exists(modelo_path):
        raise FileNotFoundError(
            f"Arte não encontrada: {modelo_path}"
        )

    # Mantém RGBA durante a composição
    modelo = Image.open(
        modelo_path
    ).convert("RGBA")

    qr_path = os.path.join(
        QR_FOLDER,
        f"{codigo}.png"
    )

    qr = Image.open(
        qr_path
    ).convert("RGBA")

    tamanho = config["qr_tamanho"]

    # NEAREST é importante para não borrar os módulos do QR
    qr = qr.resize(
        (tamanho, tamanho),
        Image.Resampling.NEAREST
    )

    # Cola respeitando a transparência
    modelo.alpha_composite(
        qr,
        (
            config["qr_x"],
            config["qr_y"]
        )
    )

    saida = os.path.join(
        IMPRESSOES_FOLDER,
        f"{codigo}.png"
    )

    # Continua PNG para preservar qualidade/transparência
    modelo.save(
        saida,
        "PNG",
        dpi=(300, 300)
    )

    return saida


# ============================================================
# DASHBOARD
# ============================================================

@app.route("/")
@login_required
def dashboard():

    qrs = QRCode.query.order_by(
        QRCode.id.desc()
    ).all()

    estoque = {}

    for tipo in ARTES:

        estoque[tipo] = QRCode.query.filter_by(
            tipo=tipo,
            status="disponivel"
        ).count()

    total_ativos = QRCode.query.filter_by(
        status="ativo"
    ).count()

    total_disponiveis = QRCode.query.filter_by(
        status="disponivel"
    ).count()

    total_acessos = (
        db.session.query(
            db.func.sum(QRCode.acessos)
        ).scalar()
        or 0
    )

    return render_template(
        "dashboard.html",

        qrs=qrs,
        artes=ARTES,
        estoque=estoque,

        total_ativos=total_ativos,
        total_disponiveis=total_disponiveis,
        total_acessos=total_acessos
    )


# ============================================================
# PRODUÇÃO
# ============================================================

@app.route(
    "/produzir",
    methods=["GET", "POST"]
)
@login_required
def produzir():

    if request.method == "POST":

        tipo = request.form.get("tipo")

        if tipo not in ARTES:
            abort(400)

        try:
            quantidade = int(
                request.form.get(
                    "quantidade",
                    1
                )
            )

        except ValueError:
            quantidade = 1

        quantidade = max(
            1,
            min(quantidade, 100)
        )

        gerados = []

        try:

            for _ in range(quantidade):

                codigo = gerar_codigo(tipo)

                qr = QRCode(
                    codigo=codigo,
                    tipo=tipo,
                    status="disponivel"
                )

                db.session.add(qr)

                gerar_qrcode(codigo, tipo)
                criar_impressao(
                    codigo,
                    tipo
                )

                gerados.append(codigo)

            db.session.commit()

        except Exception:

            db.session.rollback()
            raise

        session["ultima_producao"] = gerados

        flash(
            f"{quantidade} peças geradas.",
            "sucesso"
        )

        return redirect(
            url_for("produzir")
        )

    ultima_producao = session.get(
        "ultima_producao",
        []
    )

    return render_template(
        "produzir.html",
        artes=ARTES,
        ultima_producao=ultima_producao
    )


# ============================================================
# BAIXAR LOTE EM ZIP
# ============================================================

@app.route("/baixar-lote")
@login_required
def baixar_lote():

    codigos = session.get(
        "ultima_producao",
        []
    )

    if not codigos:
        return redirect(
            url_for("produzir")
        )

    memoria = io.BytesIO()

    with zipfile.ZipFile(
        memoria,
        "w",
        zipfile.ZIP_DEFLATED
    ) as arquivo_zip:

        for codigo in codigos:

            caminho = os.path.join(
                IMPRESSOES_FOLDER,
                f"{codigo}.png"
            )

            if os.path.exists(caminho):

                arquivo_zip.write(
                    caminho,
                    f"{codigo}.png"
                )

    memoria.seek(0)

    return send_file(
        memoria,
        mimetype="application/zip",
        as_attachment=True,
        download_name="impressoes.zip"
    )


@app.route(
    "/pix/<codigo>",
    methods=["GET", "POST"]
)
def pagar_pix(codigo):

    qr = QRCode.query.filter_by(
        codigo=codigo
    ).first_or_404()

    if not eh_pix(qr):
        abort(404)

    if qr.status != "ativo":
        abort(404)

    codigo_pix = None
    valor = None

    if request.method == "POST":

        valor = request.form.get(
            "valor",
            ""
        ).strip()

        try:

            codigo_pix = gerar_pix_copia_cola(
                chave=qr.chave_pix,
                nome=qr.nome_pix,
                cidade=qr.cidade_pix,
                valor=valor
            )

        except ValueError as erro:

            flash(
                str(erro),
                "erro"
            )

            return redirect(
                request.url
            )

    return render_template(
        "pagar_pix.html",
        qr=qr,
        codigo_pix=codigo_pix,
        valor=valor
    )


# ============================================================
# ROTA DO QR / NFC
# ============================================================

@app.route("/q/<codigo>")
def abrir_qr(codigo):

    qr = QRCode.query.filter_by(
        codigo=codigo
    ).first()

    if not qr:
        abort(404)

    # ----------------------------------------
    # AINDA NÃO FOI VENDIDO
    # ----------------------------------------

    if qr.status == "disponivel":

        # Você está logado
        if session.get("admin"):

            return redirect(
                url_for(
                    "ativar",
                    codigo=codigo
                )
            )

        # Outra pessoa escaneou
        return render_template(
            "indisponivel.html",
            mensagem="Este produto ainda não foi ativado.",
            codigo=qr.codigo
        )

    # ----------------------------------------
    # DESATIVADO
    # ----------------------------------------

    if qr.status == "desativado":

        return render_template(
            "indisponivel.html",
            mensagem="Este QR Code está temporariamente indisponível."
        )

    # ----------------------------------------
    # ATIVO
    # ----------------------------------------

    if qr.status == "ativo":

        qr.acessos += 1
        qr.ultimo_acesso = datetime.now()

        db.session.commit()

        # ========================================
        # PIX
        # ========================================

        if eh_pix(qr):

            return redirect(
                url_for(
                    "pagar_pix",
                    codigo=qr.codigo
                )
            )

        # ========================================
        # OUTROS TIPOS
        # ========================================

        if not qr.destino:
            abort(404)

        return redirect(
            qr.destino,
            code=302
        )


# ============================================================
# ATIVAR PEÇA
# ============================================================

@app.route(
    "/ativar/<codigo>",
    methods=["GET", "POST"]
)
@login_required
def ativar(codigo):

    qr = QRCode.query.filter_by(
        codigo=codigo
    ).first_or_404()

    if qr.status != "disponivel":

        return redirect(
            url_for(
                "editar",
                codigo=codigo
            )
        )

    if request.method == "POST":

        cliente = request.form.get(
            "cliente",
            ""
        ).strip()

        if not cliente:

            flash(
                "Informe o estabelecimento.",
                "erro"
            )

            return redirect(request.url)


        # ========================================
        # PIX
        # ========================================

        if qr.tipo.startswith("pix"):

            tipo_chave_pix = request.form.get(
                "tipo_chave_pix",
                ""
            ).strip()

            chave_pix = request.form.get(
                "chave_pix",
                ""
            ).strip()

            nome_pix = request.form.get(
                "nome_pix",
                ""
            ).strip()

            cidade_pix = request.form.get(
                "cidade_pix",
                ""
            ).strip()


            if (
                not tipo_chave_pix
                or not chave_pix
                or not nome_pix
                or not cidade_pix
            ):

                flash(
                    "Preencha todos os dados do Pix.",
                    "erro"
                )

                return redirect(request.url)


            # Normaliza a chave
            chave_pix = normalizar_chave_pix(
                chave_pix,
                tipo_chave_pix
            )


            # Salva dados Pix
            qr.cliente = cliente

            qr.tipo_chave_pix = tipo_chave_pix
            qr.chave_pix = chave_pix

            qr.nome_pix = nome_pix
            qr.cidade_pix = cidade_pix

            qr.destino = None


        # ========================================
        # INSTAGRAM / WHATSAPP / GOOGLE
        # ========================================

        else:

            destino = request.form.get(
                "destino",
                ""
            ).strip()

            if not destino:

                flash(
                    "Informe o link.",
                    "erro"
                )

                return redirect(request.url)

            if not destino.startswith(
                ("http://", "https://")
            ):

                destino = "https://" + destino


            qr.cliente = cliente
            qr.destino = destino


        # ========================================
        # FINALIZA ATIVAÇÃO
        # ========================================

        qr.status = "ativo"
        qr.ativado_em = datetime.now()

        db.session.commit()


        flash(
            "Peça ativada com sucesso!",
            "sucesso"
        )

        return redirect(
            url_for("dashboard")
        )


    return render_template(
        "ativar.html",
        qr=qr,
        arte=ARTES[qr.tipo]
    )


# ============================================================
# EDITAR CLIENTE / DESTINO
# ============================================================

@app.route(
    "/editar/<codigo>",
    methods=["GET", "POST"]
)
@login_required
def editar(codigo):

    qr = QRCode.query.filter_by(
        codigo=codigo
    ).first_or_404()

    if request.method == "POST":

        cliente = request.form.get(
            "cliente",
            ""
        ).strip()

        destino = request.form.get(
            "destino",
            ""
        ).strip()

        if destino and not destino.startswith(
            ("http://", "https://")
        ):

            destino = "https://" + destino

        qr.cliente = cliente
        qr.destino = destino

        db.session.commit()

        flash(
            "Dados atualizados.",
            "sucesso"
        )

        return redirect(
            url_for("dashboard")
        )

    return render_template(
        "editar.html",
        qr=qr,
        arte=ARTES[qr.tipo]
    )


# ============================================================
# DESATIVAR
# ============================================================

@app.route(
    "/desativar/<codigo>",
    methods=["POST"]
)
@login_required
def desativar(codigo):

    qr = QRCode.query.filter_by(
        codigo=codigo
    ).first_or_404()

    qr.status = "desativado"

    db.session.commit()

    flash(
        "QR Code desativado.",
        "sucesso"
    )

    return redirect(
        url_for("dashboard")
    )


# ============================================================
# REATIVAR
# ============================================================

@app.route(
    "/reativar/<codigo>",
    methods=["POST"]
)
@login_required
def reativar(codigo):

    qr = QRCode.query.filter_by(
        codigo=codigo
    ).first_or_404()

    if qr.destino:
        qr.status = "ativo"

    db.session.commit()

    return redirect(
        url_for("dashboard")
    )


# ============================================================
# INICIALIZAÇÃO
# ============================================================

with app.app_context():
    db.create_all()


if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=not IS_PRODUCTION
    )
