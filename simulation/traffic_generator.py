
"""Génération de flux de véhicules sur un réseau SUMO issu d'OpenStreetMap."""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import quoteattr

import sumolib

from simulation.traci_controller import JunctionTopology


TURN_WEIGHTS = {"s": 0.6, "r": 0.2, "l": 0.2}

SCENARIOS: dict[str, list[tuple[float, float, float, float]]] = {
    "equilibre": [(0, 1, 1.0, 1.0)],
    "charge_axe_A": [(0, 1, 1.6, 0.5)],
    "charge_axe_B": [(0, 1, 0.5, 1.6)],
    "alterne_5min": [
        (
            i / 12,
            (i + 1) / 12,
            1.8 if i % 2 == 0 else 0.4,
            0.4 if i % 2 == 0 else 1.8,
        )
        for i in range(12)
    ],
    "heure_de_pointe": [
        (0, 1 / 3, 0.5, 0.5),
        (1 / 3, 2 / 3, 1.5, 1.5),
        (2 / 3, 1, 0.5, 0.5),
    ],
}


def _origin_chain(edge, max_hops: int = 3) -> list:
    """Retourne les arêtes en amont dans l'ordre de circulation."""
    chain = [edge]
    current = edge

    for _ in range(max_hops):
        predecessors = [
            p
            for p in current.getFromNode().getIncoming()
            if p.getFromNode() != current.getToNode()
            and p.allows("passenger")
            and current in p.getOutgoing()          # une vraie liaison de voies existe
        ]

        if len(predecessors) != 1:
            break

        current = predecessors[0]
        chain.insert(0, current)

    return chain


def _is_connected(path) -> bool:
    """Chaque arête de l'itinéraire mène bien à la suivante (sinon SUMO refuse le véhicule)."""
    return all(b in a.getOutgoing() for a, b in zip(path, path[1:]))


def _edge_midpoint(edge) -> tuple[float, float]:
    """Calcule le milieu d'une arête."""
    shape = edge.getShape()

    if shape:
        x = sum(point[0] for point in shape) / len(shape)
        y = sum(point[1] for point in shape) / len(shape)
        return x, y

    x1, y1 = edge.getFromNode().getCoord()
    x2, y2 = edge.getToNode().getCoord()

    return (x1 + x2) / 2, (y1 + y2) / 2


def _distance(point_a, point_b) -> float:
    dx = point_a[0] - point_b[0]
    dy = point_a[1] - point_b[1]
    return (dx * dx + dy * dy) ** 0.5


def _build_destination_candidates(net, tls_coord, max_radius):
    """
    Prépare une liste limitée de destinations éloignées.
    Le tri est effectué une seule fois pour tout le réseau.
    """
    candidates = []

    for edge in net.getEdges():
        if not edge.allows("passenger"):
            continue

        distance = _distance(_edge_midpoint(edge), tls_coord)

        if distance >= max_radius * 0.65:
            candidates.append((distance, edge))

    if not candidates:
        for edge in net.getEdges():
            if edge.allows("passenger"):
                distance = _distance(_edge_midpoint(edge), tls_coord)

                if distance >= max_radius * 0.35:
                    candidates.append((distance, edge))

    candidates.sort(key=lambda item: item[0], reverse=True)

    return [edge for _, edge in candidates]


def _find_destination(net, start_edge, candidates, cache):
    """
    Cherche une destination éloignée avec un nombre limité
    de calculs de plus court chemin.
    """

    start_id = start_edge.getID()

    if start_id in cache:
        return cache[start_id]

    # Premier essai : les 40 destinations les plus éloignées.
    # Deuxième essai : élargissement à 100 destinations.
    limits = (40, 100)

    for limit in limits:
        best_path = None
        best_cost = -1.0

        for destination in candidates[:limit]:
            if destination.getID() == start_id:
                continue

            try:
                result = net.getShortestPath(
                    start_edge,
                    destination,
                    vClass="passenger",
                )
            except Exception:
                continue

            if not result:
                continue

            path, cost = result

            if not path or len(path) < 2:
                continue

            if path[0].getID() != start_id:
                continue

            if cost > best_cost:
                best_path = path
                best_cost = cost

        if best_path is not None:
            cache[start_id] = best_path
            return best_path

    raise ValueError(
        f"Aucune destination éloignée accessible depuis "
        f"l'arête {start_id}. Vérifie la connectivité du réseau OSM."
    )


def generate_routes(
    net_file: Path,
    topo: JunctionTopology,
    out_file: Path,
    duration: int,
    flow_a: float,
    flow_b: float,
    scenario: str = "equilibre",
    with_flows: bool = True,
) -> Path:
    """Génère des itinéraires prolongés et les flux de véhicules A/B.

    Les itinéraires sont nommés `route_<axe>_<mouvement>_<n>` (ex. route_A_s_3 : axe A, tout droit).
    with_flows=False : itinéraires seuls, sans flux ; les véhicules sont alors injectés pendant la
    simulation (mode « vidéo » : simulation/video_demand.py).
    """

    net = sumolib.net.readNet(str(net_file), withInternal=False)
    segments = SCENARIOS.get(scenario, SCENARIOS["equilibre"])

    tls_node = net.getNode(topo.tls_id)
    tls_coord = tls_node.getCoord()

    passenger_edges = [
        edge for edge in net.getEdges()
        if edge.allows("passenger")
    ]

    max_radius = max(
        (
            _distance(_edge_midpoint(edge), tls_coord)
            for edge in passenger_edges
        ),
        default=0.0,
    )

    if max_radius <= 0:
        raise ValueError(
            "Impossible de déterminer l'étendue du réseau SUMO."
        )

    # Calcul des destinations une seule fois.
    destination_candidates = _build_destination_candidates(
        net,
        tls_coord,
        max_radius,
    )

    if not destination_candidates:
        raise ValueError(
            "Aucune destination candidate trouvée dans le réseau."
        )

    # Cache pour éviter de recalculer les itinéraires identiques.
    destination_cache = {}

    route_definitions = []
    flow_definitions = []

    route_count = 0
    flow_count = 0

    for group, axis_flow in (("A", flow_a), ("B", flow_b)):
        approaches = topo.incoming[group]

        if not approaches:
            continue

        for incoming_id in approaches:
            incoming_edge = net.getEdge(incoming_id)

            connections = {}

            for outgoing_edge, connection_list in (
                incoming_edge.getOutgoing().items()
            ):
                if not outgoing_edge.allows("passenger"):
                    continue

                for connection in connection_list:
                    direction = connection.getDirection()

                    if direction not in TURN_WEIGHTS:
                        continue

                    connections[
                        (outgoing_edge.getID(), direction)
                    ] = (outgoing_edge, direction)

            if not connections:
                continue

            movements = list(connections.values())

            weight_sum = sum(
                TURN_WEIGHTS[direction]
                for _, direction in movements
            )

            upstream_chain = _origin_chain(incoming_edge)

            for outgoing_edge, direction in movements:

                try:
                    downstream_path = _find_destination(
                        net,
                        outgoing_edge,
                        destination_candidates,
                        destination_cache,
                    )
                except ValueError:
                    # sortie en cul-de-sac au bord de la zone téléchargée : le véhicule
                    # quitte la simulation juste après le carrefour (le feu reste mesuré).
                    downstream_path = [outgoing_edge]

                # amont (dont l'approche elle-même) + sortie et suite. list(...) : selon la version
                # de sumolib, getShortestPath renvoie un tuple.
                downstream = list(downstream_path)
                complete_path = list(upstream_chain) + downstream
                if not _is_connected(complete_path):
                    complete_path = [incoming_edge] + downstream
                if not _is_connected(complete_path):
                    continue

                edge_ids = [
                    edge.getID() for edge in complete_path
                ]

                clean_ids = []

                for edge_id in edge_ids:
                    if not clean_ids or clean_ids[-1] != edge_id:
                        clean_ids.append(edge_id)

                if len(clean_ids) < 2:
                    continue

                route_count += 1
                route_id = f"route_{group}_{direction}_{route_count}"

                route_definitions.append(
                    f'  <route id={quoteattr(route_id)} '
                    f'edges={quoteattr(" ".join(clean_ids))}/>'
                )

                share = (
                    axis_flow
                    / len(approaches)
                    * TURN_WEIGHTS[direction]
                    / weight_sum
                )

                if not with_flows:
                    continue

                for (
                    fraction_start,
                    fraction_end,
                    mult_a,
                    mult_b,
                ) in segments:

                    multiplier = (
                        mult_a if group == "A" else mult_b
                    )

                    vehicles_per_hour = share * multiplier
                    probability = min(
                        vehicles_per_hour / 3600.0,
                        1.0,
                    )

                    if probability <= 0:
                        continue

                    flow_count += 1

                    begin = int(fraction_start * duration)
                    end = int(fraction_end * duration)

                    flow_definitions.append(
                        (
                            begin,
                            f'  <flow id="f{flow_count}_{group}_{direction}" '
                            f'type="car" route={quoteattr(route_id)} '
                            f'begin="{begin}" end="{end}" '
                            f'probability="{probability:.5f}" '
                            f'departLane="best" departSpeed="max"/>'
                        )
                    )

    if route_count == 0 or (with_flows and flow_count == 0):
        raise ValueError(
            "Aucun flux généré : le carrefour ne possède pas "
            "de mouvements exploitables."
        )

    lines = [
        "<routes>",
        '  <vType id="car" vClass="passenger" accel="2.6" '
        'decel="4.5" sigma="0.5" length="4.5" minGap="2.5" '
        'maxSpeed="16.7"/>',
        *route_definitions,
        *[
            line
            for _, line in sorted(
                flow_definitions,
                key=lambda item: item[0],
            )
        ],
        "</routes>",
    ]

    out_file = Path(out_file)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    out_file.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )

    return out_file
