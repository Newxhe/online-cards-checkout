"""
Carga dos carrinhos no app de checkout (Supabase "torre-separacao").

Roda no GitHub Actions logo depois do passo que gera o carrinhos_oc.parquet.
Envia os carrinhos para a função ck_carregar_carrinhos, que:
  - insere/atualiza cada carrinho (chave: oc + carrinho);
  - remove da tabela os carrinhos que não vieram na carga,
    MENOS os de OCs que estão na triagem e ainda não foram liberadas.
Por isso a carga é sempre o retrato COMPLETO da janela (não incremental).

Uso:
    python carga_checkout.py                      # lê carrinhos_oc.parquet
    python carga_checkout.py caminho/arquivo.parquet

Variáveis de ambiente:
    SUPABASE_SERVICE_KEY  (obrigatória) chave sb_secret_... do projeto torre-separacao
    SUPABASE_URL          (opcional)    padrão: https://xdsaghddziiwbqrkvdjj.supabase.co
    CHECKOUT_JANELA_DIAS  (opcional)    só envia OCs incluídas nos últimos N dias (padrão 10)

Também pode ser importado:  from carga_checkout import carregar; carregar(df)
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta

import pandas as pd
import requests

SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://xdsaghddziiwbqrkvdjj.supabase.co").rstrip("/")
JANELA_DIAS = int(os.environ.get("CHECKOUT_JANELA_DIAS", "10"))

COLUNAS = ["oc", "carrinho", "box", "qtd_pecas", "transportadora",
           "limite_expedicao", "fim_separacao", "sep_finalizada"]


def _texto(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})


def _iso(s: pd.Series) -> pd.Series:
    d = pd.to_datetime(s, errors="coerce")
    return d.dt.strftime("%Y-%m-%dT%H:%M:%S").where(d.notna(), None)


def preparar(df: pd.DataFrame) -> list[dict]:
    """Converte o carrinhos_oc tratado no formato que a ck_carregar_carrinhos espera."""
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]

    faltando = {"oc", "carrinho"} - set(df.columns)
    if faltando:
        raise ValueError(f"Colunas obrigatórias ausentes: {sorted(faltando)}")

    # janela: só OCs recentes (o que ficar de fora e não estiver na triagem sai do app)
    if JANELA_DIAS > 0 and "data_inclusao" in df.columns:
        corte = datetime.now() - timedelta(days=JANELA_DIAS)
        inc = pd.to_datetime(df["data_inclusao"], errors="coerce")
        df = df[inc.isna() | (inc >= corte)]

    df["oc"] = _texto(df["oc"])
    # carrinho sempre com 13 dígitos (zeros à esquerda)
    df["carrinho"] = _texto(df["carrinho"]).str.replace(r"\.0$", "", regex=True).str.zfill(13)
    df = df.dropna(subset=["oc", "carrinho"])

    for c in ["box", "transportadora"]:
        df[c] = _texto(df[c]) if c in df.columns else pd.NA
    df["qtd_pecas"] = pd.to_numeric(df["qtd_pecas"], errors="coerce").fillna(0).astype(int) \
        if "qtd_pecas" in df.columns else 0
    df["limite_expedicao"] = _iso(df["limite_expedicao"]) if "limite_expedicao" in df.columns else None
    df["fim_separacao"] = _iso(df["fim_separacao"]) if "fim_separacao" in df.columns else None
    if "sep_finalizada" in df.columns:
        df["sep_finalizada"] = df["sep_finalizada"].astype("boolean")
    else:  # sem a coluna, a função considera finalizada quando há fim_separacao
        df["sep_finalizada"] = pd.NA

    # um registro por (oc, carrinho): soma as peças, mantém o resto da última linha
    df = (df.sort_values(COLUNAS[:2])
            .groupby(["oc", "carrinho"], as_index=False)
            .agg({"box": "last", "qtd_pecas": "sum", "transportadora": "last",
                  "limite_expedicao": "last", "fim_separacao": "last", "sep_finalizada": "last"}))

    registros = df[COLUNAS].astype(object).where(df[COLUNAS].notna(), None).to_dict("records")
    for r in registros:  # tipos nativos para o JSON
        r["qtd_pecas"] = int(r["qtd_pecas"] or 0)
        if r["sep_finalizada"] is not None:
            r["sep_finalizada"] = bool(r["sep_finalizada"])
    return registros


def carregar(df: pd.DataFrame, tentativas: int = 3) -> dict:
    chave = os.environ.get("SUPABASE_SERVICE_KEY")
    if not chave:
        raise RuntimeError("Defina o secret SUPABASE_SERVICE_KEY (chave sb_secret_ do projeto torre-separacao).")

    registros = preparar(df)
    if not registros:
        # carga vazia apagaria o app inteiro (fora a triagem): melhor parar e avisar
        raise RuntimeError("Nenhum carrinho para carregar — carga cancelada para não esvaziar o app.")

    corpo = json.dumps({"p_dados": registros}, ensure_ascii=False).encode("utf-8")
    url = f"{SUPABASE_URL}/rest/v1/rpc/ck_carregar_carrinhos"
    headers = {"apikey": chave, "Content-Type": "application/json"}

    for n in range(1, tentativas + 1):
        try:
            r = requests.post(url, data=corpo, headers=headers, timeout=120)
            if r.ok:
                res = r.json()
                print(f"Checkout: {len(registros):,} carrinhos enviados "
                      f"({len(corpo) / 1e6:.1f} MB) -> {res}".replace(",", "."))
                return res
            print(f"Checkout: tentativa {n} falhou: HTTP {r.status_code} {r.text[:300]}")
            if r.status_code < 500:
                break  # erro de dado/chave: não adianta repetir
        except requests.RequestException as e:
            print(f"Checkout: tentativa {n} falhou: {e}")
        time.sleep(5 * n)
    raise RuntimeError("Falha ao carregar os carrinhos no Supabase.")


if __name__ == "__main__":
    caminho = sys.argv[1] if len(sys.argv) > 1 else "carrinhos_oc.parquet"
    carregar(pd.read_parquet(caminho))
