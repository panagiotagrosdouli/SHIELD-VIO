from PIL import Image, ImageDraw

from scripts.audit_rviz_reference_render import audit


def test_new_path_and_sidebar_exclusion(tmp_path):
    a = tmp_path / "before.png"
    b = tmp_path / "after.png"
    img = Image.new("RGB", (1000, 700), (24, 34, 45))
    img.save(a)
    draw = ImageDraw.Draw(img)
    draw.line((50, 200, 200, 400), fill=(0, 210, 180), width=5)
    img.save(b)
    assert not audit(a, b)["render_smoke_passed"]
    draw.line((400, 300, 650, 400), fill=(0, 210, 180), width=4)
    img.save(b)
    assert audit(a, b)["render_smoke_passed"]
    assert not audit(b, b)["render_smoke_passed"]
