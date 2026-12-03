"""Discrete-time Supply Chain Digital Twin Simulation Engine.

Supports:
1. Live day-by-day stateful simulation (step, reset, live scenario injection).
2. Comparative 30-day what-if & operational decision simulation
   (Baseline vs Stressed vs Mitigated with future operational decisions).
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .data_gen import DistributionLocation, Product, Supplier, Warehouse, build_network


@dataclass
class SimulationConfig:
    horizon_days: int = 30
    demand_multiplier: float = 1.0
    transport_cost_multiplier: float = 1.0
    delayed_supplier_id: Optional[str] = None
    supplier_delay_days: int = 0
    unavailable_warehouse_id: Optional[str] = None
    # Operational Decisions (Mitigations)
    safety_stock_boost_pct: float = 0.0  # e.g. 0.30 for +30% buffer
    enable_dual_sourcing: bool = False
    enable_warehouse_rebalancing: bool = False
    enable_expedited_freight: bool = False

    @classmethod
    def from_dict(cls, data: dict) -> "SimulationConfig":
        return cls(
            horizon_days=int(data.get("horizon_days", 30)),
            demand_multiplier=float(data.get("demand_multiplier", 1.0)),
            transport_cost_multiplier=float(data.get("transport_cost_multiplier", 1.0)),
            delayed_supplier_id=data.get("delayed_supplier_id") or None,
            supplier_delay_days=int(data.get("supplier_delay_days", 0)),
            unavailable_warehouse_id=data.get("unavailable_warehouse_id") or None,
            safety_stock_boost_pct=float(data.get("safety_stock_boost_pct", 0.0)),
            enable_dual_sourcing=bool(data.get("enable_dual_sourcing", False)),
            enable_warehouse_rebalancing=bool(data.get("enable_warehouse_rebalancing", False)),
            enable_expedited_freight=bool(data.get("enable_expedited_freight", False)),
        )


@dataclass
class PurchaseOrder:
    po_id: str
    warehouse_id: str
    supplier_id: str
    sku: str
    qty: int
    order_day: int
    arrival_day: int
    expedited: bool = False


class SupplyChainSimulator:
    """Stateful day-by-day supply chain digital twin."""

    def __init__(self, seed: int = 42, config: Optional[SimulationConfig] = None):
        self.seed = seed
        self.config = config or SimulationConfig()
        self.reset(self.config)

    def reset(self, config: Optional[SimulationConfig] = None) -> None:
        if config is not None:
            self.config = config
        net = build_network(seed=self.seed)
        self.warehouses: List[Warehouse] = net["warehouses"]
        self.suppliers: List[Supplier] = net["suppliers"]
        self.products: List[Product] = net["products"]
        self.distribution_locations: List[DistributionLocation] = net["distribution_locations"]

        self.wh_map: Dict[str, Warehouse] = {w.id: w for w in self.warehouses}
        self.sup_map: Dict[str, Supplier] = {s.id: s for s in self.suppliers}
        self.prod_map: Dict[str, Product] = {p.sku: p for p in self.products}
        self.dc_map: Dict[str, DistributionLocation] = {d.id: d for d in self.distribution_locations}

        self.rng = random.Random(self.seed + 100)
        self.day: int = 0
        self.po_counter: int = 1
        self.open_pos: List[PurchaseOrder] = []

        # Cumulative metrics
        self.total_demand_units: int = 0
        self.total_fulfilled_units: int = 0
        self.total_stockout_units: int = 0
        self.total_rerouted_units: int = 0

        self.loss_stockout_margin: float = 0.0
        self.loss_rerouting_surcharge: float = 0.0
        self.loss_transport_spike: float = 0.0
        self.loss_expedite_cost: float = 0.0
        self.total_transport_cost: float = 0.0
        self.total_holding_cost: float = 0.0

        self.daily_history: List[dict] = []
        self.telemetry_events: List[dict] = []
        self.bottlenecks: List[dict] = []
        self.dc_status: Dict[str, dict] = {
            dc.id: {
                "id": dc.id,
                "name": dc.name,
                "region": dc.region,
                "primary_warehouse": dc.primary_warehouse_id,
                "demand_today": 0,
                "fulfilled_today": 0,
                "stockout_today": 0,
                "rerouted_today": 0,
                "fill_rate_pct": 100.0,
            }
            for dc in self.distribution_locations
        }

        self._apply_warehouse_availability()
        self._log_event("System", "Digital twin initialized: 3 warehouses, 20 suppliers, 100 SKUs, 8 DCs.")

    def _apply_warehouse_availability(self) -> None:
        for wh in self.warehouses:
            if self.config.unavailable_warehouse_id and wh.id == self.config.unavailable_warehouse_id:
                wh.status = "Unavailable"
            else:
                wh.status = "Operational"

    def _log_event(self, category: str, message: str, severity: str = "info") -> None:
        self.telemetry_events.append({
            "day": self.day,
            "category": category,
            "severity": severity,
            "message": message,
        })
        if len(self.telemetry_events) > 120:
            self.telemetry_events = self.telemetry_events[-120:]

    def update_config(self, new_config: SimulationConfig) -> None:
        """Apply live scenario/decision changes mid-simulation."""
        prev_unavail = self.config.unavailable_warehouse_id
        self.config = new_config
        self._apply_warehouse_availability()
        if new_config.unavailable_warehouse_id != prev_unavail:
            if new_config.unavailable_warehouse_id:
                self._log_event(
                    "Disruption",
                    f"Warehouse {new_config.unavailable_warehouse_id} marked UNAVAILABLE — rerouting active.",
                    "danger",
                )
            else:
                self._log_event("Recovery", "All 3 warehouses restored to Operational status.", "success")

    def step(self) -> dict:
        """Advance the digital twin by 1 simulated day."""
        self.day += 1
        self._apply_warehouse_availability()

        # 1. Receive arriving Purchase Orders
        arriving = [po for po in self.open_pos if po.arrival_day <= self.day]
        self.open_pos = [po for po in self.open_pos if po.arrival_day > self.day]
        for po in arriving:
            wh = self.wh_map[po.warehouse_id]
            if wh.status == "Operational":
                wh.inventory[po.sku] = wh.inventory.get(po.sku, 0) + po.qty
            else:
                # Redirect incoming PO to healthiest operational warehouse
                alt_wh = self._pick_healthiest_warehouse(exclude_id=wh.id)
                if alt_wh:
                    alt_wh.inventory[po.sku] = alt_wh.inventory.get(po.sku, 0) + po.qty

        # 2. Optional operational decision: Dynamic Warehouse Rebalancing
        if self.config.enable_warehouse_rebalancing:
            self._rebalance_warehouses()

        # 3. Fulfill daily demand across 8 Distribution Locations x 100 SKUs
        day_demand = 0
        day_fulfilled = 0
        day_stockout = 0
        day_rerouted = 0
        day_loss_stockout = 0.0
        day_loss_reroute = 0.0
        day_loss_transport_spike = 0.0
        day_transport_cost = 0.0

        wh_outbound_used: Dict[str, int] = {w.id: 0 for w in self.warehouses}

        for dc in self.distribution_locations:
            dc_demand = 0
            dc_fulfilled = 0
            dc_stockout = 0
            dc_rerouted = 0

            prim_wh = self.wh_map[dc.primary_warehouse_id]
            sec_wh = self.wh_map[dc.secondary_warehouse_id]
            # Third fallback warehouse if both primary and secondary are down/empty
            fallback_whs = [w for w in self.warehouses if w.id not in (prim_wh.id, sec_wh.id)]

            for prod in self.products:
                noise = self.rng.uniform(0.88, 1.12)
                sku_demand = max(1, int(round(prod.base_daily_demand * dc.demand_share * self.config.demand_multiplier * noise)))
                dc_demand += sku_demand
                remaining = sku_demand

                # Try primary warehouse
                if prim_wh.status == "Operational":
                    cap_left = max(0, prim_wh.daily_throughput_cap - wh_outbound_used[prim_wh.id])
                    avail = prim_wh.inventory.get(prod.sku, 0)
                    take = min(remaining, avail, cap_left)
                    if take > 0:
                        prim_wh.inventory[prod.sku] -= take
                        wh_outbound_used[prim_wh.id] += take
                        remaining -= take
                        dc_fulfilled += take
                        base_t = take * dc.base_transport_cost_per_unit
                        actual_t = base_t * self.config.transport_cost_multiplier
                        day_transport_cost += actual_t
                        day_loss_transport_spike += max(0.0, actual_t - base_t)

                # Reroute remaining to secondary or fallback operational warehouse
                if remaining > 0:
                    for alt_wh in [sec_wh] + fallback_whs:
                        if remaining <= 0:
                            break
                        if alt_wh.status != "Operational":
                            continue
                        cap_left = max(0, alt_wh.daily_throughput_cap - wh_outbound_used[alt_wh.id])
                        avail = alt_wh.inventory.get(prod.sku, 0)
                        take = min(remaining, avail, cap_left)
                        if take > 0:
                            alt_wh.inventory[prod.sku] -= take
                            wh_outbound_used[alt_wh.id] += take
                            remaining -= take
                            dc_fulfilled += take
                            dc_rerouted += take
                            # Rerouting incurs a 45% freight surcharge
                            base_t = take * dc.base_transport_cost_per_unit
                            reroute_t = base_t * 1.45 * self.config.transport_cost_multiplier
                            day_transport_cost += reroute_t
                            day_loss_reroute += (reroute_t - base_t * self.config.transport_cost_multiplier)
                            day_loss_transport_spike += max(0.0, base_t * (self.config.transport_cost_multiplier - 1.0))

                if remaining > 0:
                    dc_stockout += remaining
                    day_loss_stockout += remaining * prod.unit_margin

            day_demand += dc_demand
            day_fulfilled += dc_fulfilled
            day_stockout += dc_stockout
            day_rerouted += dc_rerouted

            self.dc_status[dc.id] = {
                "id": dc.id,
                "name": dc.name,
                "region": dc.region,
                "primary_warehouse": dc.primary_warehouse_id,
                "demand_today": dc_demand,
                "fulfilled_today": dc_fulfilled,
                "stockout_today": dc_stockout,
                "rerouted_today": dc_rerouted,
                "fill_rate_pct": round((dc_fulfilled / dc_demand) * 100, 1) if dc_demand else 100.0,
            }

        # 4. Holding cost & Reorder Evaluation
        day_holding = 0.0
        day_expedite = 0.0
        on_order_map: Dict[Tuple[str, str], int] = {}
        for po in self.open_pos:
            key = (po.warehouse_id, po.sku)
            on_order_map[key] = on_order_map.get(key, 0) + po.qty

        for wh in self.warehouses:
            day_holding += wh.total_units * wh.holding_cost_per_unit_day
            if wh.status != "Operational":
                continue

            for prod in self.products:
                current_inv = wh.inventory.get(prod.sku, 0)
                on_order = on_order_map.get((wh.id, prod.sku), 0)
                eff_rop = int(prod.reorder_point * (1.0 + self.config.safety_stock_boost_pct))
                # Scale reorder point proportionally if demand surge is active & buffer is enabled
                if self.config.safety_stock_boost_pct > 0 and self.config.demand_multiplier > 1.0:
                    eff_rop = int(eff_rop * (1.0 + (self.config.demand_multiplier - 1.0) * 0.5))

                if (current_inv + on_order) <= eff_rop:
                    sup_id = prod.primary_supplier_id
                    sup = self.sup_map[sup_id]
                    delay = self._get_supplier_delay(sup)

                    # Operational Decision: Dual-sourcing / Backup Supplier Activation
                    if self.config.enable_dual_sourcing and prod.backup_supplier_id:
                        if delay >= 3 or sup.risk_score >= 65.0:
                            sup_id = prod.backup_supplier_id
                            sup = self.sup_map[sup_id]
                            delay = self._get_supplier_delay(sup)

                    lead_time = sup.base_lead_time + delay
                    expedited = False
                    if self.config.enable_expedited_freight and prod.criticality == "High" and (delay > 0 or current_inv < prod.safety_stock):
                        lead_time = max(2, int(round(lead_time * 0.5)))
                        expedited = True
                        day_expedite += prod.reorder_qty * 1.35  # expedited air freight premium

                    qty = int(prod.reorder_qty * max(1.0, self.config.demand_multiplier * 0.85))
                    po = PurchaseOrder(
                        po_id=f"PO-{self.po_counter:05d}",
                        warehouse_id=wh.id,
                        supplier_id=sup_id,
                        sku=prod.sku,
                        qty=qty,
                        order_day=self.day,
                        arrival_day=self.day + lead_time,
                        expedited=expedited,
                    )
                    self.po_counter += 1
                    self.open_pos.append(po)
                    on_order_map[(wh.id, prod.sku)] = on_order + qty

        # 5. Update cumulative metrics & supplier risk scores
        self.total_demand_units += day_demand
        self.total_fulfilled_units += day_fulfilled
        self.total_stockout_units += day_stockout
        self.total_rerouted_units += day_rerouted

        self.loss_stockout_margin += day_loss_stockout
        self.loss_rerouting_surcharge += day_loss_reroute
        self.loss_transport_spike += day_loss_transport_spike
        self.loss_expedite_cost += day_expedite
        self.total_transport_cost += day_transport_cost
        self.total_holding_cost += day_holding

        self._update_supplier_risks()
        self._detect_bottlenecks(wh_outbound_used, day_stockout, day_rerouted)

        # Log notable events
        if day_stockout > 0 and (self.day == 1 or self.day % 3 == 0 or day_stockout > 800):
            self._log_event(
                "Stockout",
                f"Day {self.day}: {day_stockout:,} unfulfilled units (${day_loss_stockout:,.0f} lost margin).",
                "warning" if day_stockout < 1000 else "danger",
            )
        elif self.day % 5 == 0:
            fill = round((day_fulfilled / day_demand) * 100, 1) if day_demand else 100.0
            self._log_event("Simulation", f"Day {self.day}: Fill rate {fill}% | Open POs: {len(self.open_pos)}.", "info")

        snap = {
            "day": self.day,
            "demand": day_demand,
            "fulfilled": day_fulfilled,
            "stockout": day_stockout,
            "rerouted": day_rerouted,
            "fill_rate_pct": round((day_fulfilled / day_demand) * 100, 1) if day_demand else 100.0,
            "total_inventory": sum(w.total_units for w in self.warehouses),
            "daily_loss": round(day_loss_stockout + day_loss_reroute + day_loss_transport_spike + day_expedite, 2),
            "cumulative_loss": round(self.total_estimated_loss, 2),
        }
        self.daily_history.append(snap)
        return snap

    def _get_supplier_delay(self, sup: Supplier) -> int:
        delay = 0
        if self.config.delayed_supplier_id:
            if self.config.delayed_supplier_id == "ALL_HIGH_RISK" and sup.risk_score >= 60.0:
                delay += self.config.supplier_delay_days
            elif self.config.delayed_supplier_id == sup.id:
                delay += self.config.supplier_delay_days
        # Minor stochastic delay for unreliable suppliers
        if self.rng.random() > sup.reliability_score:
            delay += self.rng.randint(1, 3)
        return delay

    def _pick_healthiest_warehouse(self, exclude_id: str) -> Optional[Warehouse]:
        candidates = [w for w in self.warehouses if w.id != exclude_id and w.status == "Operational"]
        if not candidates:
            return None
        return min(candidates, key=lambda w: w.utilization_pct)

    def _rebalance_warehouses(self) -> None:
        operational = [w for w in self.warehouses if w.status == "Operational"]
        if len(operational) < 2:
            return
        for prod in self.products:
            levels = [(w, w.inventory.get(prod.sku, 0)) for w in operational]
            levels.sort(key=lambda x: x[1])
            low_wh, low_qty = levels[0]
            high_wh, high_qty = levels[-1]
            if low_qty < prod.safety_stock * 0.5 and high_qty > prod.safety_stock * 1.8:
                transfer = min(int((high_qty - prod.safety_stock) * 0.35), prod.safety_stock)
                if transfer > 0:
                    high_wh.inventory[prod.sku] -= transfer
                    low_wh.inventory[prod.sku] = low_qty + transfer

    def _update_supplier_risks(self) -> None:
        for s in self.suppliers:
            base = s.geo_risk_base * 0.45 + min(25.0, s.single_source_skus * 4.5) + (1.0 - s.reliability_score) * 80.0 + (s.base_lead_time / 15.0) * 15.0
            delay_penalty = 0.0
            if self.config.delayed_supplier_id == s.id or (self.config.delayed_supplier_id == "ALL_HIGH_RISK" and base >= 55.0):
                delay_penalty = min(35.0, self.config.supplier_delay_days * 2.5)
            demand_pressure = max(0.0, (self.config.demand_multiplier - 1.0) * 18.0)
            s.risk_score = round(min(99.0, max(8.0, base + delay_penalty + demand_pressure)), 1)

    def _detect_bottlenecks(self, wh_outbound_used: Dict[str, int], day_stockout: int, day_rerouted: int) -> None:
        detected = []
        # 1. Warehouse outage or throughput saturation
        for wh in self.warehouses:
            if wh.status == "Unavailable":
                detected.append({
                    "id": f"BN-{wh.id}-OUTAGE",
                    "type": "Warehouse Outage",
                    "entity": f"{wh.id} ({wh.city})",
                    "severity": "CRITICAL",
                    "impact": "100% regional orders rerouted; +45% freight surcharge.",
                    "metric": "0% Capacity",
                })
            else:
                util = (wh_outbound_used[wh.id] / wh.daily_throughput_cap) * 100.0
                if util >= 90.0:
                    detected.append({
                        "id": f"BN-{wh.id}-CAP",
                        "type": "Throughput Saturation",
                        "entity": f"{wh.id} ({wh.city})",
                        "severity": "HIGH" if util >= 98.0 else "ELEVATED",
                        "impact": f"Outbound dock at {util:.1f}% daily throughput limit.",
                        "metric": f"{wh_outbound_used[wh.id]:,} / {wh.daily_throughput_cap:,} u/day",
                    })

        # 2. Delayed or critical suppliers
        for s in self.suppliers:
            if (self.config.delayed_supplier_id == s.id and self.config.supplier_delay_days > 0) or s.risk_score >= 78.0:
                detected.append({
                    "id": f"BN-{s.id}",
                    "type": "Supplier Bottleneck",
                    "entity": f"{s.id} ({s.name})",
                    "severity": "CRITICAL" if s.risk_score >= 80 else "HIGH",
                    "impact": f"Supplies {len(s.supplied_skus)} SKUs ({s.single_source_skus} single-sourced).",
                    "metric": f"Risk {s.risk_score}/100",
                })

        # 3. Stockout / SKU depletion
        low_skus = 0
        for p in self.products:
            total_p = sum(w.inventory.get(p.sku, 0) for w in self.warehouses if w.status == "Operational")
            if total_p <= p.safety_stock * 0.5:
                low_skus += 1
        if low_skus > 0 or day_stockout > 0:
            detected.append({
                "id": "BN-SKU-DEPLETION",
                "type": "Inventory Depletion",
                "entity": f"{low_skus} SKUs Below 50% Safety Stock",
                "severity": "CRITICAL" if day_stockout > 500 else "ELEVATED",
                "impact": f"{day_stockout:,} unfulfilled units today; {day_rerouted:,} rerouted.",
                "metric": f"{low_skus}/100 SKUs",
            })

        self.bottlenecks = detected[:8]

    @property
    def total_estimated_loss(self) -> float:
        return (
            self.loss_stockout_margin
            + self.loss_rerouting_surcharge
            + self.loss_transport_spike
            + self.loss_expedite_cost
        )

    def get_state(self) -> dict:
        fill_rate = (
            round((self.total_fulfilled_units / self.total_demand_units) * 100, 1)
            if self.total_demand_units
            else 100.0
        )
        stockout_skus = 0
        low_skus = 0
        for p in self.products:
            tot = sum(w.inventory.get(p.sku, 0) for w in self.warehouses if w.status == "Operational")
            if tot == 0:
                stockout_skus += 1
            elif tot < p.safety_stock:
                low_skus += 1

        return {
            "day": self.day,
            "kpis": {
                "total_inventory": sum(w.total_units for w in self.warehouses),
                "fill_rate_pct": fill_rate,
                "estimated_losses": round(self.total_estimated_loss, 2),
                "loss_breakdown": {
                    "stockout_margin": round(self.loss_stockout_margin, 2),
                    "rerouting_surcharge": round(self.loss_rerouting_surcharge, 2),
                    "transport_spike": round(self.loss_transport_spike, 2),
                    "expedite_cost": round(self.loss_expedite_cost, 2),
                },
                "total_transport_cost": round(self.total_transport_cost, 2),
                "total_holding_cost": round(self.total_holding_cost, 2),
                "active_bottlenecks": len(self.bottlenecks),
                "stockout_units": self.total_stockout_units,
                "rerouted_units": self.total_rerouted_units,
                "open_pos": len(self.open_pos),
                "low_stock_skus": low_skus,
                "stockout_skus": stockout_skus,
            },
            "warehouses": [w.to_dict() for w in self.warehouses],
            "distribution_locations": list(self.dc_status.values()),
            "bottlenecks": self.bottlenecks,
            "telemetry": self.telemetry_events[-25:],
            "history": self.daily_history[-30:],
        }

    def get_suppliers_snapshot(self) -> List[dict]:
        return sorted([s.to_dict() for s in self.suppliers], key=lambda x: x["risk_score"], reverse=True)

    def get_products_snapshot(self) -> List[dict]:
        rows = []
        for p in self.products:
            wh_east = self.wh_map["WH-EAST"].inventory.get(p.sku, 0)
            wh_central = self.wh_map["WH-CENTRAL"].inventory.get(p.sku, 0)
            wh_west = self.wh_map["WH-WEST"].inventory.get(p.sku, 0)
            total = wh_east + wh_central + wh_west
            if total == 0:
                status = "STOCKOUT"
            elif total < p.safety_stock:
                status = "LOW STOCK"
            else:
                status = "HEALTHY"
            d = p.to_dict()
            d.update({
                "wh_east": wh_east,
                "wh_central": wh_central,
                "wh_west": wh_west,
                "total_stock": total,
                "status": status,
            })
            rows.append(d)
        return rows


def run_comparative_simulation(scenario_payload: dict) -> dict:
    """Run Baseline vs Stressed vs Mitigated 30-day simulation for Decision Lab."""
    horizon = int(scenario_payload.get("horizon_days", 30))

    baseline_cfg = SimulationConfig(horizon_days=horizon)

    stressed_cfg = SimulationConfig(
        horizon_days=horizon,
        demand_multiplier=float(scenario_payload.get("demand_multiplier", 1.0)),
        transport_cost_multiplier=float(scenario_payload.get("transport_cost_multiplier", 1.0)),
        delayed_supplier_id=scenario_payload.get("delayed_supplier_id") or None,
        supplier_delay_days=int(scenario_payload.get("supplier_delay_days", 0)),
        unavailable_warehouse_id=scenario_payload.get("unavailable_warehouse_id") or None,
    )

    mitigated_cfg = SimulationConfig(
        horizon_days=horizon,
        demand_multiplier=stressed_cfg.demand_multiplier,
        transport_cost_multiplier=stressed_cfg.transport_cost_multiplier,
        delayed_supplier_id=stressed_cfg.delayed_supplier_id,
        supplier_delay_days=stressed_cfg.supplier_delay_days,
        unavailable_warehouse_id=stressed_cfg.unavailable_warehouse_id,
        safety_stock_boost_pct=float(scenario_payload.get("safety_stock_boost_pct", 0.0)),
        enable_dual_sourcing=bool(scenario_payload.get("enable_dual_sourcing", False)),
        enable_warehouse_rebalancing=bool(scenario_payload.get("enable_warehouse_rebalancing", False)),
        enable_expedited_freight=bool(scenario_payload.get("enable_expedited_freight", False)),
    )

    def _run(cfg: SimulationConfig) -> dict:
        sim = SupplyChainSimulator(seed=42, config=cfg)
        for _ in range(cfg.horizon_days):
            sim.step()
        return sim.get_state()

    base_state = _run(baseline_cfg)
    stress_state = _run(stressed_cfg)
    mitigated_state = _run(mitigated_cfg)

    loss_avoided = round(
        stress_state["kpis"]["estimated_losses"] - mitigated_state["kpis"]["estimated_losses"],
        2,
    )
    fill_rate_gain = round(
        mitigated_state["kpis"]["fill_rate_pct"] - stress_state["kpis"]["fill_rate_pct"],
        1,
    )
    stockouts_prevented = (
        stress_state["kpis"]["stockout_units"] - mitigated_state["kpis"]["stockout_units"]
    )

    return {
        "horizon_days": horizon,
        "baseline": base_state,
        "stressed": stress_state,
        "mitigated": mitigated_state,
        "decision_impact": {
            "loss_avoided": loss_avoided,
            "fill_rate_gain_pct": fill_rate_gain,
            "stockouts_prevented": stockouts_prevented,
            "bottlenecks_resolved": max(
                0,
                stress_state["kpis"]["active_bottlenecks"] - mitigated_state["kpis"]["active_bottlenecks"],
            ),
        },
    }
