"""Servidor MCP de dados públicos do Brasil.

Dá ao Claude (ou a qualquer assistente compatível com MCP) ferramentas
para consultar dados oficiais do Banco Central, sem inventar números.

Dois modos:
    dados-br-mcp          local: o app do Claude no PC inicia o programa (stdio)
    dados-br-mcp --http   online: vira um endereço na internet, em /mcp
"""

from __future__ import annotations

import os
import sys

from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse

from dados_br_mcp import __version__, bcb, ibge

servidor = MCPServer(
    name="dados-br",
    title="Dados públicos do Brasil",
    version=__version__,
    instructions=(
        "Ferramentas com dados oficiais do Banco Central e do IBGE. "
        "Use-as sempre que precisar de números de juros, inflação, câmbio "
        "PIB, desemprego, população ou expectativas do mercado, e cite a fonte devolvida. "
        "Datas no formato AAAA-MM-DD."
    ),
)


@servidor.tool()
def listar_series() -> dict:
    """Lista as séries econômicas com apelido (selic, ipca, cdi, dolar...) e seus códigos no SGS."""
    return {"series": [{"apelido": apelido, **info} for apelido, info in bcb.SERIES_CONHECIDAS.items()]}


@servidor.tool()
def serie_historica(serie: str, data_inicial: str = "", data_final: str = "", mensal: bool = False) -> dict:
    """Valores históricos de uma série do Banco Central (SGS), com resumo estatístico.

    serie: apelido ('selic', 'ipca', 'ipca_12m', 'cdi', 'dolar', 'euro', 'igpm', 'selic_diaria') ou código numérico do SGS.
    data_inicial / data_final: AAAA-MM-DD. Padrão: últimos 365 dias até hoje. Máximo de 10 anos.
    mensal: true traz só o último valor de cada mês. Prefira em séries diárias (selic, dolar, cdi) com período longo.
    """
    info = bcb.resolver_serie(serie)
    fim = bcb.ler_data(data_final, bcb.hoje())
    inicio = bcb.ler_data(data_inicial, fim - bcb.timedelta(days=365))
    pontos = bcb.buscar_serie_sgs(info["codigo"], inicio, fim)
    if mensal:
        pontos = bcb.ultimo_por_mes(pontos)
    return {
        "serie": info,
        "periodo": {"inicio": inicio.isoformat(), "fim": fim.isoformat()},
        "resumo": bcb.resumir(pontos),
        "pontos": pontos,
        "fonte": "Banco Central do Brasil - SGS",
    }


@servidor.tool()
def cotacao_moeda(moeda: str = "USD", data_inicial: str = "", data_final: str = "") -> dict:
    """Cotação oficial PTAX (fechamento) de uma moeda em reais, por dia útil.

    moeda: código de 3 letras (USD, EUR, GBP, JPY, CHF, CAD, AUD...).
    data_inicial / data_final: AAAA-MM-DD. Padrão: últimos 30 dias. Máximo de 5 anos.
    """
    fim = bcb.ler_data(data_final, bcb.hoje())
    inicio = bcb.ler_data(data_inicial, fim - bcb.timedelta(days=30))
    cotacoes = bcb.cotacao_ptax(moeda, inicio, fim)
    return {
        "moeda": moeda.upper(),
        "periodo": {"inicio": inicio.isoformat(), "fim": fim.isoformat()},
        "cotacoes": cotacoes,
        "fonte": "Banco Central do Brasil - PTAX",
    }


@servidor.tool()
def expectativas_mercado(indicador: str = "ipca", ano: int = 0, ultimas: int = 5) -> dict:
    """Expectativas do mercado (Boletim Focus) para um indicador em um ano.

    indicador: 'ipca', 'selic', 'pib', 'cambio' ou 'igpm'.
    ano: ano de referência (ex.: 2027). Padrão: ano atual.
    ultimas: quantas pesquisas recentes trazer (1 a 20).
    """
    ano = ano or bcb.hoje().year
    return {
        "indicador": indicador,
        "ano_referencia": ano,
        "pesquisas": bcb.expectativas_focus(indicador, ano, ultimas),
        "fonte": "Banco Central do Brasil - Boletim Focus",
    }


@servidor.tool()
def juro_real() -> dict:
    """Compara a Selic atual com o IPCA de 12 meses e calcula o juro real (descontada a inflação)."""
    fim = bcb.hoje()
    selic = bcb.buscar_serie_sgs(bcb.SERIES_CONHECIDAS["selic"]["codigo"], bcb.dias_atras(30), fim)
    ipca = bcb.buscar_serie_sgs(bcb.SERIES_CONHECIDAS["ipca_12m"]["codigo"], bcb.dias_atras(120), fim)
    if not selic or not ipca:
        raise bcb.ErroDados("O Banco Central não devolveu Selic ou IPCA recentes.")
    return {
        "selic_meta": selic[-1],
        "ipca_12_meses": ipca[-1],
        "juro_real_percentual": bcb.juro_real(selic[-1]["valor"], ipca[-1]["valor"]),
        "metodo": "Fisher: (1 + Selic) / (1 + IPCA 12 meses) - 1",
        "fonte": "Banco Central do Brasil - SGS (séries 432 e 13522)",
    }


@servidor.tool()
def indicador_ibge(indicador: str, ultimos: int = 8) -> dict:
    """Indicadores do IBGE para o Brasil.

    indicador: 'desemprego' (taxa do trimestre móvel), 'pib' (variação contra o mesmo trimestre
    do ano anterior) ou 'populacao' (estimativa anual).
    ultimos: quantos períodos recentes trazer (1 a 40).
    """
    return ibge.buscar_indicador(indicador, ultimos)


@servidor.custom_route("/", methods=["GET"])
async def saude(_: Request) -> JSONResponse:
    """Página simples para a hospedagem saber que o servidor está no ar."""
    return JSONResponse({"nome": "dados-br-mcp", "versao": __version__, "status": "ok", "mcp": "/mcp"})


def main() -> None:
    if "--http" in sys.argv:
        # A hospedagem informa a porta pela variável PORT.
        # stateless: nenhuma sessão guardada, então reiniciar não derruba ninguém.
        servidor.run(
            "streamable-http",
            host="0.0.0.0",
            port=int(os.environ.get("PORT", "8000")),
            stateless_http=True,
            json_response=True,
        )
    else:
        servidor.run()  # conversa com o app do Claude pelo stdin/stdout


if __name__ == "__main__":
    main()
