"""Acesso à API pública de agregados do IBGE (os mesmos dados do SIDRA)."""

from __future__ import annotations

from dados_br_mcp.bcb import ErroDados, _get_json

URL = "https://servicodados.ibge.gov.br/api/v3/agregados/{agregado}/periodos/-{ultimos}/variaveis/{variavel}"

INDICADORES: dict[str, dict] = {
    "desemprego": {"agregado": 6381, "variavel": 4099, "nome": "Taxa de desocupação", "tipo": "trimestre_movel"},
    "pib": {
        "agregado": 5932, "variavel": 6561, "tipo": "trimestre",
        "nome": "PIB - variação contra o mesmo trimestre do ano anterior",
        "classificacao": "11255[90707]",  # só o PIB total, sem abrir por setor
    },
    "populacao": {"agregado": 6579, "variavel": 9324, "nome": "População residente estimada", "tipo": "ano"},
}


def formatar_periodo(codigo: str, tipo: str) -> str:
    """O IBGE usa 202603 tanto para março quanto para o 3º trimestre."""
    if tipo == "trimestre":
        return f"{int(codigo[4:])}º trimestre de {codigo[:4]}"
    if tipo == "trimestre_movel":
        return f"trimestre móvel até {codigo[:4]}-{codigo[4:]}"
    return codigo


def buscar_indicador(indicador: str, ultimos: int = 8) -> dict:
    chave = indicador.strip().lower().replace("ç", "c").replace("ã", "a")
    info = INDICADORES.get(chave)
    if not info:
        raise ErroDados(f"Indicador '{indicador}' não suportado. Use um destes: {', '.join(INDICADORES)}.")
    params = {"localidades": "N1[all]"}
    if "classificacao" in info:
        params["classificacao"] = info["classificacao"]
    url = URL.format(agregado=info["agregado"], variavel=info["variavel"], ultimos=max(1, min(ultimos, 40)))
    dados = _get_json(url, params, origem="IBGE")
    try:
        serie = dados[0]["resultados"][0]["series"][0]["serie"]
    except (IndexError, KeyError, TypeError) as erro:
        raise ErroDados("IBGE: nenhum dado encontrado para esse indicador.") from erro

    valores = []
    for periodo, bruto in sorted(serie.items()):
        try:
            valores.append({"periodo": formatar_periodo(periodo, info["tipo"]), "valor": float(bruto)})
        except ValueError:
            continue  # o IBGE usa "..." e "-" quando não há dado
    return {
        "indicador": info["nome"],
        "unidade": dados[0].get("unidade"),
        "valores": valores,
        "fonte": f"IBGE - tabela {info['agregado']}",
    }
