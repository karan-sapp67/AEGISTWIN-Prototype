"""Deterministic synthetic supply chain network generator.

Generates:
- 3 Warehouses (East, Central, West)
- 20 Suppliers across global regions
- 250 Products (SKUs) across 5 categories
- 8 Distribution Locations mapped to primary/secondary warehouses
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional


@dataclass
class Warehouse:
    id: str
    name: str
    region: str
    city: str
    max_capacity: int
    daily_throughput_cap: int
    holding_cost_per_unit_day: float
    status: str = "Operational"  # Operational | Unavailable
    inventory: Dict[str, int] = field(default_factory=dict)

    @property
    def total_units(self) -> int:
        return sum(self.inventory.values())

    @property
    def utilization_pct(self) -> float:
        return round((self.total_units / self.max_capacity) * 100, 1) if self.max_capacity else 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "region": self.region,
            "city": self.city,
            "max_capacity": self.max_capacity,
            "daily_throughput_cap": self.daily_throughput_cap,
            "holding_cost_per_unit_day": self.holding_cost_per_unit_day,
            "status": self.status,
            "total_units": self.total_units,
            "utilization_pct": self.utilization_pct,
        }


@dataclass
class Supplier:
    id: str
    name: str
    region: str
    country: str
    base_lead_time: int
    reliability_score: float  # 0.0 - 1.0
    cost_multiplier: float
    daily_capacity: int
    geo_risk_base: float  # 0 - 100
    supplied_skus: List[str] = field(default_factory=list)
    single_source_skus: int = 0
    risk_score: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Product:
    id: str
    sku: str
    name: str
    category: str
    unit_cost: float
    unit_price: float
    base_daily_demand: int
    safety_stock: int
    reorder_point: int
    reorder_qty: int
    primary_supplier_id: str
    backup_supplier_id: Optional[str]
    criticality: str  # High | Medium | Standard

    @property
    def unit_margin(self) -> float:
        return round(self.unit_price - self.unit_cost, 2)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["unit_margin"] = self.unit_margin
        return d


@dataclass
class DistributionLocation:
    id: str
    name: str
    region: str
    primary_warehouse_id: str
    secondary_warehouse_id: str
    demand_share: float
    base_transport_cost_per_unit: float
    transit_days: int

    def to_dict(self) -> dict:
        return asdict(self)


def build_network(seed: int = 42, num_products: int = 250) -> dict:
    """Create a reproducible 3-warehouse, 20-supplier, 250-product, 8-distribution-hub network."""
    rng = random.Random(seed)

    warehouses = [
        Warehouse(
            id="WH-EAST",
            name="Newark East Fulfillment Hub",
            region="East",
            city="Newark, NJ",
            max_capacity=450000,
            daily_throughput_cap=28000,
            holding_cost_per_unit_day=0.045,
        ),
        Warehouse(
            id="WH-CENTRAL",
            name="Dallas Central Mega-DC",
            region="Central",
            city="Dallas, TX",
            max_capacity=520000,
            daily_throughput_cap=32000,
            holding_cost_per_unit_day=0.038,
        ),
        Warehouse(
            id="WH-WEST",
            name="Reno West Distribution Center",
            region="West",
            city="Reno, NV",
            max_capacity=410000,
            daily_throughput_cap=26000,
            holding_cost_per_unit_day=0.042,
        ),
    ]

    supplier_specs = [
        ("SUP-01", "Shenzhen Precision Micro", "APAC", "China", 12, 0.86, 0.85, 16500, 62),
        ("SUP-02", "Taipei Silicon Foundry", "APAC", "Taiwan", 14, 0.89, 0.90, 15200, 68),
        ("SUP-03", "Osaka Mechatronics Co.", "APAC", "Japan", 10, 0.96, 1.05, 14800, 28),
        ("SUP-04", "Busan Polymer Works", "APAC", "South Korea", 11, 0.93, 0.95, 15500, 34),
        ("SUP-05", "Ho Chi Minh Assembly Ltd", "APAC", "Vietnam", 13, 0.84, 0.80, 16000, 54),
        ("SUP-06", "Chennai Industrial Alloys", "APAC", "India", 14, 0.85, 0.82, 15800, 51),
        ("SUP-07", "Munich Drive Systems", "EMEA", "Germany", 8, 0.97, 1.15, 14200, 19),
        ("SUP-08", "Rotterdam ChemPack BV", "EMEA", "Netherlands", 7, 0.95, 1.08, 14900, 22),
        ("SUP-09", "Milan Precision Valves", "EMEA", "Italy", 9, 0.91, 1.02, 13900, 31),
        ("SUP-10", "Warsaw Metal Fabrication", "EMEA", "Poland", 8, 0.90, 0.92, 14600, 36),
        ("SUP-11", "Izmir Textile & Packaging", "EMEA", "Turkey", 10, 0.83, 0.84, 15100, 58),
        ("SUP-12", "Detroit AutoComponents", "NA", "USA", 4, 0.95, 1.12, 16200, 18),
        ("SUP-13", "Austin Semi & Sensors", "NA", "USA", 5, 0.94, 1.18, 14400, 21),
        ("SUP-14", "Chicago Corrugated Supply", "NA", "USA", 3, 0.97, 1.04, 17500, 14),
        ("SUP-15", "Toronto Specialty Plastics", "NA", "Canada", 4, 0.95, 1.06, 15000, 16),
        ("SUP-16", "Monterrey Harness Mfg", "LATAM", "Mexico", 6, 0.88, 0.88, 15900, 44),
        ("SUP-17", "Guadalajara Electronics", "LATAM", "Mexico", 6, 0.87, 0.89, 15300, 47),
        ("SUP-18", "Sao Paulo Raw Resins", "LATAM", "Brazil", 11, 0.82, 0.86, 14700, 56),
        ("SUP-19", "Malaysia Opto-Modules", "APAC", "Malaysia", 12, 0.88, 0.87, 15000, 49),
        ("SUP-20", "Phoenix Fastener Corp", "NA", "USA", 3, 0.96, 1.09, 16800, 15),
    ]

    suppliers = [
        Supplier(
            id=s[0],
            name=s[1],
            region=s[2],
            country=s[3],
            base_lead_time=s[4],
            reliability_score=s[5],
            cost_multiplier=s[6],
            daily_capacity=s[7],
            geo_risk_base=s[8],
        )
        for s in supplier_specs
    ]

    categories = [
        ("Electronics", 45.0, 120.0, 2.2),
        ("Industrial Components", 28.0, 75.0, 1.9),
        ("Packaging", 4.5, 12.0, 1.6),
        ("Raw Materials", 16.0, 40.0, 1.8),
        ("Finished Goods", 65.0, 165.0, 2.1),
    ]

    adjectives = [
        "Pro", "Ultra", "Core", "Apex", "Prime", "Nano", "Flex", "Titan", "Eco", "Smart",
    ]
    nouns_by_cat = {
        "Electronics": ["Controller", "Sensor Array", "Power Module", "Display Unit", "MCU Board"],
        "Industrial Components": ["Servo Valve", "Bearing Kit", "Actuator", "Hydraulic Seal", "Gearbox"],
        "Packaging": ["Corrugated Box", "Pallet Wrap", "Foam Insert", "Thermal Liner", "Label Roll"],
        "Raw Materials": ["Resin Pellet", "Aluminum Sheet", "Copper Coil", "Polymer Film", "Steel Rod"],
        "Finished Goods": ["Terminal Hub", "Edge Gateway", "Smart Meter", "Diagnostic Kit", "Drive Unit"],
    }

    products: List[Product] = []
    for i in range(1, num_products + 1):
        cat_name, min_c, max_c, markup = categories[(i - 1) % len(categories)]
        sku = f"SKU-{i:03d}"
        adj = adjectives[(i * 3) % len(adjectives)]
        noun = nouns_by_cat[cat_name][(i * 7) % len(nouns_by_cat[cat_name])]
        name = f"{adj} {noun} {i:03d}"

        unit_cost = round(rng.uniform(min_c, max_c), 2)
        unit_price = round(unit_cost * rng.uniform(markup * 0.9, markup * 1.15), 2)
        base_daily_demand = rng.randint(45, 210)

        primary_sup = suppliers[(i - 1) % len(suppliers)]
        # ~30% of products are single-sourced (creates realistic supply chain risk)
        if i % 3 == 0:
            backup_sup_id = None
            primary_sup.single_source_skus += 1
        else:
            backup_idx = (i + 5) % len(suppliers)
            if suppliers[backup_idx].id == primary_sup.id:
                backup_idx = (backup_idx + 1) % len(suppliers)
            backup_sup_id = suppliers[backup_idx].id

        primary_sup.supplied_skus.append(sku)

        # Safety stock ~ 5 days of demand, reorder point ~ safety + lead_time * demand * 0.45
        safety_stock = int(base_daily_demand * rng.uniform(4.5, 6.5))
        reorder_point = safety_stock + int(base_daily_demand * primary_sup.base_lead_time * 0.45)
        reorder_qty = int(base_daily_demand * rng.uniform(10, 16))

        high_cutoff = int(num_products * 0.25)
        med_cutoff = int(num_products * 0.65)
        criticality = "High" if i <= high_cutoff else ("Medium" if i <= med_cutoff else "Standard")

        products.append(
            Product(
                id=sku,
                sku=sku,
                name=name,
                category=cat_name,
                unit_cost=unit_cost,
                unit_price=unit_price,
                base_daily_demand=base_daily_demand,
                safety_stock=safety_stock,
                reorder_point=reorder_point,
                reorder_qty=reorder_qty,
                primary_supplier_id=primary_sup.id,
                backup_supplier_id=backup_sup_id,
                criticality=criticality,
            )
        )

    # Seed initial inventory across the 3 warehouses (~14-18 days of local demand, min 250 units)
    wh_shares = {"WH-EAST": 0.36, "WH-CENTRAL": 0.38, "WH-WEST": 0.26}
    for p in products:
        for wh in warehouses:
            local_demand = p.base_daily_demand * wh_shares[wh.id]
            wh.inventory[p.sku] = max(250, int(local_demand * rng.uniform(13.0, 18.0)))

    # Compute initial supplier risk scores (0 - 100)
    for s in suppliers:
        single_src_penalty = min(25.0, s.single_source_skus * 4.5)
        reliability_penalty = (1.0 - s.reliability_score) * 100.0 * 0.8
        lead_time_penalty = (s.base_lead_time / 15.0) * 15.0
        s.risk_score = round(
            min(99.0, max(8.0, s.geo_risk_base * 0.45 + single_src_penalty + reliability_penalty + lead_time_penalty)),
            1,
        )

    distribution_locations = [
        DistributionLocation("DC-NYC", "New York Metro Hub", "East", "WH-EAST", "WH-CENTRAL", 0.17, 2.40, 1),
        DistributionLocation("DC-ATL", "Atlanta Southeast Hub", "East", "WH-EAST", "WH-CENTRAL", 0.12, 2.85, 2),
        DistributionLocation("DC-MIA", "Miami Coastal Gateway", "East", "WH-EAST", "WH-CENTRAL", 0.07, 3.20, 2),
        DistributionLocation("DC-CHI", "Chicago Midwest Hub", "Central", "WH-CENTRAL", "WH-EAST", 0.16, 2.50, 2),
        DistributionLocation("DC-HOU", "Houston Gulf Center", "Central", "WH-CENTRAL", "WH-WEST", 0.12, 2.15, 1),
        DistributionLocation("DC-DEN", "Denver Mountain Hub", "Central", "WH-CENTRAL", "WH-WEST", 0.10, 2.95, 2),
        DistributionLocation("DC-LAX", "Los Angeles Pacific Hub", "West", "WH-WEST", "WH-CENTRAL", 0.16, 2.60, 1),
        DistributionLocation("DC-SEA", "Seattle Northwest Hub", "West", "WH-WEST", "WH-CENTRAL", 0.10, 3.10, 2),
    ]

    return {
        "warehouses": warehouses,
        "suppliers": suppliers,
        "products": products,
        "distribution_locations": distribution_locations,
    }
