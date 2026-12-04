import os

import httpx
import typer

API = os.environ.get("CTX_API", "http://localhost:8765")
TOKEN = os.environ.get("CTX_TOKEN", "")
HEADERS = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
app = typer.Typer(help="Talk to your context layer", no_args_is_help=True)


def _call(method: str, path: str, **kwargs) -> httpx.Response:
    """One place for errors: say what went wrong in a line, exit 1, no traceback."""
    try:
        r = getattr(httpx, method)(f"{API}{path}", headers=HEADERS, timeout=30, **kwargs)
    except httpx.TransportError as e:
        typer.echo(f"cannot reach ctxd at {API} ({e.__class__.__name__}). Is it running?", err=True)
        raise typer.Exit(1)
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail", r.text)
        except ValueError:
            detail = r.text
        typer.echo(f"error {r.status_code}: {detail}", err=True)
        raise typer.Exit(1)
    return r


@app.command()
def add(text: str, kind: str = "profile", scope: str = "me", tier: str = "private"):
    """Save one memory."""
    r = _call("post", "/api/memories", json={"text": text, "kind": kind, "scope": scope, "tier": tier})
    typer.echo(f"saved {r.json()['id']}")


@app.command()
def search(q: str, scopes: str = "me", max_tier: str = "local_only", k: int = 5):
    """Search memories."""
    r = _call("get", "/api/search", params={"q": q, "scopes": scopes, "max_tier": max_tier, "k": k})
    for m in r.json():
        typer.echo(f"{m['score']:.4f}  [{m['tier']}/{m['kind']}] {m['text']}")


@app.command()
def context(q: str = "", scope: str = "me", max_tier: str = "private"):
    """Show exactly what an AI would receive."""
    r = _call("get", "/api/context", params={"q": q, "scope": scope, "max_tier": max_tier})
    typer.echo(r.text)


@app.command()
def park(idea: str):
    """Park a new idea instead of starting it."""
    add(idea, kind="idea", scope="me", tier="local_only")


if __name__ == "__main__":
    app()
