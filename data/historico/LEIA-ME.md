# Histórico de 09/2023 a 12/2024

O catálogo do site do IF.data (fonte atual da extração) começa em 03/2025. As datas-base
anteriores do painel vêm daqui: o que a API Olinda (OData) do IF.data entregou em
novembro de 2026, quando ainda funcionava.

Para manter o repositório leve, os arquivos guardam só o necessário para o painel:

- `cadastro/`: as linhas das instituições de pagamento e dos conglomerados prudenciais
  a que elas pertencem;
- `valores/<relatorio>/`: os relatórios Resumo, DRE e Capital desses conglomerados.

O formato é o mesmo da API (colunas `CodInst`, `Conta`, `NomeColuna`, `Saldo` etc.).
`src/extract_ifdata.py` copia estes arquivos para `data/raw/` antes de baixar o resto do site.
Os relatórios de Ativo e Passivo não fazem parte do histórico, por isso o saldo de contas pré-pagas
começa em 03/2025.
