from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from app.database import criar_tabelas, BASE_DIR, MODO
from app.cadastro import router as cadastro_router
from app.consultas import router as consultas_router


# Inicializa o banco sem excluir os registros existentes.
@asynccontextmanager
async def lifespan(app: FastAPI):
    criar_tabelas()
    yield


app = FastAPI(title='JurisMonitor', description='Plataforma de Monitoramento Processual',
              version='1.0.0', lifespan=lifespan)
app.mount('/static', StaticFiles(directory=BASE_DIR / 'static'), name='static')
app.include_router(cadastro_router)
app.include_router(consultas_router)


# Mantém o cadastro já desenvolvido como página inicial.
@app.get('/', include_in_schema=False)
def inicio():
    return exibir_tela('cadastro.html')


# Abre a tela com os programas JM04 e JM05.
@app.get('/consultas', include_in_schema=False)
def consultas():
    return exibir_tela('monitoramento.html')


# Identifica o ambiente sem substituir o HTML personalizado pela autora.
def exibir_tela(arquivo):
    html = (BASE_DIR / 'templates' / arquivo).read_text(encoding='utf-8-sig')
    aviso = ('Modo DataJud — dados públicos do CNJ, não consulta direta ao EPROC. '
             'A atualização na fonte pode ter atraso. Horários exibidos em Brasília; API em UTC.'
             if MODO == 'DATAJUD' else
             'Modo demonstração — informações fictícias. Nenhuma consulta real aos tribunais. Horários de coleta exibidos em Brasília; API em UTC.')
    if MODO == 'EPROC_MANUAL':
        aviso = ('Modo EPROC manual — dados públicos importados de uma página consultada por uma pessoa. '
                 'Amostra parcial; sem atualização automática. Horários dos eventos conforme o tribunal; importações exibidas em Brasília. API: registros de importação em UTC.')
    original = 'Modo demonstração — informações fictícias. Nenhuma consulta real aos tribunais. Horários de coleta em UTC.'
    if original in html:
        html = html.replace(original, aviso)
    else:
        html = html.replace('<main>', '<main><p class="aviso" style="padding:12px;background:#e5eae8">' + aviso + '</p>', 1)
    html = html.replace('src="/static/monitoramento.js"', 'src="/static/monitoramento.js?v=2"')
    return HTMLResponse(html)
