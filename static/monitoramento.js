// JM04 e JM05: consulta os dados já armazenados, sem acessar os tribunais.
const el = id => document.getElementById(id);
const rotulos = {CONCLUIDA:'Concluída', PARCIAL:'Parcial', ERRO:'Falha', EM_EXECUCAO:'Em execução', SUCESSO:'Sucesso', PENDENTE:'Pendente', ALTA:'Alta', NORMAL:'Normal', BAIXA:'Baixa'};
const rotulo = valor => rotulos[valor] || valor || '—';
const cnj = numero => numero.replace(/^(\d{7})(\d{2})(\d{4})(\d)(\d{2})(\d{4})$/, '$1-$2.$3.$4.$5.$6');


// Horários de execução são gravados em UTC e exibidos no horário de Brasília.
const formatoBrasilia = new Intl.DateTimeFormat('pt-BR', {
    timeZone: 'America/Sao_Paulo', day: '2-digit', month: '2-digit',
    year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23'
});

function horarioBrasilia(valor) {
    if (!valor) return '—';
    // O SQLite grava horários sem indicar o fuso; neste sistema são UTC.
    const iso = valor.replace(' ', 'T');
    const data = new Date(/(?:Z|[+-]\d{2}:\d{2})$/i.test(iso) ? iso : iso + 'Z');
    if (Number.isNaN(data.getTime())) return valor;
    const partes = Object.fromEntries(formatoBrasilia.formatToParts(data).map(p => [p.type, p.value]));
    return `${partes.day}/${partes.month}/${partes.year} ${partes.hour}:${partes.minute}:${partes.second}`;
}

function horarioEvento(valor, origem) {
    if (!valor) return '—';
    // O EPROC manual mantém a hora exibida pelo tribunal. DataJud usa UTC.
    if ((origem || '').startsWith('DATAJUD:')) return horarioBrasilia(valor);
    const partes = valor.match(/^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}:\d{2}:\d{2}))?$/);
    if (!partes) return valor;
    return `${partes[3]}/${partes[2]}/${partes[1]}${partes[4] ? ' ' + partes[4] : ''}`;
}

async function buscar(caminho) {
    const resposta = await fetch('/monitoramento' + caminho);
    if (!resposta.ok) throw new Error('Não foi possível consultar as informações.');
    return resposta.json();
}

// Monta a tabela usando textContent, para não interpretar os dados como HTML.
function preencher(id, registros, colunas, acao) {
    const corpo = el(id);
    corpo.replaceChildren();
    if (!registros.length) {
        const celula = corpo.insertRow().insertCell();
        celula.colSpan = colunas.length + (acao ? 1 : 0);
        celula.textContent = 'Nenhum registro encontrado.';
        return;
    }
    for (const registro of registros) {
        const linha = corpo.insertRow();
        for (const coluna of colunas) {
            const valor = coluna(registro);
            linha.insertCell().textContent = valor ?? '—';
        }
        if (acao) {
            const botao = document.createElement('button');
            botao.textContent = 'Detalhes';
            botao.onclick = () => acao(registro.id);
            linha.insertCell().appendChild(botao);
        }
    }
}

function filtros(id) {
    const params = new URLSearchParams(new FormData(el(id)));
    for (const [chave, valor] of [...params]) if (!valor.trim()) params.delete(chave);
    return params;
}

async function listarProcessos() {
    el('erroProcessos').textContent = '';
    el('detalheProcesso').hidden = true;
    try {
        const dados = await buscar('/processos?' + filtros('filtros'));
        preencher('processos', dados, [p=>cnj(p.numero_cnj),p=>p.tribunal,p=>p.instancia+'ª',p=>p.ultima_movimentacao,p=>horarioBrasilia(p.ultima_consulta_sucesso),p=>p.atualizacao,p=>rotulo(p.ultimo_resultado)], detalharProcesso);
    } catch (erro) {
        el('processos').replaceChildren();
        el('erroProcessos').textContent = erro.message;
    }
}

async function detalharProcesso(id) {
    el('erroProcessos').textContent = '';
    el('detalheProcesso').hidden = true;
    try {
        const dados = await buscar('/processos/' + id);
        const p = dados.processo;
        el('identificacao').textContent = `${cnj(p.numero_cnj)} | ${p.tribunal} | ${p.instancia}ª instância`;
        el('dadosProcesso').textContent = `Classe: ${p.classe ?? 'Não informada'} | Unidade: ${p.vara ?? 'Não informada'} | Situação: ${p.situacao ?? 'Não informada'}`;
        preencher('movimentos', dados.movimentacoes, [m=>horarioEvento(m.data_evento,m.origem),m=>m.descricao,m=>rotulo(m.relevancia),m=>horarioBrasilia(m.identificado_em),m=>m.origem]);
        const campos = {classe:'Classe', vara:'Unidade judicial', situacao:'Situação'};
        preencher('alteracoes', dados.alteracoes, [h=>campos[h.campo] || h.campo,h=>h.valor_anterior,h=>h.valor_novo,h=>horarioBrasilia(h.identificado_em),h=>h.origem]);
        el('detalheProcesso').hidden = false;
        el('detalheProcesso').scrollIntoView({block:'start'});
    } catch (erro) { el('erroProcessos').textContent = erro.message; }
}

async function listarExecucoes() {
    el('erroExecucoes').textContent = '';
    el('detalheExecucao').hidden = true;
    try {
        const dados = await buscar('/execucoes?' + filtros('filtroExecucoes'));
        preencher('listaExecucoes', dados, [e=>e.id,e=>e.tribunal,e=>horarioBrasilia(e.inicio),e=>horarioBrasilia(e.fim),e=>e.sucessos,e=>e.falhas,e=>e.novidades,e=>rotulo(e.situacao)], detalharExecucao);
    } catch (erro) {
        el('listaExecucoes').replaceChildren();
        el('erroExecucoes').textContent = erro.message;
    }
}

async function detalharExecucao(id) {
    el('erroExecucoes').textContent = '';
    el('detalheExecucao').hidden = true;
    try {
        const dados = await buscar('/execucoes/' + id);
        el('tituloExecucao').textContent = `Detalhes da execução ${id} — ${dados.execucao.tribunal}`;
        preencher('coletas', dados.coletas, [c=>cnj(c.numero_cnj),c=>c.instancia+'ª',c=>c.origem,c=>horarioBrasilia(c.coletado_em),c=>rotulo(c.resultado),c=>c.erro]);
        preencher('inconsistencias', dados.inconsistencias, [i=>i.coleta_id,i=>i.motivo,i=>horarioBrasilia(i.registrado_em)]);
        el('detalheExecucao').hidden = false;
        el('detalheExecucao').scrollIntoView({block:'start'});
    } catch (erro) { el('erroExecucoes').textContent = erro.message; }
}

el('filtros').addEventListener('submit', evento => { evento.preventDefault(); listarProcessos(); });
el('filtroExecucoes').addEventListener('submit', evento => { evento.preventDefault(); listarExecucoes(); });
listarProcessos();
listarExecucoes();
