const headers = { "Content-Type": "application/json" };

async function parse(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || data.message || "Falha na requisição");
  }
  return data;
}

export function listPortfolio() {
  return fetch("/api/portfolio").then(parse);
}

export function addHolding(payload) {
  return fetch("/api/portfolio", {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  }).then(parse);
}

export function removeHolding(ticker) {
  return fetch(`/api/portfolio/${encodeURIComponent(ticker)}`, { method: "DELETE" }).then(parse);
}

export function getAnalysis(ticker) {
  return fetch(`/api/analysis/${encodeURIComponent(ticker)}`).then(parse);
}

export function getHistory(ticker) {
  return fetch(`/api/analysis/${encodeURIComponent(ticker)}/history`).then(parse);
}

export function runBacktest(ticker) {
  return fetch(`/api/backtest/${encodeURIComponent(ticker)}`, { method: "POST" }).then(parse);
}
