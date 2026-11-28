# Plaquinhas NFC Pix

Aplicação web para produzir e administrar plaquinhas com QR Code e NFC. Cada peça recebe um código permanente: ao ler o QR Code ou aproximar o celular da etiqueta NFC programada com o mesmo endereço, a aplicação encaminha a pessoa para o link cadastrado ou abre uma página para gerar um Pix Copia e Cola.

## O que o sistema faz

- Gera códigos únicos para os modelos Instagram, WhatsApp, Google Avaliações e Pix, nas versões clara e escura.
- Cria o QR Code e o compõe sobre a arte de impressão correspondente.
- Permite baixar as artes da última produção em um arquivo ZIP.
- Mantém um painel com peças, status e contagem de acessos.
- Permite ativar, editar, desativar e encaminhar peças para seus destinos.
- Gera payload Pix Copia e Cola com valor informado pelo pagador.

O sistema não confirma pagamentos nem se conecta a uma instituição financeira. Depois de copiar o código, o cliente deve conferir os dados e concluir o pagamento no aplicativo do próprio banco.

## Requisitos

- Python 3.10 ou superior.
- Windows, macOS ou Linux.
- Em produção, um servidor WSGI (o projeto inclui Waitress).

## Instalação e execução local

No PowerShell, dentro da pasta do projeto:

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
```

Se o PowerShell bloquear a ativação do ambiente virtual, abra um terminal autorizado para executar scripts ou use o ambiente virtual sem ativá-lo:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe app.py
```

A aplicação fica disponível em `http://127.0.0.1:5000`. Acesse `/login` para entrar no painel administrativo. Ao iniciar, o Flask cria o banco SQLite em `instance/qrcodes.db` se ele ainda não existir.

## Publicação em produção

Configure as variáveis de ambiente no serviço de hospedagem. Não use os valores de exemplo:

```dotenv
APP_ENV=production
SECRET_KEY=gere-uma-chave-aleatoria-com-pelo-menos-32-caracteres
ADMIN_USER=seu-usuario
ADMIN_PASSWORD=uma-senha-forte
BASE_URL=https://seu-dominio.com
PORT=8000
```

Em produção, a aplicação se recusa a iniciar se `SECRET_KEY` estiver ausente ou tiver menos de 32 caracteres, ou se as credenciais administrativas estiverem vazias ou ainda forem `admin`. O cookie de sessão passa a exigir HTTPS. `PORT` é usado ao iniciar diretamente com `python app.py`; com Waitress, informe a porta no comando do serviço.

Instale as dependências e inicie o servidor WSGI com:

```bash
python -m pip install -r requirements.txt
waitress-serve --listen=0.0.0.0:8000 app:app
```

Configure o proxy ou serviço de hospedagem para encaminhar o tráfego HTTPS ao servidor e mantenha os arquivos persistentes entre reinicializações. O banco padrão é SQLite em `instance/qrcodes.db`; para outro banco, configure `DATABASE_URL` com uma URL compatível com SQLAlchemy e instale o driver correspondente. As imagens geradas ficam em `static/qrcodes/` e `static/impressoes/`. O banco e essas imagens precisam de armazenamento persistente e cópia de segurança. O projeto não inclui migrações de esquema; faça backup antes de atualizar a estrutura do banco.

## Configuração

Crie ou ajuste o arquivo `.env` na raiz do projeto:

```dotenv
SECRET_KEY=gere-um-valor-longo-e-aleatorio
ADMIN_USER=seu-usuario
ADMIN_PASSWORD=uma-senha-forte
BASE_URL=http://127.0.0.1:5000
# Opcional: padrão SQLite em instance/qrcodes.db
# DATABASE_URL=sqlite:///qrcodes.db
# APP_ENV=development
# PORT=5000
```

- `SECRET_KEY`: protege a sessão de login. Use um valor aleatório e mantenha-o privado; em produção, deve ter pelo menos 32 caracteres.
- `ADMIN_USER` e `ADMIN_PASSWORD`: credenciais do painel. Se não forem configuradas, o código usa `admin` e `admin`.
- `BASE_URL`: endereço público da aplicação, sem barra final. O endereço entra nos QR Codes durante a produção. Em uso real, configure o domínio HTTPS antes de gerar as peças.
- `APP_ENV`: use `production` para validações e cookies seguros de produção; o padrão é `development`.
- `PORT`: porta para execução direta com `python app.py` (padrão `5000`).
- `DATABASE_URL`: URL do banco aceita pelo SQLAlchemy (padrão SQLite local).

O `.env` está no `.gitignore`; não publique nele credenciais nem outros segredos. Se o endereço público mudar, os QR Codes já impressos continuarão apontando para o endereço antigo.

## Como usar

1. Entre no painel e abra **Produzir**.
2. Escolha o modelo e a quantidade (de 1 a 100), gere as peças e baixe o ZIP com as artes.
3. Imprima as artes e grave em cada etiqueta NFC o mesmo endereço codificado no QR: `https://seu-dominio/q/CODIGO`.
4. No painel, abra **Ativar** para a peça correspondente. Cadastre o estabelecimento e, conforme o modelo, o link de destino ou os dados Pix.
5. Depois de ativada, cada leitura é contada. O painel permite gerenciar ou desativar a peça.

Para modelos de Instagram, WhatsApp e Google, informe o link completo de destino. Para Pix, escolha o tipo de chave, informe a chave, o nome do recebedor e a cidade. O pagador informa o valor na página pública.

## Endereços principais

| Endereço | Acesso | Função |
| --- | --- | --- |
| `/login` | Público | Entrada do painel |
| `/` | Administrador | Painel e estoque |
| `/produzir` | Administrador | Gerar peças e baixar a última produção |
| `/q/<codigo>` | Público | Resolver a leitura do QR/NFC |
| `/pix/<codigo>` | Público | Informar valor e gerar Pix Copia e Cola |
| `/ativar/<codigo>` | Administrador | Associar uma peça disponível a um comércio |
| `/editar/<codigo>` | Administrador | Gerenciar dados da peça |

## Estrutura do projeto

- `app.py`: rotas, autenticação, geração das imagens, redirecionamentos e geração do Pix.
- `models.py` e `database.py`: modelo de dados e integração com SQLite.
- `templates/`: páginas HTML renderizadas pelo Flask.
- `static/css/style.css`: estilos da área administrativa.
- `artes/`: modelos gráficos usados para compor as peças.
- `static/qrcodes/` e `static/impressoes/`: imagens geradas durante a produção.
- `instance/qrcodes.db`: banco de dados local criado pelo Flask.

## Segurança e operação

- Troque as credenciais padrão e defina uma `SECRET_KEY` privada antes de disponibilizar o sistema.
- Para publicar, use Waitress ou outro servidor WSGI. Com `APP_ENV=production`, `python app.py` não ativa o modo de depuração; ainda assim, prefira o comando WSGI documentado acima.
- Use HTTPS no domínio público e configure `BASE_URL` para esse domínio antes de gerar os QR Codes.
- Faça cópias de segurança do banco e das artes de impressão. As pastas de arquivos gerados e `instance/` são ignoradas pelo Git.
- A tela de gerenciamento atual não oferece edição específica dos dados Pix; peças Pix desativadas também não são reativadas pelo fluxo atual do painel.

## Dependências

As dependências e versões estão listadas em [`requirements.txt`](requirements.txt). Instale-as com `pip install -r requirements.txt`.
