# AegisTwin — Supply Chain Digital Twin: Architecture & Execution Plan

## 1. Vision & Core Innovation
**AegisTwin** is an interactive Supply Chain Digital Twin that models an end-to-end fulfillment network and simulates how disruptions propagate across inventory, logistics, and financials.

**Key Innovation:** Instead of merely reporting historical or current supply chain KPIs, AegisTwin provides a **Future Operational Decision Lab** that runs side-by-side 30-day comparative simulations (**Baseline** vs. **Stressed Unmitigated** vs. **Mitigated with Proactive Decisions**) to quantify **Financial Losses Avoided (\$)**, **Fill Rate Improvement (%)**, **Stockout Units Prevented**, and **Bottlenecks Resolved** before committing to operational changes.

---

## 2. Network Topology & Data Model
Implemented in `simulation/data_gen.py` with deterministic seeded generation (`seed=42`):

| Entity | Count | Details |
| :--- | :---: | :--- |
| **Warehouses** | **3** | `WH-EAST` (Newark, NJ), `WH-CENTRAL` (Dallas, TX), `WH-WEST` (Reno, NV) — each with max unit capacity, daily outbound throughput cap, holding cost/unit/day, and `Operational` / `Unavailable` status. |
| **Suppliers** | **20** | `SUP-01`–`SUP-20` across APAC, EMEA, NA, and LATAM — with base lead time (3–14d), reliability score, cost multiplier, daily capacity, single-source SKU count, and dynamic **Supplier Risk Score (0–100)**. |
| **Products (SKUs)** | **100** | `SKU-001`–`SKU-100` across 5 categories (*Electronics*, *Industrial Components*, *Packaging*, *Raw Materials*, *Finished Goods*) — with unit cost/margin, daily demand, safety stock, reorder point, reorder quantity, criticality, and primary/backup supplier mappings (~30% single-sourced). |
| **Distribution Locations** | **8** | `DC-NYC`, `DC-ATL`, `DC-MIA`, `DC-CHI`, `DC-HOU`, `DC-DEN`, `DC-LAX`, `DC-SEA` — mapped to primary and secondary warehouses with demand shares and base transport costs. |

---

## 3. Simulation Engine (`simulation/engine.py`)
### 3.1 Discrete-Time Daily Loop (`SupplyChainSimulator.step()`)
Each simulated day executes 5 stages:
1. **Inbound PO Arrivals**: Purchase orders reaching `arrival_day` replenish their target warehouse (or automatically redirect to the healthiest operational warehouse if the target is unavailable).
2. **Inter-Warehouse Rebalancing (Optional Decision)**: Transfers surplus inventory from well-stocked operational warehouses to depleted ones.
3. **Demand Fulfillment & Rerouting**: Realizes daily demand across all `8 DCs × 100 SKUs`. Fulfils from primary warehouse up to available stock and daily throughput cap; reroutes shortfalls to secondary/fallback operational warehouses (+45% freight surcharge); logs unfulfilled demand as stockouts (lost unit margin).
4. **Inventory Review & PO Replenishment**: Evaluates `inventory + on_order <= effective_reorder_point` and issues POs with supplier lead times, stochastic/disruption delays, and optional dual-sourcing or expedited freight.
5. **Risk, Bottleneck & Financial Aggregation**:
   - Updates dynamic **Supplier Risk Scores** based on geo-risk, single-source concentration, reliability, active delays, and demand pressure.
   - Detects **Bottlenecks** (Warehouse Outage, Throughput Saturation ≥ 90%, Critical Supplier Risk/Delay, SKU Depletion).
   - Tracks cumulative **Estimated Financial Losses** (Stockout Lost Margin + Rerouting Surcharges + Transport Cost Spikes + Expedited Freight Premiums).

### 3.2 Business Scenarios Supported
- **Supplier Delay**: Delay a specific supplier or all high-risk suppliers (Risk ≥ 60) by `N` days.
- **Demand Surge**: Scale network demand (e.g., **+30% demand increase**).
- **Transportation Cost Spike**: Apply freight cost multipliers (e.g., +25%, +45%).
- **Warehouse Unavailable**: Mark `WH-EAST`, `WH-CENTRAL`, or `WH-WEST` offline to trigger regional rerouting and throughput pressure.
- **Compound Crises**: Combine any or all 4 scenarios simultaneously.

### 3.3 Future Operational Decisions (`run_comparative_simulation`)
- **Safety Stock & Reorder Buffer (+35%)**: Raises reorder thresholds ahead of disruption.
- **Dual-Sourcing & Backup Supplier Activation**: Automatically switches POs to backup suppliers when primary delay ≥ 3 days or risk ≥ 65.
- **Dynamic Inter-Warehouse Rebalancing**: Pre-emptively balances stock across operational hubs.
- **Expedited Air Freight**: Cuts lead time by 50% for High-criticality SKUs at a 1.8x inbound freight premium.

---

## 4. Backend API (`app.py`)
Flask server (`http://127.0.0.1:5055`) exposing:
- `GET /` — Renders the Control Tower UI (`templates/index.html`).
- `GET /api/state` — Current live twin state (KPIs, warehouses, DCs, bottlenecks, telemetry, 30-day history).
- `POST /api/step` — Advance live simulation by `1..30` days.
- `POST /api/config` — Inject live demand, transport, or warehouse outage changes mid-run.
- `POST /api/reset` — Reset live twin back to Day 1.
- `GET /api/suppliers` — All 20 suppliers sorted by dynamic risk score.
- `GET /api/products` — All 100 SKUs with per-warehouse stock and status (`HEALTHY`, `LOW STOCK`, `STOCKOUT`).
- `POST /api/simulate-scenario` — Runs Baseline vs. Stressed vs. Mitigated horizon simulation for the Decision Lab.

---

## 5. Frontend Control Tower UI
- **Visual System (`static/css/twin.css`)**: Dark glassmorphic command-center aesthetic (`#050914` canvas, frosted-glass cards, `Space Grotesk` + `Inter` + `JetBrains Mono` typography, cyan/teal/amber/rose status tokens).
- **4 Workspace Views (`templates/index.html`, `static/js/app.js`)**:
  1. **Live Simulation**: KPI tiles, animated SVG end-to-end network topology map (4 supplier regions → 3 warehouses → 8 DCs), live disruption controls, warehouse capacity cards, Chart.js inventory/loss trajectory, bottlenecks table, DC fill rates, and live telemetry console.
  2. **Scenario & Decision Lab**: One-click scenario presets, custom disruption inputs, operational decision checkboxes, and comparative Chart.js loss curves + 30-day outcome matrix.
  3. **Supplier Risk (20)**: Sortable risk registry with risk tiers (`CRITICAL`, `ELEVATED`, `LOW`).
  4. **Product Inventory (100)**: Searchable and filterable SKU table across all 3 warehouses.

---

## 6. Running & Verification
```bash
cd C:\Users\Shlok\.gemini\antigravity\scratch\supply-chain-digital-twin
python app.py
# Open http://127.0.0.1:5055 in browser
```
