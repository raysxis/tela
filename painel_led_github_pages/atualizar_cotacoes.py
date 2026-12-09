#!/usr/bin/env python3
"""Atualiza cotacoes.json com dados consultados no Yahoo Finance.

A rotina é executada pelo GitHub Actions a cada 5 minutos.
O Yahoo Finance/yfinance não é uma API oficial com garantia de tempo real;
pode haver atraso, indisponibilidade ou limitação de consultas.
"""

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yfinance as yf

ARQUIVO = Path(__file__).with_name("cotacoes.json")

ATIVOS = [
    {"nome": "PETR4", "ticker": "PETR4.SA", "casas": 2, "prefixo": "R$ "},
    {"nome": "VALE3", "ticker": "VALE3.SA", "casas": 2, "prefixo": "R$ "},
    {"nome": "ITUB4", "ticker": "ITUB4.SA", "casas": 2, "prefixo": "R$ "},
    {"nome": "BBDC4", "ticker": "BBDC4.SA", "casas": 2, "prefixo": "R$ "},
    {"nome": "USD/BRL", "ticker": "BRL=X", "casas": 4, "prefixo": "R$ "},
    {"nome": "EUR/BRL", "ticker": "EURBRL=X", "casas": 4, "prefixo": "R$ "},
    {"nome": "IBOVESPA", "ticker": "^BVSP", "casas": 0, "prefixo": "", "sufixo": " pts"},
    {"nome": "S&P 500", "ticker": "^GSPC", "casas": 2, "prefixo": "", "sufixo": " pts"},
    {"nome": "NASDAQ", "ticker": "^IXIC", "casas": 2, "prefixo": "", "sufixo": " pts"},
    {"nome": "DOW JONES", "ticker": "^DJI", "casas": 2, "prefixo": "", "sufixo": " pts"},
    {"nome": "BITCOIN", "ticker": "BTC-USD", "casas": 2, "prefixo": "US$ "},
    {"nome": "ETHEREUM", "ticker": "ETH-USD", "casas": 2, "prefixo": "US$ "},
    {"nome": "OURO", "ticker": "GC=F", "casas": 2, "prefixo": "US$/oz "},
    {"nome": "PETRÓLEO BRENT", "ticker": "BZ=F", "casas": 2, "prefixo": "US$/barril "},
]

def extrair_fechamentos(tabela, ticker):
    if tabela is None or tabela.empty:
        return None
    if getattr(tabela.columns, "nlevels", 1) > 1:
        nivel0 = tabela.columns.get_level_values(0)
        nivel1 = tabela.columns.get_level_values(1)
        if ticker in nivel0:
            tabela = tabela[ticker]
        elif ticker in nivel1:
            tabela = tabela.xs(ticker, axis=1, level=1)
        else:
            return None
    if "Close" not in tabela.columns:
        return None
    serie = tabela["Close"].dropna()
    return serie if not serie.empty else None

def atualizar():
    try:
        anterior = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        anterior = {"itens": []}

    tickers = [ativo["ticker"] for ativo in ATIVOS]
    # Duas consultas em lote: candles de 5 minutos e fechamentos diários.
    intraday = yf.download(
        tickers=tickers, period="1d", interval="5m",
        group_by="ticker", auto_adjust=False, progress=False,
        threads=True, timeout=25
    )
    diario = yf.download(
        tickers=tickers, period="5d", interval="1d",
        group_by="ticker", auto_adjust=False, progress=False,
        threads=True, timeout=25
    )

    anteriores = {item.get("nome"): item for item in anterior.get("itens", [])}
    novos = []

    for ativo in ATIVOS:
        nome = ativo["nome"]
        ticker = ativo["ticker"]
        casas = ativo["casas"]
        try:
            serie_intraday = extrair_fechamentos(intraday, ticker)
            serie_diaria = extrair_fechamentos(diario, ticker)

            if serie_intraday is not None:
                valor = float(serie_intraday.iloc[-1])
                dia_ultimo_preco = serie_intraday.index[-1].date()
            elif serie_diaria is not None:
                valor = float(serie_diaria.iloc[-1])
                dia_ultimo_preco = serie_diaria.index[-1].date()
            else:
                raise RuntimeError("fonte não retornou preço")

            pct = 0.0
            if serie_diaria is not None and len(serie_diaria) >= 2:
                dia_ultimo_diario = serie_diaria.index[-1].date()
                # Se a barra diária é do mesmo pregão do preço, a base é o
                # fechamento do pregão anterior; caso contrário, é a última barra.
                base = serie_diaria.iloc[-2] if dia_ultimo_preco == dia_ultimo_diario else serie_diaria.iloc[-1]
                base = float(base)
                if base:
                    pct = ((valor / base) - 1.0) * 100.0

            item = {
                "nome": nome,
                "valor": round(valor, casas),
                "pct": round(pct, 2),
                "casas": casas,
                "prefixo": ativo.get("prefixo", ""),
            }
            if ativo.get("sufixo"):
                item["sufixo"] = ativo["sufixo"]
            print(f"OK {nome}: {item['valor']} ({item['pct']}%)")
        except Exception as erro:
            # Mantém a última cotação válida em caso de falha na fonte.
            item = anteriores.get(nome, {
                "nome": nome, "valor": None, "pct": None, "casas": casas,
                "prefixo": ativo.get("prefixo", "")
            })
            if ativo.get("sufixo"):
                item["sufixo"] = ativo["sufixo"]
            print(f"AVISO {nome}: {erro}; mantendo o último valor disponível.")

        novos.append(item)

    # Preserva ativos adicionais que eventualmente já estejam no JSON.
    nomes_configurados = {ativo["nome"] for ativo in ATIVOS}
    for item in anterior.get("itens", []):
        if item.get("nome") not in nomes_configurados:
            novos.append(item)

    saida = {
        "atualizado": datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M:%S"),
        "itens": novos,
    }
    temporario = ARQUIVO.with_suffix(".tmp")
    temporario.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporario.replace(ARQUIVO)

if __name__ == "__main__":
    atualizar()
