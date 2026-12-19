"""Judging a project picture without a model (photoquality/checks.py): floor plans, QR codes, alt text, sibling names, size, adverts.
Pictures are drawn here; nothing is fetched."""
import cv2
import numpy as np
from PIL import Image

from app.modules.photoquality import checks


def plan_picture():
    """Rooms drawn as thin dark walls on white, with a label: how a floor plan arrives from a builder's page."""
    im = np.full((700, 900, 3), 255, np.uint8)
    for x0, y0, x1, y1 in [(40, 40, 440, 330), (440, 40, 860, 330), (40, 330, 300, 660), (300, 330, 860, 660), (150, 100, 300, 200)]:
        cv2.rectangle(im, (x0, y0), (x1, y1), (20, 20, 20), 3)
    cv2.putText(im, "BEDROOM 12x10", (80, 200), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (30, 30, 30), 2)
    return Image.fromarray(im)


def logo_picture():
    im = np.full((500, 500, 3), 255, np.uint8)
    cv2.putText(im, "AVA", (60, 300), cv2.FONT_HERSHEY_SIMPLEX, 4, (20, 20, 20), 12)
    cv2.circle(im, (250, 120), 60, (20, 20, 20), 6)
    return Image.fromarray(im)


def render_picture():
    """A coloured picture with grain, like a render or a photo of a building."""
    rng = np.random.default_rng(1)
    base = np.linspace(0, 255, 900)[None, :, None].repeat(700, 0).repeat(3, 2).astype(np.uint8)
    noise = rng.integers(0, 60, (700, 900, 3), dtype=np.uint8)
    return Image.fromarray(np.clip(base.astype(int) // 2 + noise + np.array([30, 80, 120]), 0, 255).astype(np.uint8))


def test_a_drawn_floor_plan_is_recognised():
    assert checks.plan_like(plan_picture())


def test_a_logo_a_render_and_a_blank_page_are_not_floor_plans():
    assert not checks.plan_like(logo_picture())
    assert not checks.plan_like(render_picture())
    assert not checks.plan_like(Image.new("RGB", (800, 600), "white"))


def test_a_plan_is_recognised_at_any_size():
    assert checks.plan_like(plan_picture().resize((1800, 1400)))
    assert checks.plan_like(plan_picture().resize((450, 350)))


def test_a_qr_code_on_a_render_is_found():
    qr = cv2.QRCodeEncoder.create().encode("https://example.com/book")
    qr = cv2.resize(qr, (180, 180), interpolation=cv2.INTER_NEAREST)
    qr = np.pad(qr, 20, constant_values=255)
    pic = np.asarray(render_picture()).copy()
    pic[400:400 + qr.shape[0], 650:650 + qr.shape[1]] = qr[:, :, None]
    assert checks.has_qr(Image.fromarray(pic))


def test_a_render_without_a_code_has_none():
    assert not checks.has_qr(render_picture())
    assert not checks.has_qr(plan_picture())


def test_alt_text_that_is_empty_or_a_file_name_is_a_problem():
    assert checks.alt_problem("") == "empty" and checks.alt_problem(None) == "empty" and checks.alt_problem("  ") == "empty"
    assert checks.alt_problem("dw godrej hillside3 pune overview image x810") == "file_name"
    assert checks.alt_problem("IMG_0042.jpg") == "file_name"
    assert checks.alt_problem("tower_a_front_view") == "file_name"
    assert checks.alt_problem("hero 1920x1080") == "file_name"


def test_written_alt_text_passes():
    assert checks.alt_problem("Godrej Hillside 3 towers, artist's impression") is None
    assert checks.alt_problem("Tower A from the garden") is None
    assert checks.alt_problem("2 BHK floor plan") is None


def test_another_projects_name_in_a_file_or_alt_is_found():
    """VJ IndiLife Pashan's pictures came from the builder's page for VJ IndiLife Kharadi."""
    others = ["VJ IndiLife Pashan", "VJ Aroma"]
    assert checks.names_other("vj-indilife-pashan-3.jpg", "VJ IndiLife Kharadi", others) == "VJ IndiLife Pashan"
    assert checks.names_other("vj-indilife-kharadi-3.jpg", "VJ IndiLife Kharadi", others) is None
    assert checks.names_other("clubhouse.jpg", "VJ IndiLife Kharadi", others) is None


def test_a_text_naming_both_projects_is_left_alone():
    """A picture that names this project's own telling word is not another project's, whatever else it names."""
    assert checks.names_other("vj indilife kharadi and pashan", "VJ IndiLife Kharadi", ["VJ IndiLife Pashan"]) is None


def test_a_narrow_hero_is_too_small_and_a_card_is_not_judged():
    assert checks.too_small(640, 480) and not checks.too_small(1200, 800)
    assert not checks.too_small(300, 200, hero=False)


def test_four_confident_words_make_an_advert():
    assert checks.printed_text(4) and checks.printed_text(25)
    assert not checks.printed_text(2) and not checks.printed_text(0)
