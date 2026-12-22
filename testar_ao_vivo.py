"""Chama cada fonte de verdade, pela internet, e mostra o que funcionou.

Diferente do pytest, que simula as respostas.
"""

from dados_br_mcp import bcb, server

TESTES = {
    "SGS (Selic e IPCA)": lambda: f"juro real de {server.juro_real()['juro_real_percentual']}%",
    "PTAX (dólar)": lambda: server.cotacao_moeda("USD")["cotacoes"][-1],
    "Focus (IPCA do ano)": lambda: server.expectativas_mercado("ipca", bcb.hoje().year, 1)["pesquisas"][0]["mediana"],
    "IBGE (desemprego)": lambda: server.indicador_ibge("desemprego", 1)["valores"][-1],
    "IBGE (PIB)": lambda: server.indicador_ibge("pib", 1)["valores"][-1],
}

if __name__ == "__main__":
    for nome, teste in TESTES.items():
        try:
            print(f"  OK    {nome}: {teste()}")
        except IndexError:
            print(f"  FALHA {nome}: a fonte respondeu, mas sem dados")
        except Exception as erro:
            print(f"  FALHA {nome}: {erro}")
