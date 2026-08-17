<script setup>
import { computed, onMounted, ref } from "vue";
import { addHolding, getHistory, listPortfolio, removeHolding, runBacktest } from "./api";

const ticker = ref("FIQE3");
const quantity = ref("");
const averagePrice = ref("");
const rows = ref([]);
const selected = ref(null);
const history = ref([]);
const backtest = ref(null);
const loading = ref(false);
const error = ref("");

const selectedAnalysis = computed(() => selected.value?.analysis || null);

onMounted(loadPortfolio);

async function loadPortfolio() {
  loading.value = true;
  error.value = "";
  try {
    rows.value = await listPortfolio();
    if (selected.value) {
      selected.value = rows.value.find((r) => r.ticker === selected.value.ticker) || rows.value[0] || null;
    }
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
}

async function onAdd() {
  loading.value = true;
  error.value = "";
  try {
    const payload = { ticker: ticker.value.trim().toUpperCase() };
    if (quantity.value) payload.quantity = Number(quantity.value);
    if (averagePrice.value) payload.average_price = Number(String(averagePrice.value).replace(",", "."));
    const created = await addHolding(payload);
    const others = rows.value.filter((r) => r.ticker !== created.ticker);
    rows.value = [...others, created];
    await selectRow(created);
    ticker.value = "";
    quantity.value = "";
    averagePrice.value = "";
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
}

async function onRemove(row, event) {
  event.stopPropagation();
  loading.value = true;
  error.value = "";
  try {
    await removeHolding(row.ticker);
    rows.value = rows.value.filter((r) => r.ticker !== row.ticker);
    if (selected.value?.ticker === row.ticker) {
      selected.value = rows.value[0] || null;
      history.value = [];
      backtest.value = null;
    }
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
}

async function selectRow(row) {
  selected.value = row;
  backtest.value = null;
  if (!row?.ticker) return;
  try {
    history.value = await getHistory(row.ticker);
  } catch {
    history.value = [];
  }
}

async function onBacktest() {
  if (!selected.value) return;
  loading.value = true;
  error.value = "";
  try {
    backtest.value = await runBacktest(selected.value.ticker);
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
}

function money(value) {
  if (value === null || value === undefined) return "—";
  return value.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function pct(value) {
  if (value === null || value === undefined) return "—";
  const sign = value >= 0 ? "+" : "";
  return `${sign}${(value * 100).toFixed(1)}%`;
}

function sourceLabel(analysis) {
  if (!analysis) return "";
  const parts = [];
  parts.push(`Dados atualizados em: ${analysis.data_updated_at_label}`);
  if (analysis.quote.is_stale) parts.push("dados desatualizados");
  if (analysis.using_cache) parts.push("cache");
  if (analysis.using_historical_fallback) parts.push("histórico local");
  parts.push(`fonte: ${analysis.quote.provider}`);
  return parts.join(" · ");
}

function sparkPoints(series, width, height) {
  if (!series.length) return "";
  const min = Math.min(...series);
  const max = Math.max(...series);
  const span = max - min || 1;
  return series
    .map((value, i) => {
      const x = (i / Math.max(series.length - 1, 1)) * width;
      const y = height - ((value - min) / span) * height;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

const buyLine = computed(() => sparkPoints(history.value.map((p) => p.buy_score), 320, 80));
const sellLine = computed(() => sparkPoints(history.value.map((p) => p.sell_score), 320, 80));
const priceLine = computed(() => sparkPoints(history.value.map((p) => p.price), 320, 80));
</script>

<template>
  <header>
    <h1>Análise tática de momentum</h1>
    <p class="lede">
      Scores de compra e venda descrevem condições estatísticas da cotação, das médias e da posição.
      Não são previsão de preço nem recomendação financeira.
    </p>
  </header>

  <form class="row" @submit.prevent="onAdd">
    <label>
      Ticker
      <input v-model="ticker" placeholder="FIQE3" maxlength="10" required />
    </label>
    <label>
      Quantidade (opcional)
      <input v-model="quantity" type="number" min="0" step="1" />
    </label>
    <label>
      Preço médio real (opcional)
      <input v-model="averagePrice" placeholder="3,70" />
    </label>
    <button type="submit" :disabled="loading">Adicionar à carteira</button>
    <button class="ghost" type="button" :disabled="loading" @click="loadPortfolio">Atualizar</button>
  </form>

  <p v-if="error" class="error">{{ error }}</p>
  <p v-if="loading" class="muted">Carregando dados de mercado…</p>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>Ativo</th>
          <th>Preço</th>
          <th>PM</th>
          <th>vs PM</th>
          <th>BUY</th>
          <th>SELL</th>
          <th>Momentum</th>
          <th>Tendência</th>
          <th>Dados</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="!rows.length">
          <td colspan="10" class="muted">Nenhum ativo na carteira. Informe um ticker e adicione.</td>
        </tr>
        <tr
          v-for="row in rows"
          :key="row.ticker"
          class="clickable"
          :class="{ selected: selected?.ticker === row.ticker }"
          @click="selectRow(row)"
        >
          <td>{{ row.ticker }}</td>
          <template v-if="row.analysis">
            <td>{{ money(row.analysis.quote.price) }}</td>
            <td>{{ money(row.analysis.position.average_price) }}</td>
            <td>{{ pct(row.analysis.position.distance_from_avg) }}</td>
            <td>{{ row.analysis.buy.score.toFixed(0) }}/100</td>
            <td>{{ row.analysis.sell.score.toFixed(0) }}/100</td>
            <td>{{ row.analysis.momentum.momentum_label }}</td>
            <td>{{ row.analysis.momentum.trend_label }}</td>
            <td>
              <span class="badge" :class="{ stale: row.analysis.quote.is_stale, cache: row.analysis.using_cache }">
                {{ row.analysis.data_updated_at_label }}
                <template v-if="row.analysis.quote.is_stale"> · atrasado</template>
                <template v-else-if="row.analysis.using_cache"> · cache</template>
                <template v-else-if="row.analysis.using_historical_fallback"> · histórico</template>
              </span>
            </td>
          </template>
          <template v-else>
            <td colspan="8" class="error">{{ row.error }}</td>
          </template>
          <td>
            <button class="ghost" type="button" @click="onRemove(row, $event)">Remover</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>

  <section v-if="selectedAnalysis" class="grid">
    <article class="card">
      <h2>{{ selectedAnalysis.ticker }}</h2>
      <p class="muted">{{ sourceLabel(selectedAnalysis) }}</p>
      <div class="metrics">
        <div class="metric">
          <div class="k">Preço</div>
          <div class="v">{{ money(selectedAnalysis.quote.price) }}</div>
        </div>
        <div class="metric">
          <div class="k">PM</div>
          <div class="v">{{ money(selectedAnalysis.position.average_price) }}</div>
        </div>
        <div class="metric">
          <div class="k">Retorno sobre PM</div>
          <div class="v">{{ pct(selectedAnalysis.position.distance_from_avg) }}</div>
        </div>
        <div class="metric">
          <div class="k">BUY SCORE</div>
          <div class="v">{{ selectedAnalysis.buy.score.toFixed(0) }}<small>/100</small></div>
        </div>
        <div class="metric">
          <div class="k">SELL SCORE</div>
          <div class="v">{{ selectedAnalysis.sell.score.toFixed(0) }}<small>/100</small></div>
        </div>
        <div class="metric">
          <div class="k">Ação tática</div>
          <div class="v" style="font-size:18px">{{ selectedAnalysis.recommendation.action }}</div>
        </div>
      </div>
      <p>
        <strong>Momentum</strong> {{ selectedAnalysis.momentum.momentum_label }} ·
        <strong>Tendência</strong> {{ selectedAnalysis.momentum.trend_label }} ·
        <strong>Extensão</strong> {{ selectedAnalysis.momentum.extension_label }} ·
        <strong>Drawdown</strong> {{ pct(selectedAnalysis.cycle.drawdown_from_high) }}
      </p>
      <p>
        MM120 {{ money(selectedAnalysis.technical.moving_averages.mm120?.value) }}
        ({{ pct(selectedAnalysis.technical.moving_averages.mm120?.distance_pct) }})
      </p>
      <h3>Interpretação</h3>
      <p>{{ selectedAnalysis.sell.interpretation }}</p>
      <p>{{ selectedAnalysis.buy.interpretation }}</p>
      <p class="action">{{ selectedAnalysis.recommendation.action }}</p>
      <ul class="factors">
        <li v-for="reason in selectedAnalysis.recommendation.reasons" :key="reason">{{ reason }}</li>
      </ul>
      <p v-if="selectedAnalysis.position.has_position" class="muted">
        Quantidade {{ selectedAnalysis.position.quantity }} ·
        core {{ selectedAnalysis.position.core_quantity.toFixed(0) }} ·
        tática {{ selectedAnalysis.position.tactical_quantity.toFixed(0) }} ·
        máx. venda {{ selectedAnalysis.position.max_sellable.toFixed(0) }}
        <template v-if="selectedAnalysis.recommendation.scaled_sell_quantity">
          · parcela sugerida {{ selectedAnalysis.recommendation.scaled_sell_quantity }}
        </template>
      </p>
    </article>

    <article class="card">
      <h2>Fatores</h2>
      <h3>SELL {{ selectedAnalysis.sell.score.toFixed(0) }}/100 — {{ selectedAnalysis.sell.band }}</h3>
      <ul class="factors">
        <li v-for="f in selectedAnalysis.sell.factors" :key="'s'+f.key">
          {{ f.detail }} ({{ f.contribution.toFixed(1) }} pts)
        </li>
      </ul>
      <h3>BUY {{ selectedAnalysis.buy.score.toFixed(0) }}/100 — {{ selectedAnalysis.buy.band }}</h3>
      <ul class="factors">
        <li v-for="f in selectedAnalysis.buy.factors" :key="'b'+f.key">
          {{ f.detail }} ({{ f.contribution.toFixed(1) }} pts)
        </li>
      </ul>
      <p v-if="selectedAnalysis.fundamentals" class="muted">
        Contexto fundamental (não substitui o momentum):
        P/L {{ selectedAnalysis.fundamentals.pe ?? "n/d" }} ·
        ROE {{ pct(selectedAnalysis.fundamentals.roe) }} ·
        DY {{ pct(selectedAnalysis.fundamentals.dividend_yield) }}
      </p>
      <h3>Histórico de scores</h3>
      <svg v-if="history.length > 1" class="chart" viewBox="0 0 320 80" role="img" aria-label="Histórico de scores e preço">
        <polyline fill="none" stroke="#1c1916" stroke-width="1.2" :points="priceLine" />
        <polyline fill="none" stroke="#1f4d3a" stroke-width="1.4" :points="buyLine" />
        <polyline fill="none" stroke="#8a4b12" stroke-width="1.4" :points="sellLine" />
      </svg>
      <p class="muted">Preto: preço (normalizado no recorte). Verde: BUY. Marrom: SELL.</p>
      <button type="button" :disabled="loading" @click="onBacktest">Rodar backtest</button>
      <div v-if="backtest">
        <p class="muted">{{ backtest.start }} → {{ backtest.end }}</p>
        <table>
          <thead>
            <tr>
              <th>Estratégia</th>
              <th>Final</th>
              <th>Retorno</th>
              <th>Ops</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in backtest.strategies" :key="s.strategy">
              <td>{{ s.strategy }}</td>
              <td>{{ money(s.final_equity) }}</td>
              <td>{{ pct(s.total_return) }}</td>
              <td>{{ s.trades }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </article>
  </section>

  <p class="disclaimer">
    Ferramenta de análise quantitativa. Não constitui recomendação de investimento, oferta ou solicitação.
    {{ selectedAnalysis?.recommendation.disclaimer }}
  </p>
</template>
