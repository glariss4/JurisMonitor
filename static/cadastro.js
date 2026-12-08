
// JM01 - Comunicação da tela com a API de cadastro.

const formulario = document.getElementById("formCadastro");
const mensagem = document.getElementById("mensagem");
const lista = document.getElementById("listaProcessos");
const btnSalvar = document.getElementById("btnSalvar");


// Exibe mensagens de sucesso ou erro na tela.
function exibirMensagem(texto, tipo) {
    mensagem.textContent = texto;
    mensagem.className = tipo;
}


// Formata o número CNJ apenas para apresentação.
function formatarCNJ(numero) {
    return numero.replace(
        /^(\d{7})(\d{2})(\d{4})(\d)(\d{2})(\d{4})$/,
        "$1-$2.$3.$4.$5.$6"
    );
}


// Busca os processos cadastrados através do GET.
async function listarProcessos() {

    try {
        const resposta = await fetch("/processos/");

        if (!resposta.ok) {
            throw new Error("Não foi possível consultar os processos.");
        }

        const processos = await resposta.json();

        lista.replaceChildren();

        // Informa quando não existem processos cadastrados.
        if (processos.length === 0) {
            const linha = lista.insertRow();
            const celula = linha.insertCell();

            celula.colSpan = 7;
            celula.textContent = "Nenhum processo cadastrado.";

            return;
        }

        // Adiciona cada processo retornado à tabela.
        
// Adiciona cada processo retornado à tabela.
processos.forEach(processo => {

    const linha = lista.insertRow();

    // Informações que não poderão ser alteradas.
    const campos = [
        processo.id,
        formatarCNJ(processo.numero_cnj),
        processo.tribunal,
        processo.instancia + "ª instância"
    ];

    campos.forEach(valor => {
        linha.insertCell().textContent = valor;
    });

    // Campo para alteração da prioridade.
    const prioridade = criarSelecao({
        ALTA: "Alta",
        NORMAL: "Normal",
        BAIXA: "Baixa"
    }, processo.prioridade);

    linha.insertCell().appendChild(prioridade);

    // Campo para ativar ou interromper o acompanhamento.
    const ativo = criarSelecao({
        true: "Sim",
        false: "Não"
    }, String(Boolean(processo.ativo)));

    linha.insertCell().appendChild(ativo);

    // Botão responsável por salvar as alterações.
    const botao = document.createElement("button");
    botao.textContent = "Salvar";

    botao.addEventListener("click", async () => {

        botao.disabled = true;

        try {
            await alterarProcesso(
                processo.id,
                prioridade.value,
                ativo.value === "true"
            );
        } finally {
            botao.disabled = false;
        }
    });

    linha.insertCell().appendChild(botao);
});


    } catch (erro) {
        exibirMensagem(erro.message, "erro");
    }
}


// Envia os dados do formulário para o POST da API.
formulario.addEventListener("submit", async function (evento) {

    // Impede que o navegador recarregue a página.
    evento.preventDefault();

    const dados = {
        numero_cnj: document.getElementById("numero_cnj").value,
        tribunal: document.getElementById("tribunal").value,
        instancia: Number(document.getElementById("instancia").value),
        prioridade: document.getElementById("prioridade").value,
        ativo: document.getElementById("ativo").value === "true"
    };

    // Impede novos cliques durante a gravação.
    btnSalvar.disabled = true;

    try {
        const resposta = await fetch("/processos/", {
            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify(dados)
        });

        const resultado = await resposta.json();

        // Apresenta as mensagens de validação retornadas pelo Python.
        if (!resposta.ok) {

            const texto = typeof resultado.detail === "string"
                ? resultado.detail
                : "Verifique os dados informados.";

            exibirMensagem(texto, "erro");
            return;
        }

        // Limpa o formulário e atualiza a tabela após salvar.
        formulario.reset();
        exibirMensagem(resultado.mensagem, "sucesso");

        await listarProcessos();

    } catch (erro) {
        exibirMensagem("Não foi possível conectar ao sistema.", "erro");

    } finally {
        btnSalvar.disabled = false;
    }
});


// Carrega os registros ao abrir a página.
listarProcessos();


// Cria um campo de seleção com as opções disponíveis.
function criarSelecao(opcoes, valorAtual) {

    const select = document.createElement("select");

    for (const [valor, descricao] of Object.entries(opcoes)) {

        const opcao = document.createElement("option");

        opcao.value = valor;
        opcao.textContent = descricao;

        select.appendChild(opcao);
    }

    // Mantém selecionado o valor armazenado no banco.
    select.value = valorAtual;

    return select;
}


// Envia as alterações do processo para a API.
async function alterarProcesso(id, prioridade, ativo) {

    try {
        const resposta = await fetch(`/processos/${id}`, {
            method: "PATCH",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                prioridade: prioridade,
                ativo: ativo
            })
        });

        const resultado = await resposta.json();

        // Apresenta possíveis erros retornados pelo Python.
        if (!resposta.ok) {
            exibirMensagem(
                typeof resultado.detail === "string"
                    ? resultado.detail
                    : "Não foi possível alterar o processo.",
                "erro"
            );

            return;
        }

        exibirMensagem(resultado.mensagem, "sucesso");

        // Atualiza a tabela com os dados gravados.
        await listarProcessos();

    } catch (erro) {
        exibirMensagem(
            "Não foi possível conectar ao sistema.",
            "erro"
        );
    }
}
