# JurisMonitor

Plataforma de Monitoramento Processual

## Objetivo

O JurisMonitor foi desenvolvido para facilitar o acompanhamento de processos judiciais de Santa Catarina (TJSC) e do Paraná (TJPR), reunindo as informações em um único lugar.

A proposta é reduzir o trabalho manual das equipes, facilitar a identificação de novidades e manter um histórico das informações recebidas.

## O que é possível fazer?

- **Cadastro de processos:** informar quais processos deseja acompanhar e definir suas prioridades.
- **Consulta de processos:** visualizar a situação, a unidade judicial e as movimentações disponíveis.
- **Identificação de novidades:** destacar informações que merecem atenção, como intimações, decisões e acordos.
- **Histórico:** acompanhar o que mudou, quando foi identificado e de onde veio a informação.
- **Controle das consultas:** verificar quais consultas foram concluídas e quais apresentaram problemas.
- **Correção de informações:** revisar dados já recebidos sem precisar consultar novamente o tribunal.

## Como funciona?

```mermaid
flowchart TD
    A[EPROC de Santa Catarina e Paraná] -->|Importação manual| C[Conferência das informações]
    B[Exemplos de demonstração] -->|Consulta automática| C
    C --> D[Armazenamento das informações e do histórico]
    D --> E[Consulta pelo usuário]
```

As informações são conferidas antes de serem salvas. Registros repetidos não são incluídos novamente e, caso ocorra uma falha, as informações válidas anteriores são preservadas.

Na demonstração, as consultas são realizadas conforme a prioridade do processo: alta a cada hora, normal a cada 24 horas e baixa a cada sete dias. Essas frequências e as regras de relevância são propostas que precisam ser validadas pelas equipes usuárias. Uma movimentação relevante não significa, necessariamente, que exista um prazo em aberto.

## Como acessar?

Com o Docker instalado e aberto, execute os comandos abaixo na pasta do projeto:

```bash
docker compose up --build -d
docker compose exec web python -m app.demo
```

Depois, acesse [JurisMonitor](http://localhost:8000) pelo navegador. O sistema inicia em modo de demonstração, com exemplos fictícios cadastrados pelo segundo comando.

Para encerrar: `docker compose down`.

## Considerações gerais

Foram importadas e conferidas amostras de dez movimentações reais de cada tribunal. Também foram realizados testes de repetição, correção de informações e funcionamento do sistema, com 20 testes automatizados aprovados no Windows e no Docker.

Nesta versão, as informações reais são obtidas por consulta pública e importadas manualmente. A consulta automática aos tribunais ainda não foi concluída, devido às verificações de segurança dos portais e às falhas encontradas nas tentativas de acesso ao DataJud.

A demonstração utiliza informações fictícias, separadas dos dados reais. Nenhum arquivo com dados de processos reais acompanha este repositório. O sistema não substitui os canais oficiais de consulta e intimação.

---

Desenvolvido por [glariss4](https://github.com/glariss4) | [LinkedIn](https://www.linkedin.com/in/glariss4/)
