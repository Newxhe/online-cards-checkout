# Extração de carrinhos — checkout TFLOG

Extrai do MHA o Relatório de Separação Analítica (Agente 000019) e alimenta o app
"Controle e Casamento de Carrinhos | TFLOG" no Supabase **torre-separacao**.

| Destino | Conteúdo |
|---|---|
| tabela `checkout.carrinhos` (via `ck_carregar_carrinhos`) | o que o app lê: um carrinho por linha |
| `relatorios/checkout/separacao_analitica.parquet` | base do período, uma linha por item |
| `relatorios/checkout/carrinhos_oc.parquet` | base do app, uma linha por carrinho |

## Atualização
- De 15 em 15 minutos das 06:05 às 23:50 (Brasília) e de hora em hora na madrugada.
- Também pelo botão **Run workflow** em Actions (ou acionado pelo Apps Script).
- Cada rodada extrai as OCs incluídas nos últimos 10 dias e substitui a base (não baixa nada do Supabase).
- Se a extração vier vazia, nada é enviado (para não esvaziar o app).

## Configuração (Settings > Secrets and variables > Actions)
**Secrets:** `MHA_USUARIO`, `MHA_SENHA`, `SUPABASE_SERVICE_KEY` (chave `sb_secret_...` do projeto torre-separacao)

**Variables (opcionais):** `SUPABASE_URL` (padrão `https://xdsaghddziiwbqrkvdjj.supabase.co`), `ANTECEDENCIA_DIAS` (padrão 10)

Se falhar, os prints do MHA ficam em Actions > rodada > Artifacts > `diagnostico-mha`.

## Rodar no PC
```
pip install -r requirements.txt
python -m playwright install chromium
python extracao_carrinhos_checkout.py
```
(com as variáveis acima definidas no ambiente — não suba senha para o repositório)
