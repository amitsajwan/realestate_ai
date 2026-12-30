"""The names we own besides avasetu.in are answered by our own web server, path and all (owner, 2026-12-28: the registrar's
forwarding sent only the home address and said "Not Found" to any page)."""
from pathlib import Path

GCP = Path(__file__).resolve().parents[2] / "deploy" / "gcp"


def test_avasetu_com_moves_every_address_to_the_same_page_on_the_site():
    caddyfile = (GCP / "Caddyfile").read_text()
    block = caddyfile.split("\navasetu.com, www.avasetu.com {\n", 1)[1].split("\n}", 1)[0]
    assert block.strip() == "redir https://{$SITE_HOST}{uri} permanent"


def test_the_uk2_names_serve_their_page_themselves_and_no_sign_in_of_ours():
    # owner, 2026-12-30: "I want it 200 not 302"; a sign-in on a name with a builder's brand in it would look like theirs
    caddyfile = (GCP / "Caddyfile").read_text()
    names = "godrejuk2.in, www.godrejuk2.in, godrejuk2kharadi.in, www.godrejuk2kharadi.in"
    block = caddyfile.split("\n" + names + " {\n", 1)[1].split("\n}", 1)[0]
    lines = [line.strip() for line in block.splitlines()]
    assert lines == ["@ours path /studio /studio/* /studio-static/* /join /join/* /oauth/* /.well-known/oauth-* /mcp /docs /openapi.json",
                     "redir @ours https://{$SITE_HOST}{uri}", "import site"]


def test_a_release_checks_the_caddyfile_loads_before_restarting_caddy():
    # a name listed twice stops Caddy, and with it the whole site
    script = (GCP / "vm_update.sh").read_text()
    assert script.index("caddy validate") < script.index("--force-recreate --no-deps caddy")
    assert 'FAILED="$FAILED caddy"' in script
