"""Flask server for the Supply Chain Digital Twin."""

from __future__ import annotations

from flask import Flask, jsonify, render_template, request

from simulation.engine import (
    SimulationConfig,
    SupplyChainSimulator,
    run_comparative_simulation,
)

app = Flask(__name__)

# Global live digital twin instance
live_sim = SupplyChainSimulator(seed=42)
# Pre-advance 1 day so initial dashboard has live numbers on first load
live_sim.step()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/state", methods=["GET"])
def get_state():
    return jsonify(live_sim.get_state())


@app.route("/api/step", methods=["POST"])
def step_simulation():
    payload = request.get_json(silent=True) or {}
    steps = min(30, max(1, int(payload.get("steps", 1))))
    for _ in range(steps):
        live_sim.step()
    return jsonify(live_sim.get_state())


@app.route("/api/reset", methods=["POST"])
def reset_simulation():
    payload = request.get_json(silent=True) or {}
    cfg = SimulationConfig.from_dict(payload)
    live_sim.reset(cfg)
    live_sim.step()
    return jsonify(live_sim.get_state())


@app.route("/api/config", methods=["POST"])
def update_live_config():
    payload = request.get_json(silent=True) or {}
    cfg = SimulationConfig.from_dict(payload)
    live_sim.update_config(cfg)
    return jsonify(live_sim.get_state())


@app.route("/api/suppliers", methods=["GET"])
def get_suppliers():
    return jsonify({"suppliers": live_sim.get_suppliers_snapshot()})


@app.route("/api/products", methods=["GET"])
def get_products():
    return jsonify({"products": live_sim.get_products_snapshot()})


@app.route("/api/simulate-scenario", methods=["POST"])
def simulate_scenario():
    payload = request.get_json(silent=True) or {}
    result = run_comparative_simulation(payload)
    return jsonify(result)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5055, debug=False)
