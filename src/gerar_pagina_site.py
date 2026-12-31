"""
Gera a versão estática do painel para o site robertofogaca.com.br.

Lê os mesmos Parquet que o app usa (data/app/) e escreve um único arquivo HTML,
com os dados embutidos e os gráficos desenhados no navegador (Plotly). Não precisa
de servidor: abre na hora e nunca "dorme", ao contrário do Streamlit Cloud gratuito.

Uso (na raiz do projeto, com o venv ativo):
  python src/gerar_pagina_site.py

Saída: site/painel.html. Para publicar, copie o arquivo para a pasta public/ do
repositório do site (robertofogaca-site). Ele usa o style.css do site, então só
fica com o visual certo lá dentro; aberto direto do disco, aparece sem estilo.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
APP_DATA = ROOT / "data" / "app"
SAIDA = ROOT / "site" / "painel.html"

URL_APP = "https://painel-ips-bcb.streamlit.app/"
URL_GITHUB = "https://github.com/robertofogaca-fin/painel-saude-financeira-bcb"


def _limpo(v):
    """Converte para algo que o JSON aceita (NaN e NA viram null)."""
    if v is None or v is pd.NA or (isinstance(v, float) and math.isnan(v)):
        return None
    if hasattr(v, "item"):
        v = v.item()
    return round(v, 6) if isinstance(v, float) else v


def _sim(v) -> bool:
    """Verdadeiro só para True (nulo, ausente ou False -> False)."""
    return False if v is None or pd.isna(v) else bool(v)


def _rotulo(anomes: int) -> str:
    return f"{anomes % 100:02d}/{anomes // 100}"


def montar_dados() -> dict:
    ind = pd.read_parquet(APP_DATA / "mart_indicadores.parquet")
    seg = pd.read_parquet(APP_DATA / "mart_segmento.parquet").sort_values("anomes")
    meta = json.loads((APP_DATA / "metadata.json").read_text(encoding="utf-8"))

    ind["nome"] = (ind["nome_conglomerado"]
                   .str.replace(r"\s*-\s*PRUDENCIAL$", "", regex=True)
                   .str.replace(r"\s+IP$", "", regex=True)
                   .str.strip())
    for col in ("alerta_basileia_3_quedas", "alerta_pl_negativo", "alerta_prejuizo_12m",
                "basileia_nao_comparavel"):
        ind[col] = ind[col].astype("boolean").fillna(False).astype(bool)

    # Série do segmento, uma linha por data-base
    serie = []
    for _, s in seg.iterrows():
        d = ind[ind.anomes == s.anomes]
        top5 = d.nlargest(5, "ativo_total")["ativo_total"].sum() / d["ativo_total"].sum()
        tem_12m = d["lucro_12m"].notna().any()   # prejuízo em 12 meses só a partir do 4º trimestre
        serie.append({
            "data": _rotulo(int(s.anomes)),
            "n": int(s.n_conglomerados),
            "ativo": _limpo(s.ativo_total_segmento),
            "basileia": _limpo(s.mediana_basileia),
            "roe": _limpo(s.mediana_roe_12m),
            "top5": _limpo(top5),
            "prejuizo": int(d.alerta_prejuizo_12m.sum()) if tem_12m else None,
            "quedas": int(d.alerta_basileia_3_quedas.sum()),
            "pl_neg": int(d.alerta_pl_negativo.sum()),
            "conta": _limpo(s.get("conta_pagamento_segmento")),
        })

    # Tabela da data-base mais recente
    ult = ind[ind.anomes == meta["ultima_data_base"]].sort_values("ativo_total", ascending=False)
    tabela = [{
        "nome": r.nome,
        "seg": _limpo(r.segmento_prudencial),
        "ativo": _limpo(r.ativo_total),
        "pl": _limpo(r.patrimonio_liquido),
        "basileia": None if r.basileia_nao_comparavel else _limpo(r.indice_basileia),
        "nc": bool(r.basileia_nao_comparavel),
        "roe": _limpo(r.roe_12m),
        "cresc": _limpo(r.cresc_ativo_12m),
        "lucro": _limpo(r.lucro_12m),
        "conta": _limpo(getattr(r, "conta_pagamento_prepaga", None)),
        "cob_min": _limpo(getattr(r, "cobertura_min", None)),
        "cob_max": _limpo(getattr(r, "cobertura_max", None)),
        "alertas": [txt for col, txt in (("alerta_prejuizo_12m", "Prejuízo 12m"),
                                         ("alerta_basileia_3_quedas", "Basileia em queda"),
                                         ("alerta_pl_negativo", "PL negativo"),
                                         ("alerta_cobertura", "Cobertura abaixo de 95%"))
                    if _sim(getattr(r, col, False))],
    } for r in ult.itertuples()]

    return {"meta": {**meta, "ultima": _rotulo(meta["ultima_data_base"]),
                     "primeira": _rotulo(meta["primeira_data_base"]),
                     "atualizado": pd.to_datetime(meta["atualizado_em"]).strftime("%d/%m/%Y")},
            "serie": serie, "tabela": tabela}


def main() -> None:
    dados = montar_dados()
    html = (MODELO
            .replace("__DADOS__", json.dumps(dados, ensure_ascii=False))
            .replace("__ULTIMA__", dados["meta"]["ultima"])
            .replace("__ANOMES__", str(dados["meta"]["ultima_data_base"]))
            .replace("__URL_APP__", URL_APP)
            .replace("__URL_GITHUB__", URL_GITHUB))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(html, encoding="utf-8")
    print(f"Gerado: {SAIDA.relative_to(ROOT)} ({SAIDA.stat().st_size / 1024:.0f} KB), "
          f"data-base {dados['meta']['ultima']}, {len(dados['tabela'])} conglomerados")


MODELO = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=G-20CN7NE9XW"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());
  gtag('config', 'G-20CN7NE9XW');
</script>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<!-- Página gerada por src/gerar_pagina_site.py (repositório painel-saude-financeira-bcb). Não edite à mão. -->
<title>Painel das instituições de pagamento — Roberto Fogaça</title>
<meta name="description" content="Solidez, rentabilidade e crescimento dos conglomerados liderados por instituições de pagamento, com dados públicos do IF.data (Banco Central). Data-base __ULTIMA__.">
<link rel="canonical" href="https://robertofogaca.com.br/painel">
<meta property="og:type" content="website">
<meta property="og:title" content="Painel das instituições de pagamento — dados do Banco Central">
<meta property="og:description" content="Solidez, rentabilidade e crescimento dos conglomerados liderados por IPs. Data-base __ULTIMA__.">
<meta property="og:image" content="https://robertofogaca.com.br/assets/img/roberto-fogaca.jpg">
<meta property="og:url" content="https://robertofogaca.com.br/painel">
<link rel="stylesheet" href="assets/css/style.css">
<style>
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:14px;margin:8px 0 6px}
.kpi{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:16px 18px}
.kpi b{display:block;font-size:1.45rem;white-space:nowrap;line-height:1.2;color:var(--text)}
.kpi span{color:var(--muted);font-size:.86rem}
.kpi b.destaque{color:var(--accent)}
.graficos{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:18px;margin-top:10px}
.grafico{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:14px 14px 4px}
.grafico h3{margin:2px 4px 0;font-size:1rem}
.grafico p{margin:2px 4px 0;color:var(--muted);font-size:.84rem}
.grafico .plot{height:300px}
.barra-tabela{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:14px 0 10px}
.barra-tabela input{flex:1;min-width:220px;padding:10px 12px;border-radius:10px;border:1px solid var(--line);background:var(--surface);color:var(--text);font:inherit}
.tabela-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:14px;background:var(--surface)}
table.ips{width:100%;border-collapse:collapse;font-size:.9rem}
table.ips th,table.ips td{padding:9px 12px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
table.ips th:first-child,table.ips td:first-child,table.ips th:nth-child(2),table.ips td:nth-child(2){text-align:left}
table.ips td:first-child{white-space:normal;min-width:200px}
table.ips th{cursor:pointer;user-select:none;color:var(--muted);font-weight:600;position:sticky;top:0;background:var(--surface)}
table.ips th[aria-sort]{color:var(--accent)}
table.ips tr:last-child td{border-bottom:0}
.alerta{display:inline-block;font-size:.74rem;padding:2px 8px;border-radius:999px;background:var(--accent-2);color:var(--accent);margin:2px 0 0 4px}
.nc{color:var(--muted);font-size:.8rem}
#g-alertas{height:340px}
.rk{display:grid;grid-template-columns:26px minmax(0,1.3fr) minmax(0,1fr) 64px 46px 50px 62px;align-items:center;gap:10px;padding:7px 4px;border-bottom:1px solid var(--line);font-size:.92rem}
.rk .n{text-align:center;color:var(--muted);font-weight:600}.rk.lider .n{color:var(--accent)}
.rk .nm{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rk .t{height:9px;border-radius:4px;background:color-mix(in srgb,var(--muted) 18%,transparent);overflow:hidden}
.rk .f{height:100%;border-radius:4px;background:color-mix(in srgb,var(--muted) 55%,transparent)}.rk.lider .f{background:var(--accent)}
.rk.resto{color:var(--muted)}.rk.resto .f{background:color-mix(in srgb,var(--muted) 28%,transparent)}
.rk .v{text-align:right;font-weight:600;font-variant-numeric:tabular-nums}.rk .p{text-align:right;color:var(--muted);font-size:.84rem;font-variant-numeric:tabular-nums}
.rk.cab{font-size:.76rem;color:var(--muted);border-bottom-color:color-mix(in srgb,var(--muted) 50%,transparent)}.rk.cab span:nth-child(n+4){text-align:right}
.rk .c{text-align:right;font-size:.84rem;font-variant-numeric:tabular-nums}.rk .c.up{color:#1D7A46}.rk .c.dn{color:#B3261E}
@media (prefers-color-scheme:dark){.rk .c.up{color:#5CC98A}.rk .c.dn{color:#F08A80}}
@media(max-width:640px){.rk{grid-template-columns:22px minmax(0,1fr) 58px 42px 46px 54px}.rk .t{display:none}}
#ranking{margin:8px 0 10px}
.grafico .var{font-size:.84rem;color:var(--text)}
@media(max-width:640px){.graficos{grid-template-columns:1fr}.grafico .plot{height:260px}.grafico #g-alertas{height:380px}}
</style>
</head>
<body>
<nav><div class="wrap"><b><a href="index.html">Roberto Fogaça</a></b>
<div class="links"><a href="index.html#sobre">Sobre</a><a href="index.html#cases">Cases</a><details class="dd atual"><summary>Projetos</summary><div class="submenu"><a href="index.html#projetos">Todos os projetos<small>Visão geral na página inicial</small></a><a href="painel.html" aria-current="page">Painel das instituições de pagamento<small>Dados do Banco Central, atualizado toda semana</small></a><a href="https://github.com/robertofogaca-fin/capital_risk_br" target="_blank" rel="noopener">CapitalRiskBR ↗<small>Capital regulatório e Basileia III</small></a><a href="https://github.com/robertofogaca-fin/accounting-risk-analytics" target="_blank" rel="noopener">Accounting Risk Analytics ↗<small>Anomalias em lançamentos contábeis</small></a><a href="https://github.com/robertofogaca-fin/conciliador-sap" target="_blank" rel="noopener">Conciliador bancário ↗<small>Razão SAP x extrato</small></a></div></details><a href="index.html#competencias">Competências</a><a href="index.html#trajetoria">Trajetória</a><a href="artigos.html">Artigos</a><a href="materiais.html">Materiais</a><a href="index.html#contato">Contato</a></div></div></nav>
<script>document.addEventListener("click",function(e){document.querySelectorAll("details.dd[open]").forEach(function(d){if(!d.contains(e.target))d.removeAttribute("open")})})</script>

<header class="hero compact"><div class="wrap">
<div class="kicker">Painel · dados públicos do Banco Central</div>
<h1>Saúde financeira das <em>instituições de pagamento</em>.</h1>
<p class="lead">Solidez, rentabilidade e crescimento dos conglomerados liderados por instituições de pagamento, a partir do IF.data. Dados até a data-base <b id="h-ultima"></b>.</p>
<div class="btns"><a class="btn" href="__URL_APP__" target="_blank" rel="noopener">Versão interativa completa ↗</a><a class="btn ghost" href="downloads/panorama_ips___ANOMES__.pdf" download>Relatório do trimestre (PDF)</a><a class="btn ghost" href="__URL_GITHUB__" target="_blank" rel="noopener">Código no GitHub ↗</a></div>
</div></header>

<section><div class="wrap">
<div class="eyebrow">Panorama</div>
<h2>O segmento em <span id="t-ultima"></span></h2>
<div class="kpis" id="kpis"></div>
<div class="graficos">
  <div class="grafico"><h3>Quem são as 10 maiores</h3><p>Ativo total em R$ bilhões, participação no segmento, participação acumulada e crescimento do ativo em 12 meses</p><div id="ranking" translate="no"></div></div>
</div>
<div class="graficos">
  <div class="grafico"><h3>Ativo total do segmento</h3><p>Soma dos conglomerados liderados por IPs, em R$ bilhões<br><span class="var" id="v-ativo"></span></p><div class="plot" id="g-ativo"></div></div>
  <div class="grafico"><h3>Solidez e rentabilidade</h3><p>Medianas do segmento: Índice de Basileia e ROE de 12 meses</p><div class="plot" id="g-medianas"></div></div>
  <div class="grafico"><h3>Concentração ao longo do tempo</h3><p>Participação dos 5 maiores no ativo do segmento</p><div class="plot" id="g-top5"></div></div>
  <div class="grafico"><h3>Alertas ao longo do tempo</h3><p>Número de conglomerados em cada situação</p><div class="plot" id="g-alertas"></div></div>
  <div class="grafico"><h3>Saldo de contas pré-pagas</h3><p>Soma do segmento, em R$ bilhões<br><span class="var" id="v-conta"></span></p><div class="plot" id="g-conta"></div></div>
</div>
</div></section>

<section class="alt"><div class="wrap">
<div class="eyebrow">Instituições</div>
<h2>Todos os conglomerados em <span class="t-ultima2"></span></h2>
<p style="max-width:700px;color:var(--muted)">Clique no nome da coluna para ordenar. Basileia acima de 100% acontece quando o ativo ponderado pelo risco é quase nulo: o número é verdadeiro, mas não comparável. O histórico de cada instituição está na <a href="__URL_APP__" target="_blank" rel="noopener">versão interativa</a>.</p>
<div class="barra-tabela"><input id="busca" type="search" placeholder="Buscar instituição" aria-label="Buscar instituição"><button class="btn small outline" id="mais" type="button">Mostrar todas</button></div>
<div class="tabela-wrap"><table class="ips"><thead><tr>
<th data-k="nome">Instituição</th><th data-k="seg">Segmento</th><th data-k="ativo">Ativo</th><th data-k="pl">Patrimônio líquido</th>
<th data-k="basileia">Basileia</th><th data-k="roe">ROE 12m</th><th data-k="cresc">Cresc. ativo 12m</th><th data-k="lucro">Lucro 12m</th><th data-k="conta">Contas pré-pagas</th><th data-k="cob_min">Cobertura (mín.–máx.)</th>
</tr></thead><tbody id="linhas"></tbody></table></div>
</div></section>

<section><div class="wrap">
<div class="eyebrow">Metodologia</div>
<h2>Como os números são construídos</h2>
<div class="prose" style="max-width:760px">
<p><b>Universo.</b> Só entram as instituições de pagamento autorizadas, ativas e que lideram o próprio conglomerado prudencial. As que fazem parte de grupos bancários ficam de fora, porque o Índice de Basileia delas é o do banco.</p>
<p><b>Lucro.</b> O IF.data publica o lucro acumulado no semestre. O painel converte para trimestre antes de somar os 12 meses, senão o ROE sairia errado.</p>
<p><b>Medianas.</b> Os comparativos usam mediana, e não média, para que instituições muito pequenas ou com Basileia não comparável não distorçam o segmento.</p>
<p><b>Saldo de contas pré-pagas.</b> Saldo que os clientes mantêm em contas de pagamento pré-pagas (conta COSIF 4193000009, no Passivo). Pela Resolução BCB 80/2021, esse saldo precisa estar depositado no Banco Central ou aplicado em títulos públicos federais.</p>
<p><b>Cobertura do saldo pré-pago.</b> Vem do balancete COSIF individual da IP líder, publicado pelo Banco Central. A cobertura mínima usa só as contas específicas da norma (depósito de moeda eletrônica no BCB e títulos vinculados). A máxima soma as compromissadas, que a norma admite sob condições, mas que o balancete não separa do restante da liquidez da IP. O saldo da Conta PI não conta para a exigência e fica fora das duas leituras. O alerta aparece só quando nem a leitura máxima chega a 95%: a folga absorve o descompasso entre o saldo do último dia do mês e a alocação dos recursos. É uma leitura do balancete, e não uma verificação de cumprimento da norma.</p>
<p><b>Atualização.</b> Uma rotina automática busca novas publicações do IF.data toda semana e só atualiza os dados depois de checagens de qualidade.</p>
</div>
<p class="note" id="rodape"></p>
<p class="note">Fonte: Banco Central do Brasil, IF.data e balancetes COSIF (dados abertos, licença ODbL). Painel educacional, com dados públicos. Não é recomendação de investimento nem avaliação de risco de nenhuma instituição.</p>
</div></section>

<footer><div class="wrap">© 2026 Roberto Fogaça · <a href="artigos.html">Artigos</a> · <a href="materiais.html">Materiais</a></div></footer>

<script src="https://cdn.plot.ly/plotly-basic-2.35.2.min.js" charset="utf-8"></script>
<script>
const D = __DADOS__;
const S = D.serie, ult = S[S.length - 1];
const nf = (v, c = 1) => v.toLocaleString('pt-BR', {minimumFractionDigits: c, maximumFractionDigits: c});
const pct = v => v == null ? '–' : nf(v * 100) + '%';
const brl = v => {
  if (v == null) return '–';
  for (const [d, s] of [[1e9, 'bi'], [1e6, 'mi'], [1e3, 'mil']]) if (Math.abs(v) >= d) return 'R$ ' + nf(v / d) + ' ' + s;
  return 'R$ ' + nf(v, 0);
};

document.getElementById('h-ultima').textContent = D.meta.ultima;
document.getElementById('t-ultima').textContent = D.meta.ultima;
document.querySelector('.t-ultima2').textContent = D.meta.ultima;
document.getElementById('rodape').textContent =
  `Dados de ${D.meta.primeira} a ${D.meta.ultima} · atualizados em ${D.meta.atualizado}.`;

// Indicadores principais
const kpis = [
  [ult.n, 'conglomerados liderados por IPs', true],
  [brl(ult.ativo), 'de ativo total', false],
  [pct(ult.basileia), 'Índice de Basileia mediano', false],
  [pct(ult.roe), 'ROE mediano em 12 meses', false],
  [pct(ult.top5), 'do ativo com os 5 maiores', false],
  [ult.prejuizo ?? '–', 'com prejuízo em 12 meses', false],
];
document.getElementById('kpis').innerHTML = kpis.map(([v, t, d]) =>
  `<div class="kpi"><b class="${d ? 'destaque' : ''}">${v}</b><span>${t}</span></div>`).join('');

// Quem são as maiores: ranking com participação, acumulado (mostra a concentração) e
// crescimento em 12 meses. Percentuais sobre o ativo de todo o segmento, e não só das 10 maiores
const esc = t => String(t).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const ordenadas = D.tabela.filter(t => t.ativo != null).sort((a, b) => b.ativo - a.ativo);
const totalAtivo = ordenadas.reduce((s, t) => s + t.ativo, 0);
const maiores = ordenadas.slice(0, 10).map(t => ({nome: t.nome, v: t.ativo, c: t.cresc}));
if (ordenadas.length > 10) maiores.push({nome: `Outras ${ordenadas.length - 10} IPs`, v: totalAtivo - maiores.reduce((s, t) => s + t.v, 0), resto: true});
const parte = v => Math.round(v / totalAtivo * 100) + '%';
const cresc = c => c == null ? '<span class="c">–</span>' :
  `<span class="c ${c >= 0 ? 'up' : 'dn'}">${c >= 0 ? '+' : ''}${Math.round(c * 100)}%</span>`;
let acum = 0;
document.getElementById('ranking').innerHTML =
  '<div class="rk cab"><span></span><span>Instituição</span><span class="t" style="background:none"></span>' +
  '<span>Ativo</span><span>% seg.</span><span>Acum.</span><span>12 meses</span></div>' +
  maiores.map((t, i) => {
    acum += t.v;
    return `<div class="rk${i === 0 ? ' lider' : ''}${t.resto ? ' resto' : ''}"><span class="n">${t.resto ? '' : i + 1}</span>` +
      `<span class="nm" title="${esc(t.nome)}">${esc(t.nome)}</span><div class="t"><div class="f" style="width:${Math.min(100, Math.max(0.5, t.v / maiores[0].v * 100)).toFixed(1)}%"></div></div>` +
      `<span class="v">${nf(t.v / 1e9)}</span><span class="p">${parte(t.v)}</span><span class="p">${t.resto ? '100%' : parte(acum)}</span>` +
      (t.resto ? '<span></span>' : cresc(t.c)) + '</div>';
  }).join('');

// Gráficos: cores lidas do CSS do site (acompanham o modo claro e escuro)
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
function desenhar() {
  const cor = {acc: css('--accent'), txt: css('--text'), muted: css('--muted'), line: css('--line')};
  const tri = d => `${+d.slice(0, 2) / 3}T${d.slice(-2)}`;   // 06/2026 -> 2T26
  const x = S.map(s => tri(s.data));
  const base = (yfmt, extra = {}) => ({
    margin: {l: 52, r: 12, t: 14, b: 36}, paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
    font: {family: 'Arial, sans-serif', size: 12, color: cor.muted},
    xaxis: {type: 'category', gridcolor: 'rgba(0,0,0,0)', tickangle: 'auto', linecolor: cor.line},
    yaxis: {gridcolor: cor.line, zerolinecolor: cor.line, tickformat: yfmt, rangemode: 'tozero'},
    legend: {orientation: 'h', y: 1.12, x: 0}, hovermode: 'x unified', separators: ',.', ...extra,
  });
  const cfg = {displayModeBar: false, responsive: true};
  // barras por trimestre no modelo do painel: anteriores em cinza, último em laranja,
  // valor em cima de cada barra e, no subtítulo, a variação contra o mesmo trimestre do ano anterior
  const barras = (id, pts, campo) => {
    const xs = pts.map(s => tri(s.data)), ys = pts.map(s => s[campo] / 1e9);
    const n = ys.length - 1;
    Plotly.react('g-' + id, [{x: xs, y: ys, type: 'bar',
      marker: {color: ys.map((_, i) => i === n ? cor.acc : cor.muted), opacity: ys.map((_, i) => i === n ? 1 : .45)},
      text: ys.map(v => nf(v, v < 100 ? 1 : 0)), textposition: 'outside', cliponaxis: false,
      textfont: {size: 10, color: cor.txt}, hovertemplate: 'R$ %{y:,.1f} bi<extra></extra>'}],
      base(',.0f', {xaxis: {type: 'category', gridcolor: 'rgba(0,0,0,0)', tickangle: 'auto', linecolor: cor.line},
                    margin: {l: 44, r: 8, t: 22, b: 36}}), cfg);
    const ult = pts[n], ant = pts.find(s => s.data.slice(0, 3) === ult.data.slice(0, 3) && +s.data.slice(-4) === +ult.data.slice(-4) - 1);
    let txt = `${tri(ult.data)}: ${brl(ult[campo])}`;
    if (ant && ant[campo] > 0) {
      const v = ult[campo] / ant[campo] - 1;
      txt += ` · ${v >= 0 ? '+' : ''}${nf(v * 100)}% contra o ${tri(ant.data)}`;
    }
    document.getElementById('v-' + id).textContent = txt;
  };
  barras('ativo', S, 'ativo');
  Plotly.react('g-medianas', [
    {x, y: S.map(s => s.basileia), name: 'Basileia', mode: 'lines+markers', line: {color: cor.acc, width: 3}, hovertemplate: '%{y:.1%}'},
    {x, y: S.map(s => s.roe), name: 'ROE 12m', mode: 'lines+markers', line: {color: cor.txt, width: 2}, hovertemplate: '%{y:.1%}'},
  ], base('.0%'), cfg);
  Plotly.react('g-top5', [{x, y: S.map(s => s.top5), mode: 'lines+markers', line: {color: cor.acc, width: 3},
    hovertemplate: '%{y:.1%}<extra></extra>'}], base('.0%', {yaxis: {gridcolor: cor.line, tickformat: '.0%', range: [0, 1]}}), cfg);
  Plotly.react('g-alertas', [
    {x, y: S.map(s => s.prejuizo), name: 'Prejuízo em 12 meses', mode: 'lines+markers', line: {color: cor.acc, width: 3}},
    {x, y: S.map(s => s.quedas), name: 'Basileia em queda por 3 trimestres', mode: 'lines+markers', line: {color: cor.txt, width: 2}},
    {x, y: S.map(s => s.pl_neg), name: 'PL negativo', mode: 'lines+markers', line: {color: cor.muted, width: 2}},
  ], base(',d', {margin: {l: 52, r: 12, t: 84, b: 36}, legend: {orientation: 'h', y: 1.42, x: 0}}), cfg);
  barras('conta', S.filter(s => s.conta != null), 'conta');
}
if (window.Plotly) desenhar();
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => window.Plotly && desenhar());

// Tabela com busca e ordenação
let chave = 'ativo', desc = true, todas = false;
const corpo = document.getElementById('linhas'), busca = document.getElementById('busca');
function linhas() {
  const q = busca.value.trim().toLowerCase();
  let r = D.tabela.filter(t => !q || t.nome.toLowerCase().includes(q));
  r.sort((a, b) => {
    const va = a[chave], vb = b[chave];
    if (va == null) return 1; if (vb == null) return -1;
    const c = typeof va === 'string' ? va.localeCompare(vb, 'pt-BR') : va - vb;
    return desc ? -c : c;
  });
  const n = r.length;
  if (!todas && !q) r = r.slice(0, 20);
  corpo.innerHTML = r.map(t => `<tr>
    <td>${t.nome}${t.alertas.map(a => `<span class="alerta">${a}</span>`).join('')}</td><td>${t.seg ?? '–'}</td>
    <td>${brl(t.ativo)}</td><td>${brl(t.pl)}</td>
    <td>${t.nc ? '<span class="nc">não comparável</span>' : pct(t.basileia)}</td>
    <td>${pct(t.roe)}</td><td>${pct(t.cresc)}</td><td>${brl(t.lucro)}</td><td>${brl(t.conta)}</td>
    <td>${t.cob_min == null ? '–' : pct(t.cob_min) + ' – ' + (t.cob_max > 2 ? 'acima de 200%' : pct(t.cob_max))}</td></tr>`).join('');
  const bt = document.getElementById('mais');
  bt.style.display = q ? 'none' : '';
  bt.textContent = todas ? 'Mostrar só as 20 maiores' : `Mostrar todas (${n})`;
  document.querySelectorAll('table.ips th').forEach(th =>
    th.dataset.k === chave ? th.setAttribute('aria-sort', desc ? 'descending' : 'ascending') : th.removeAttribute('aria-sort'));
}
document.querySelectorAll('table.ips th').forEach(th => th.addEventListener('click', () => {
  desc = th.dataset.k === chave ? !desc : !['nome', 'seg'].includes(th.dataset.k);
  chave = th.dataset.k; linhas();
}));
busca.addEventListener('input', linhas);
document.getElementById('mais').addEventListener('click', () => { todas = !todas; linhas(); });
linhas();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
