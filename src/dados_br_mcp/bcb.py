"""Acesso às APIs públicas do Banco Central do Brasil.

Fontes:
- SGS (Sistema Gerenciador de Séries Temporais): Selic, IPCA, CDI, dólar...
- PTAX (Olinda): cotação oficial de moedas.
- Focus (Olinda): expectativas do mercado para indicadores.

Todas as funções devolvem dados simples (listas e dicionários), prontos
para virar JSON e serem lidos por uma IA.
"""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from urllib.parse import quote

import requests
from mcp.server.mcpserver.exceptions import ToolError

TIMEOUT = 30
CACHE_SEGUNDOS = 15 * 60  # guarda respostas por 15 minutos
CACHE_MAX = 500  # limite para a memória não crescer sem fim na versão online
SEGUROS = "@$'/,[]"  # caracteres que as APIs aceitam sem codificar
MAX_ANOS_SGS = 10  # o SGS recusa consultas diárias maiores que 10 anos

URL_SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
URL_PTAX = (
    "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
    "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)"
)
URL_FOCUS = (
    "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
    "ExpectativasMercadoAnuais"
)

# Séries mais usadas, com apelidos fáceis para a IA usar.
SERIES_CONHECIDAS: dict[str, dict] = {
    "selic": {"codigo": 432, "nome": "Meta da taxa Selic", "unidade": "% ao ano"},
    "selic_diaria": {"codigo": 11, "nome": "Taxa Selic diária", "unidade": "% ao dia"},
    "cdi": {"codigo": 12, "nome": "Taxa CDI diária", "unidade": "% ao dia"},
    "ipca": {"codigo": 433, "nome": "IPCA - variação mensal", "unidade": "% no mês"},
    "ipca_12m": {"codigo": 13522, "nome": "IPCA - acumulado em 12 meses", "unidade": "% em 12 meses"},
    "igpm": {"codigo": 189, "nome": "IGP-M - variação mensal", "unidade": "% no mês"},
    "dolar": {"codigo": 1, "nome": "Dólar comercial (venda)", "unidade": "R$ por US$"},
    "euro": {"codigo": 21619, "nome": "Euro (venda)", "unidade": "R$ por €"},
}

MOEDAS_PTAX = {"USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "DKK", "NOK", "SEK"}

INDICADORES_FOCUS = {
    "ipca": "IPCA",
    "selic": "Selic",
    "pib": "PIB Total",
    "cambio": "Câmbio",
    "câmbio": "Câmbio",
    "igpm": "IGP-M",
}

_cache: dict[str, tuple[float, object]] = {}


class ErroDados(ToolError):
    """Erro com mensagem clara: o SDK do MCP repassa o texto para a IA."""


# ------------------------------------------------------------------ utilidades


def _get_json(url: str, params: dict, origem: str = "Banco Central") -> object:
    """GET com cache simples e mensagens de erro em português."""
    # O Olinda (PTAX e Focus) exige espaço como %20; o requests mandaria "+".
    # Por isso a URL é montada aqui, em vez de usar params=.
    consulta = "&".join(f"{quote(k, safe='@$')}={quote(str(v), safe=SEGUROS)}" for k, v in params.items())
    chave = f"{url}?{consulta}"
    agora = time.time()
    if chave in _cache and agora - _cache[chave][0] < CACHE_SEGUNDOS:
        return _cache[chave][1]

    try:
        resposta = requests.get(chave, timeout=TIMEOUT)
    except requests.RequestException as erro:
        raise ErroDados(f"Não consegui acessar {origem}. Tente de novo em instantes.") from erro

    if resposta.status_code == 404:
        raise ErroDados(f"{origem}: nenhum dado encontrado para essa consulta.")
    if not resposta.ok:
        raise ErroDados(f"{origem}: a API respondeu com erro {resposta.status_code}.")

    try:
        dados = resposta.json()
    except ValueError as erro:
        raise ErroDados(f"{origem}: a API devolveu uma resposta inválida. Tente de novo em instantes.") from erro
    if len(_cache) >= CACHE_MAX:
        _cache.clear()
    _cache[chave] = (agora, dados)
    return dados


def ler_data(texto: str | None, padrao: date) -> date:
    """Aceita 'AAAA-MM-DD' ou 'DD/MM/AAAA'. Vazio = data padrão."""
    if not texto:
        return padrao
    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto.strip(), formato).date()
        except ValueError:
            continue
    raise ErroDados(f"Data inválida: '{texto}'. Use o formato AAAA-MM-DD.")


def validar_periodo(inicio: date, fim: date, max_anos: int | None = None) -> None:
    if inicio > fim:
        raise ErroDados("A data inicial é depois da data final.")
    if max_anos and (fim - inicio).days > max_anos * 366:
        raise ErroDados(f"Período grande demais: o máximo é {max_anos} anos por consulta.")


# ------------------------------------------------------------------ SGS


def resolver_serie(serie: str | int) -> dict:
    """Aceita apelido ('ipca') ou código numérico ('433'). Devolve código, nome e unidade."""
    texto = str(serie).strip().lower()
    if texto in SERIES_CONHECIDAS:
        return SERIES_CONHECIDAS[texto]
    if texto.isdigit():
        codigo = int(texto)
        for info in SERIES_CONHECIDAS.values():
            if info["codigo"] == codigo:
                return info
        return {"codigo": codigo, "nome": f"Série SGS {codigo}", "unidade": "ver documentação do SGS"}
    opcoes = ", ".join(SERIES_CONHECIDAS)
    raise ErroDados(f"Série '{serie}' desconhecida. Use um código numérico do SGS ou um destes: {opcoes}.")


def buscar_serie_sgs(codigo: int, inicio: date, fim: date) -> list[dict]:
    """Pontos da série entre as datas: [{'data': 'AAAA-MM-DD', 'valor': 1.23}, ...]."""
    validar_periodo(inicio, fim, MAX_ANOS_SGS)
    params = {
        "formato": "json",
        "dataInicial": inicio.strftime("%d/%m/%Y"),
        "dataFinal": fim.strftime("%d/%m/%Y"),
    }
    brutos = _get_json(URL_SGS.format(codigo=codigo), params)
    pontos = []
    for item in brutos:
        dia = datetime.strptime(item["data"], "%d/%m/%Y").date()
        pontos.append({"data": dia.isoformat(), "valor": float(item["valor"])})
    return pontos


def ultimo_por_mes(pontos: list[dict]) -> list[dict]:
    """Fica só com o último valor de cada mês (séries diárias viram mensais)."""
    meses = {p["data"][:7]: p for p in pontos}
    return list(meses.values())


def juro_real(selic: float, inflacao: float) -> float:
    """Juro descontada a inflação, pela fórmula de Fisher (não é só subtrair)."""
    return round(((1 + selic / 100) / (1 + inflacao / 100) - 1) * 100, 2)


def resumir(pontos: list[dict]) -> dict:
    """Estatísticas rápidas para a IA não precisar calcular de cabeça."""
    if not pontos:
        return {}
    valores = [p["valor"] for p in pontos]
    primeiro, ultimo = pontos[0], pontos[-1]
    maior = max(pontos, key=lambda p: p["valor"])
    menor = min(pontos, key=lambda p: p["valor"])
    resumo = {
        "quantidade": len(pontos),
        "primeiro": primeiro,
        "ultimo": ultimo,
        "maior": maior,
        "menor": menor,
        "media": round(sum(valores) / len(valores), 6),
    }
    if primeiro["valor"]:
        resumo["variacao_percentual_periodo"] = round(
            (ultimo["valor"] - primeiro["valor"]) / primeiro["valor"] * 100, 4
        )
    return resumo


# ------------------------------------------------------------------ PTAX


def cotacao_ptax(moeda: str, inicio: date, fim: date) -> list[dict]:
    """Cotação PTAX de fechamento, um registro por dia útil."""
    moeda = moeda.strip().upper()
    if moeda not in MOEDAS_PTAX:
        raise ErroDados(f"Moeda '{moeda}' não suportada. Use uma destas: {', '.join(sorted(MOEDAS_PTAX))}.")
    validar_periodo(inicio, fim, 5)
    params = {
        "@moeda": f"'{moeda}'",
        "@dataInicial": f"'{inicio.strftime('%m-%d-%Y')}'",  # o Olinda usa mês-dia-ano
        "@dataFinalCotacao": f"'{fim.strftime('%m-%d-%Y')}'",
        "$format": "json",
        "$select": "cotacaoCompra,cotacaoVenda,dataHoraCotacao,tipoBoletim",
    }
    dados = _get_json(URL_PTAX, params)
    por_dia: dict[str, dict] = {}
    for item in dados.get("value", []):
        # Há vários boletins por dia: abertura, intermediários e fechamento.
        tipo = item.get("tipoBoletim", "")
        if not tipo.startswith("Fechamento") or "Interbanc" in tipo:
            continue
        dia = item["dataHoraCotacao"][:10]
        por_dia[dia] = {"data": dia, "compra": item["cotacaoCompra"], "venda": item["cotacaoVenda"]}
    return [por_dia[dia] for dia in sorted(por_dia)]


# ------------------------------------------------------------------ Focus


def expectativas_focus(indicador: str, ano: int, ultimas: int = 5) -> list[dict]:
    """Últimas expectativas do Boletim Focus para um indicador num ano."""
    nome = INDICADORES_FOCUS.get(indicador.strip().lower())
    if not nome:
        opcoes = ", ".join(sorted(set(INDICADORES_FOCUS) - {"câmbio"}))
        raise ErroDados(f"Indicador '{indicador}' não suportado. Use um destes: {opcoes}.")
    ultimas = max(1, min(ultimas, 20))
    params = {
        "$filter": f"Indicador eq '{nome}' and DataReferencia eq '{ano}' and baseCalculo eq 0",
        "$orderby": "Data desc",
        "$top": str(ultimas),
        "$format": "json",
        "$select": "Indicador,Data,DataReferencia,Media,Mediana,Minimo,Maximo,numeroRespondentes",
    }
    dados = _get_json(URL_FOCUS, params)
    return [
        {
            "data_pesquisa": item["Data"],
            "ano_referencia": item["DataReferencia"],
            "mediana": item["Mediana"],
            "media": item["Media"],
            "minimo": item["Minimo"],
            "maximo": item["Maximo"],
            "respondentes": item.get("numeroRespondentes"),
        }
        for item in dados.get("value", [])
    ]


def hoje() -> date:
    return date.today()


def dias_atras(n: int) -> date:
    return date.today() - timedelta(days=n)
