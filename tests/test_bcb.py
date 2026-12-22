"""Testes sem internet: a resposta do Banco Central é simulada."""

import asyncio
from datetime import date

import pytest

from dados_br_mcp import bcb, ibge, server


class RespostaFalsa:
    def __init__(self, dados, status=200):
        self._dados = dados
        self.status_code = status
        self.ok = status < 400

    def json(self):
        return self._dados


@pytest.fixture(autouse=True)
def limpar_cache():
    bcb._cache.clear()


def simular(monkeypatch, dados, status=200):
    chamadas = []

    def get_falso(url, timeout=None):
        chamadas.append(url)
        return RespostaFalsa(dados, status)

    monkeypatch.setattr(bcb.requests, "get", get_falso)
    return chamadas


# ------------------------------------------------------------ utilidades


def test_resolver_serie_por_apelido_e_codigo():
    assert bcb.resolver_serie("IPCA")["codigo"] == 433
    assert bcb.resolver_serie("432")["nome"] == "Meta da taxa Selic"
    assert bcb.resolver_serie(99999)["codigo"] == 99999


def test_resolver_serie_desconhecida():
    with pytest.raises(bcb.ErroDados, match="desconhecida"):
        bcb.resolver_serie("bitcoin")


def test_ler_data_aceita_dois_formatos():
    assert bcb.ler_data("2026-12-01", date.today()) == date(2026, 12, 1)
    assert bcb.ler_data("01/12/2026", date.today()) == date(2026, 12, 1)
    assert bcb.ler_data("", date(2020, 1, 1)) == date(2020, 1, 1)
    with pytest.raises(bcb.ErroDados):
        bcb.ler_data("ontem", date.today())


def test_periodo_invalido():
    with pytest.raises(bcb.ErroDados, match="depois"):
        bcb.validar_periodo(date(2026, 2, 1), date(2026, 1, 1))
    with pytest.raises(bcb.ErroDados, match="10 anos"):
        bcb.validar_periodo(date(2000, 1, 1), date(2026, 1, 1), 10)


# ------------------------------------------------------------ SGS


def test_buscar_serie_converte_datas_e_valores(monkeypatch):
    chamadas = simular(monkeypatch, [
        {"data": "01/11/2026", "valor": "0.40"},
        {"data": "01/12/2026", "valor": "0.52"},
    ])
    pontos = bcb.buscar_serie_sgs(433, date(2026, 10, 1), date(2026, 12, 20))
    assert pontos == [{"data": "2026-11-01", "valor": 0.40}, {"data": "2026-12-01", "valor": 0.52}]
    assert "dataInicial=01/10/2026" in chamadas[0]


def test_cache_evita_segunda_chamada(monkeypatch):
    chamadas = simular(monkeypatch, [{"data": "01/12/2026", "valor": "1"}])
    bcb.buscar_serie_sgs(1, date(2026, 12, 1), date(2026, 12, 2))
    bcb.buscar_serie_sgs(1, date(2026, 12, 1), date(2026, 12, 2))
    assert len(chamadas) == 1


def test_erro_da_api_vira_mensagem_clara(monkeypatch):
    simular(monkeypatch, {}, status=500)
    with pytest.raises(bcb.ErroDados, match="erro 500"):
        bcb.buscar_serie_sgs(1, date(2026, 12, 1), date(2026, 12, 2))


def test_resumir():
    pontos = [{"data": "a", "valor": 5.0}, {"data": "b", "valor": 4.0}, {"data": "c", "valor": 5.5}]
    r = bcb.resumir(pontos)
    assert r["maior"]["valor"] == 5.5
    assert r["menor"]["valor"] == 4.0
    assert r["variacao_percentual_periodo"] == 10.0
    assert bcb.resumir([]) == {}


# ------------------------------------------------------------ PTAX e Focus


def test_ptax_fica_so_com_fechamento(monkeypatch):
    simular(monkeypatch, {"value": [
        {"cotacaoCompra": 5.50, "cotacaoVenda": 5.51, "dataHoraCotacao": "2026-12-18 10:00:00.0", "tipoBoletim": "Abertura"},
        {"cotacaoCompra": 5.58, "cotacaoVenda": 5.59, "dataHoraCotacao": "2026-12-18 13:08:00.0", "tipoBoletim": "Fechamento"},
    ]})
    r = bcb.cotacao_ptax("usd", date(2026, 12, 18), date(2026, 12, 18))
    assert r == [{"data": "2026-12-18", "compra": 5.58, "venda": 5.59}]


def test_ptax_moeda_invalida():
    with pytest.raises(bcb.ErroDados, match="não suportada"):
        bcb.cotacao_ptax("BTC", date(2026, 12, 1), date(2026, 12, 2))


def test_focus_monta_filtro_e_converte(monkeypatch):
    chamadas = simular(monkeypatch, {"value": [
        {"Indicador": "IPCA", "Data": "2026-12-12", "DataReferencia": "2027", "Media": 4.1,
         "Mediana": 4.0, "Minimo": 3.2, "Maximo": 5.0, "numeroRespondentes": 80},
    ]})
    r = bcb.expectativas_focus("ipca", 2027)
    assert r[0]["mediana"] == 4.0
    assert "$filter=Indicador%20eq%20'IPCA'%20and" in chamadas[0]
    assert "+" not in chamadas[0]


# ------------------------------------------------------------ servidor MCP


def test_servidor_expoe_as_ferramentas():
    nomes = {t.name for t in asyncio.run(server.servidor.list_tools())}
    assert nomes == {"listar_series", "serie_historica", "cotacao_moeda", "expectativas_mercado",
                     "juro_real", "indicador_ibge"}


def test_ferramenta_serie_historica(monkeypatch):
    simular(monkeypatch, [{"data": "01/12/2026", "valor": "15.0"}])
    resultado = asyncio.run(server.servidor.call_tool(
        "serie_historica", {"serie": "selic", "data_inicial": "2026-11-01", "data_final": "2026-12-20"}
    ))
    assert not resultado.is_error
    assert "Meta da taxa Selic" in resultado.content[0].text


def test_erro_chega_a_ia_com_a_mensagem():
    resultado = asyncio.run(stdio_call("cotacao_moeda", {"moeda": "BTC"}))
    assert resultado.is_error
    assert "não suportada" in resultado.content[0].text


async def stdio_call(nome, argumentos):
    """Chama a ferramenta pelo protocolo MCP de verdade, como o Claude faz."""
    import os
    import sys
    from pathlib import Path

    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    src = str(Path(__file__).parent.parent / "src")
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "dados_br_mcp.server"], env={**os.environ, "PYTHONPATH": src}
    )
    async with stdio_client(params) as (leitura, escrita):
        async with ClientSession(leitura, escrita) as sessao:
            await sessao.initialize()
            return await sessao.call_tool(nome, argumentos)


# ------------------------------------------------------------ versão 0.2


def test_ptax_aceita_nome_novo_do_fechamento_sem_repetir_dia(monkeypatch):
    base = {"cotacaoCompra": 5.5, "cotacaoVenda": 5.6, "dataHoraCotacao": "2026-12-18 13:00:00.0"}
    simular(monkeypatch, {"value": [
        {**base, "tipoBoletim": "Fechamento PTAX"},
        {**base, "tipoBoletim": "Fechamento Interbancário", "cotacaoVenda": 9.9},
    ]})
    assert bcb.cotacao_ptax("USD", date(2026, 12, 18), date(2026, 12, 18)) == [
        {"data": "2026-12-18", "compra": 5.5, "venda": 5.6}
    ]


def test_ultimo_por_mes():
    pontos = [{"data": "2026-11-03", "valor": 1}, {"data": "2026-11-28", "valor": 2}, {"data": "2026-12-01", "valor": 3}]
    assert [p["valor"] for p in bcb.ultimo_por_mes(pontos)] == [2, 3]


def test_juro_real_usa_fisher():
    assert bcb.juro_real(13.75, 4.82) == 8.52


def test_resposta_que_nao_e_json(monkeypatch):
    class Html(RespostaFalsa):
        def json(self):
            raise ValueError("html")

    monkeypatch.setattr(bcb.requests, "get", lambda url, timeout=None: Html(None))
    with pytest.raises(bcb.ErroDados, match="inválida"):
        bcb.buscar_serie_sgs(1, date(2026, 12, 1), date(2026, 12, 2))


def test_ibge_le_a_serie_e_ignora_vazios(monkeypatch):
    simular(monkeypatch, [{"variavel": "Taxa", "unidade": "%", "resultados": [
        {"series": [{"serie": {"202609": "5.2", "202610": "5.1", "202611": "..."}}]}]}])
    r = ibge.buscar_indicador("desemprego", 3)
    assert r["valores"] == [
        {"periodo": "trimestre móvel até 2026-09", "valor": 5.2},
        {"periodo": "trimestre móvel até 2026-10", "valor": 5.1},
    ]


def test_ibge_indicador_invalido():
    with pytest.raises(bcb.ErroDados, match="não suportado"):
        ibge.buscar_indicador("felicidade")


def test_versao_online_responde_por_http():
    """Sobe o servidor como na hospedagem e conversa com ele por HTTP."""
    import os
    import socket
    import subprocess
    import sys
    import time
    from pathlib import Path

    import requests
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    src = str(Path(__file__).parent.parent / "src")
    processo = subprocess.Popen(
        [sys.executable, "-m", "dados_br_mcp.server", "--http"],
        env={**os.environ, "PYTHONPATH": src, "PORT": str(porta)},
    )
    try:
        for _ in range(50):
            try:
                # Host público, como chega na hospedagem
                r = requests.get(f"http://127.0.0.1:{porta}/", headers={"Host": "x.onrender.com"}, timeout=2)
                break
            except requests.ConnectionError:
                time.sleep(0.2)
        assert r.json()["status"] == "ok"

        inicio = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
        r = requests.post(f"http://127.0.0.1:{porta}/mcp", json=inicio, timeout=5, headers={
            "Host": "x.onrender.com", "Accept": "application/json, text/event-stream"})
        assert r.status_code == 200, r.text

        async def conversar():
            async with streamable_http_client(f"http://127.0.0.1:{porta}/mcp") as fluxo:
                async with ClientSession(fluxo[0], fluxo[1]) as sessao:
                    await sessao.initialize()
                    return await sessao.call_tool("listar_series", {})

        assert "ipca_12m" in asyncio.run(conversar()).content[0].text
    finally:
        processo.terminate()
        processo.wait(timeout=10)
