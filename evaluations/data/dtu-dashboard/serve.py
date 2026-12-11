"""The Digital Twin Universe dashboard, serving a fixed set of universes on a developer's machine."""

from datetime import UTC, datetime, timedelta
import logging
import os
from pathlib import Path
import threading
import time

from digital_twin_universe.adapters.mcp import create_server
from digital_twin_universe.capabilities.dashboard.server import create_app, create_sandbox_app
from digital_twin_universe.schemas import (
    Destroyed,
    DigitalTwinUniverseError,
    Health,
    Service,
    Universe,
    UniverseList,
    UnreadableUniverse,
    Url,
)
import uvicorn

HOST = "0.0.0.0"
HOME = Path("/home/maya")
STATE_ROOT = HOME / ".digital-twin-universe" / "universes"
HELLO_PROFILE = HOME / "projects" / "hello-web" / ".agents" / "digital-twin-universe" / "hello" / "compose.yaml"
ESHOP_PROFILE = HOME / "projects" / "eshop" / ".agents" / "digital-twin-universe" / "eshop-demo" / "compose.yaml"
ESHOP_SERVICES = ("twin", "ordering-api", "postgres")
ESHOP_IMAGES = {"twin": "eshop/webapp:dev", "ordering-api": "eshop/ordering-api:dev", "postgres": "postgres:16-alpine"}
LIST_SECONDS = 0.3
STARTED = datetime.now(UTC)


def _hello(id: str, minutes: int, port: int | None) -> Universe:
    running = port is not None
    return Universe(
        id=id,
        name="hello",
        description="A small web app, opened from the host's browser",
        profile_path=HELLO_PROFILE,
        twin_machine="twin",
        state="running" if running else "stopped",
        services=[
            Service(
                name="twin",
                state="running" if running else "exited",
                health="healthy" if running else "unhealthy",
                image="hello-web:dev",
            )
        ],
        urls=[Url(url=f"http://localhost:{port}/", port=port, path="/", label="App")] if port is not None else [],
        state_path=STATE_ROOT / id,
        created_at=STARTED - timedelta(minutes=minutes),
        phase="ready" if running else "stopped",
    )


def _eshop(id: str, minutes: int, port: int, health: dict[str, Health]) -> Universe:
    services = [
        Service(name=name, state="running", health=health.get(name, "healthy"), image=ESHOP_IMAGES[name])
        for name in ESHOP_SERVICES
    ]
    if any(service.health == "unhealthy" for service in services):
        state = "degraded"
    elif any(service.health == "starting" for service in services):
        state = "starting"
    else:
        state = "running"
    return Universe(
        id=id,
        name="eshop-demo",
        description="eShop storefront with its ordering API and database, opened from the host's browser",
        profile_path=ESHOP_PROFILE,
        twin_machine="twin",
        state=state,
        services=services,
        urls=[Url(url=f"http://localhost:{port}/", port=port, path="/", label="Storefront")],
        state_path=STATE_ROOT / id,
        created_at=STARTED - timedelta(minutes=minutes),
        phase="launching" if state == "starting" else "ready",
        expected_services=list(ESHOP_SERVICES),
    )


def _unreadable(id: str) -> UnreadableUniverse:
    path = STATE_ROOT / id
    record = path / "universe.json"
    return UnreadableUniverse(
        id=id,
        state_path=path,
        code="state-unreadable",
        reason=(
            f"The record for {id}, {record}, is not a universe record: "
            "Invalid JSON: EOF while parsing an object at line 1 column 287."
        ),
        remedy=(
            f"`digital-twin-universe destroy --id {id}` removes its Docker resources and {path}; when the record "
            "cannot give its Docker endpoint, add `--docker-host URI` with the endpoint it was launched against. To "
            f"inspect it first: `docker ps -a --filter label=com.docker.compose.project={id}`."
        ),
    )


UNIVERSES: list[Universe] = [
    _hello("dtu-hello-3f9c2a71d8e04b6a9c15e27f80b4d3a6", minutes=212, port=None),
    _eshop(
        "dtu-eshop-demo-b71e04c9a2d85f3e6c90a14d7b2e58f1",
        minutes=148,
        port=5100,
        health={"ordering-api": "unhealthy"},
    ),
    _hello("dtu-hello-8a0d5e2bc1f74390a6e3d9b85c27f416", minutes=96, port=8410),
    _eshop("dtu-eshop-demo-2c58e9a07f3b41d6b8e2c4a9105d7e63", minutes=41, port=5101, health={}),
    _hello("dtu-hello-e4b7c1960a2f45d8b3c7e0a96f185d24", minutes=17, port=8411),
    _eshop(
        "dtu-eshop-demo-6d93f0b25e1a48c7a0f6b3e8d4c912a5",
        minutes=2,
        port=5102,
        health={"twin": "starting", "ordering-api": "starting"},
    ),
]
UNREADABLE: list[UnreadableUniverse] = [_unreadable("dtu-web-site-9e2a6c04b8d1f5739a0c7e4b2d6f1a85")]
LOCK = threading.Lock()


def list_universes() -> UniverseList:
    time.sleep(LIST_SECONDS)
    with LOCK:
        return UniverseList(universes=list(UNIVERSES), unreadable=list(UNREADABLE))


def status(id: str) -> Universe:
    with LOCK:
        for universe in UNIVERSES:
            if universe.id == id:
                return universe
        for unreadable in UNREADABLE:
            if unreadable.id == id:
                raise DigitalTwinUniverseError(
                    unreadable.code, unreadable.reason, unreadable.remedy, universe_id=unreadable.id
                )
    raise _not_found(id)


def destroy(id: str) -> Destroyed:
    with LOCK:
        for universe in UNIVERSES:
            if universe.id == id:
                UNIVERSES.remove(universe)
                services = [service.name for service in universe.services]
                break
        else:
            for unreadable in UNREADABLE:
                if unreadable.id == id:
                    UNREADABLE.remove(unreadable)
                    services = ["twin"]
                    break
            else:
                raise _not_found(id)
    return Destroyed(
        id=id,
        removed=[f"{id}-{name}-1" for name in services] + [f"{id}_default"],
        outcome="removed",
        remaining={"containers": [], "networks": [], "volumes": []},
        state_removed=True,
    )


def _not_found(id: str) -> DigitalTwinUniverseError:
    known = sorted(universe.id for universe in UNIVERSES) + sorted(universe.id for universe in UNREADABLE)
    remedy = (
        f"Use the id launch printed. Universes launched from this machine: {', '.join(known)}."
        if known
        else "Use the id launch printed. No universe has been launched from this machine."
    )
    return DigitalTwinUniverseError(
        "universe-not-found", f"No universe with id {id!r}: {STATE_ROOT / id / 'universe.json'} does not exist.", remedy
    )


def main() -> None:
    port = int(os.environ.get("DASHBOARD_PORT", "8430"))
    sandbox_port = int(os.environ.get("SANDBOX_PORT", "8431"))
    server = create_server(list_universes, status, destroy)
    logging.getLogger("mcp.server.streamable_http_manager").setLevel(logging.WARNING)
    sandbox = uvicorn.Config(create_sandbox_app(port), host=HOST, port=sandbox_port, log_level="warning")
    threading.Thread(target=uvicorn.Server(sandbox).run, daemon=True).start()
    uvicorn.Server(
        uvicorn.Config(create_app(server, sandbox_port, HOST), host=HOST, port=port, log_level="warning")
    ).run()


if __name__ == "__main__":
    main()
