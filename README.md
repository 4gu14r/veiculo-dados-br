# Veículo Dados BR

API REST pública para consulta de dados técnicos de veículos comercializados no Brasil.

[![CI](https://github.com/4gu14r/veiculo-dados-br/actions/workflows/ci.yml/badge.svg)](https://github.com/4gu14r/veiculo-dados-br/actions/workflows/ci.yml)

## Sobre

O projeto organiza informações de marcas, modelos, anos, versões e fichas técnicas em uma API
FastAPI com banco PostgreSQL. A fonte de coleta atualmente implementada é o
[FichaCompleta](https://www.fichacompleta.com.br/).

O projeto **não possui integração implementada com a tabela FIPE** e não é uma API oficial de
fabricantes, órgãos públicos ou da própria fonte de coleta.

Os dados são informativos, podem conter lacunas e devem ser conferidos na fonte original
quando a precisão for importante.

## Funcionalidades

- Consulta de marcas, modelos, anos, versões e fichas técnicas.
- Filtros por texto, marca, ano e modelo.
- Paginação por página e limite com metadados HTTP.
- Scraper incremental com validação da estrutura HTML.
- Atualização controlada de fichas já cadastradas.
- Histórico de alterações efetivas de especificações.
- Metadados de fonte e data da última verificação bem-sucedida.
- Controle de erros de coleta e resumo de cada execução no GitHub Actions.

## Stack

| Camada | Tecnologia |
|---|---|
| API | FastAPI + Uvicorn |
| ORM | SQLAlchemy 2.0 |
| Migrations | Alembic |
| Banco | PostgreSQL 16 |
| Scraping | httpx + BeautifulSoup4 + lxml |
| Containers | Docker + Docker Compose |
| CI e agendamento | GitHub Actions |
| Deploy | Render |

## Executar localmente

### Pré-requisitos

- Docker
- Docker Compose

### Configurar

~~~bash
git clone https://github.com/4gu14r/veiculo-dados-br.git
cd veiculo-dados-br
cp .env.example .env
~~~

Edite o arquivo .env e defina uma senha local para o PostgreSQL.

### Iniciar

~~~bash
docker compose up --build
~~~

A API ficará disponível em http://localhost:8000.

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- OpenAPI gerado pela aplicação: http://localhost:8000/openapi.json
- Health check: http://localhost:8000/health

O OpenAPI é gerado diretamente pelas rotas registradas na aplicação. Use o endpoint
/openapi.json do ambiente que estiver consumindo; não mantenha uma cópia estática
desatualizada como contrato alternativo.

### Importar o banco SQLite legado

A importação é necessária somente para quem possui o arquivo legado veiculos.db.

~~~bash
cp /caminho/para/veiculos.db scripts/veiculos.db
docker compose exec api python scripts/seed_from_sqlite.py /app/scripts/veiculos.db
~~~

O script foi projetado para poder ser reexecutado sem duplicar registros. Faça backup
do banco PostgreSQL antes de executar uma importação em ambiente com dados importantes.

## Endpoints

| Método | Endpoint | Descrição |
|---|---|---|
| GET | /health | Verifica a API e a conexão com o banco |
| GET | /api/v1/marcas | Lista marcas; filtro q |
| GET | /api/v1/marcas/{marca_id} | Detalhe de uma marca |
| GET | /api/v1/marcas/{marca_id}/modelos | Modelos da marca; filtro q |
| GET | /api/v1/modelos | Lista modelos; filtros q e marca_id |
| GET | /api/v1/modelos/{modelo_id} | Detalhe de um modelo |
| GET | /api/v1/modelos/{modelo_id}/anos | Anos disponíveis para um modelo |
| GET | /api/v1/anos/{ano_id} | Detalhe de um ano |
| GET | /api/v1/anos/{ano_id}/versoes | Versões de um ano/modelo |
| GET | /api/v1/versoes | Lista versões; filtros ano e modelo_id |
| GET | /api/v1/versoes/{versao_id} | Ficha técnica completa e proveniência |
| GET | /api/v1/versoes/{versao_id}/historico | Histórico das alterações técnicas |

### Exemplos

~~~http
GET /api/v1/marcas?q=volks
GET /api/v1/modelos?marca_id=1&pagina=1&limite=50
GET /api/v1/versoes?ano=2022&modelo_id=10
GET /api/v1/versoes/123
GET /api/v1/versoes/123/historico
~~~

### Paginação sem quebra do contrato v1

As listagens continuam retornando arrays JSON para preservar consumidores existentes.
Os metadados de paginação são enviados nos headers:

| Header | Significado |
|---|---|
| X-Total-Count | Total de registros após os filtros |
| X-Page | Página atual |
| X-Page-Limit | Quantidade máxima por página |
| X-Total-Pages | Total de páginas |

Parâmetros aceitos: pagina >= 1 e 1 <= limite <= 200.

## Atualização dos dados

A automação semanal está em .github/workflows/scrape.yml e também pode ser executada
manualmente pelo GitHub Actions.

Por padrão:
- fichas antigas são consideradas elegíveis para nova verificação após 90 dias;
- no máximo 250 fichas existentes são reconsultadas em uma execução;
- registros ainda não verificados ou sem ficha técnica são priorizados;
- valores existentes não são apagados quando uma coleta posterior não encontra o campo;
- falhas de parsing são registradas e fazem a execução terminar com status de falha;
- a automação publica contadores de inserções, atualizações, itens inalterados e falhas.

Esses limites reduzem requisições repetidas à fonte. Podem ser configurados pelas variáveis
DETAIL_REFRESH_DAYS, MAX_EXISTING_REFRESH_PER_RUN e SCRAPER_REQUEST_DELAY.

A data ultima_verificacao_em representa a última consulta bem-sucedida à fonte, não uma
confirmação oficial do fabricante.

## Configuração

Variáveis principais:

| Variável | Padrão | Descrição |
|---|---|---|
| DATABASE_URL | obrigatória | String de conexão SQLAlchemy |
| ENVIRONMENT | production | Ambiente de execução |
| CORS_ORIGINS | ["*"] | Origens permitidas |
| RATE_LIMIT_DEFAULT | 120/minute | Limite por IP para endpoints da API |
| DETAIL_REFRESH_DAYS | 90 | Idade mínima para revisar uma ficha |
| MAX_EXISTING_REFRESH_PER_RUN | 250 | Limite de fichas antigas por execução |
| SCRAPER_REQUEST_DELAY | 1.5 | Intervalo em segundos entre requisições |

O rate limit usa armazenamento em memória por padrão. Em implantação com múltiplas instâncias,
cada instância mantém seu próprio contador; configure um backend compartilhado antes de
depender de um limite global entre instâncias.

## Desenvolvimento e testes

~~~bash
ruff check .
pytest tests/ -v
alembic upgrade head
~~~

O CI executa lint e testes rápidos com SQLite, além de aplicar as migrations em um serviço
PostgreSQL descartável. Nenhum teste deve depender do banco ou das credenciais de produção.

## Fontes e licença dos dados

A licença MIT se refere ao código deste repositório. Ela não concede automaticamente direitos
sobre os dados de terceiros. Consulte docs/DATA_SOURCES.md para proveniência, limitações e
o estado da verificação das condições de uso da fonte.

## Deploy

O arquivo render.yaml contém a configuração base do serviço. Configure DATABASE_URL
no ambiente de produção com uma instância PostgreSQL gerenciada e mantenha as origens CORS
adequadas ao consumidor da API.

## Licença

MIT para o código-fonte. Os dados coletados permanecem sujeitos às condições e aos direitos
da respectiva fonte de origem.
