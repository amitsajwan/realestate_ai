"""The names we own besides avasetu.in are answered by our own web server, path and all (owner, 2026-12-28: the registrar's
forwarding sent only the home address and said "Not Found" to any page)."""
from pathlib import Path

GCP = Path(__file__).resolve().parents[2] / "deploy" / "gcp"


def test_avasetu_com_moves_every_address_to_the_same_page_on_the_site():
    caddyfile = (GCP / "Caddyfile").read_text()
    block = caddyfile.split("\navasetu.com, www.avasetu.com {\n", 1)[1].split("\n}", 1)[0]
    assert block.strip() == "redir https://{$SITE_HOST}{uri} permanent"


def test_a_release_checks_the_caddyfile_loads_before_restarting_caddy():
    # a name listed twice stops Caddy, and with it the whole site
    script = (GCP / "vm_update.sh").read_text()
    assert script.index("caddy validate") < script.index("--force-recreate --no-deps caddy")
    assert 'FAILED="$FAILED caddy"' in script
