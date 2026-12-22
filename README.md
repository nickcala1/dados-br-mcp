# dados-br-mcp

Servidor [MCP](https://modelcontextprotocol.io/) que dá ao Claude (e a qualquer assistente compatível) acesso direto a **dados econômicos oficiais do Brasil**, direto do Banco Central e do IBGE. A IA consulta a fonte em vez de chutar números.

> "Compare a Selic com o IPCA nos últimos 12 meses e me diga se o juro real subiu."
> O Claude chama as ferramentas abaixo, busca os dados oficiais e responde citando a fonte.

<!-- TODO: GIF do Claude usando o servidor -->

## Ferramentas

| Ferramenta | O que faz | Fonte |
| --- | --- | --- |
| `juro_real` | Selic atual descontada do IPCA de 12 meses | SGS |
| `serie_historica` | Valores de uma série num período, com máximo, mínimo, média e variação | SGS |
| `cotacao_moeda` | Cotação PTAX de fechamento de USD, EUR, GBP e outras | PTAX |
| `expectativas_mercado` | Projeções para IPCA, Selic, PIB, câmbio e IGP-M | Boletim Focus |
| `indicador_ibge` | Desemprego, PIB e população | IBGE |
| `listar_series` | Séries com apelido (selic, ipca, ipca_12m, cdi, dolar, euro, igpm) | SGS |

## Usar

### No PC (app do Claude para Windows)

Dê dois cliques em `instalar.bat`, saia do app do Claude pelo ícone perto do relógio e abra de novo.

### Online (claude.ai, celular e qualquer conversa)

1. Publique este repositório na [Render](https://render.com): **New > Blueprint** e escolha o repositório. O `render.yaml` já traz a configuração.
2. No Claude, adicione um conector personalizado com o endereço `https://SEU-ENDERECO.onrender.com/mcp`.

O servidor online não pede senha: só lê dados públicos e não guarda nada de quem usa.

## Desenvolvimento

```bash
pip install -e ".[dev]"
pytest                    # testes sem internet, com respostas simuladas
python testar_ao_vivo.py  # chama as fontes de verdade
dados-br-mcp --http       # sobe a versão online em http://localhost:8000/mcp
```

## Decisões de projeto

- **Um código, dois modos:** local por stdio e online por HTTP. As ferramentas são as mesmas.
- **Sem sessão no modo online:** reiniciar a hospedagem não derruba ninguém.
- **Contas feitas no código:** resumo e juro real saem prontos, para a IA não calcular de cabeça.
- **Erros claros, em português:** a IA recebe uma mensagem que pode repassar.
- **Cache de 15 minutos:** evita chamar as APIs repetidas vezes.

## Como construí com IA

Construído com o Claude, dirigido por mim. O `CLAUDE.md` traz as regras que dei à IA.
<!-- TODO: decisões que tomei, o que a IA errou e como corrigi -->

## Próximos passos

- [ ] GIF de demonstração
- [ ] Publicar no PyPI

## Licença

MIT. Dados públicos do Banco Central do Brasil e do IBGE.
