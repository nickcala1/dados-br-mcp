# Regras do projeto dados-br-mcp

## O que é
Servidor MCP em Python que expõe dados oficiais do Banco Central e do IBGE como ferramentas para IA.

## Estrutura
- `src/dados_br_mcp/bcb.py`: acesso às APIs (SGS, PTAX, Focus). Sem nada de MCP aqui.
- `src/dados_br_mcp/ibge.py`: acesso à API do IBGE.
- `src/dados_br_mcp/server.py`: ferramentas MCP e os modos local (stdio) e online (`--http`).
- `instalar.bat` / `instalar.py`: instalação no app do Claude para Windows.
- `tests/`: testes com respostas simuladas; nunca dependem de internet.

## Comandos
- Instalar: `pip install -e ".[dev]"`
- Testar: `pytest`
- Testar com internet: `python testar_ao_vivo.py`

## Regras
- Textos, nomes de funções e mensagens de erro em português.
- Toda ferramenta nova precisa de teste e de docstring explicando cada parâmetro (a IA lê a docstring).
- Erros esperados levantam `ErroDados` com mensagem que o usuário entenda.
- Datas sempre em AAAA-MM-DD nas respostas.
- Nunca inventar dados: se a API falhar, devolver erro, nunca um valor padrão.
- Antes de dar uma tarefa por pronta, rodar `pytest` e mostrar o resultado.
