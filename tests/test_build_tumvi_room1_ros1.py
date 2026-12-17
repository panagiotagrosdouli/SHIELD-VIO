import io

import numpy as np
import pytest
from PIL import Image

from scripts.build_tumvi_room1_ros1 import camera_index, mono8


def test_fixed_high_byte_conversion():
    image = np.zeros((512, 512), dtype=np.uint16)
    image[0, :4] = [0, 255, 256, 65535]
    b = io.BytesIO()
    Image.fromarray(image).save(b, format="PNG")
    assert mono8(b.getvalue())[0, :4].tolist() == [0, 0, 1, 255]


def test_reject_8bit_and_unsafe_filename():
    b = io.BytesIO()
    Image.fromarray(np.zeros((512, 512), dtype=np.uint8)).save(b, format="PNG")
    with pytest.raises(ValueError):
        mono8(b.getvalue())
    with pytest.raises(ValueError):
        camera_index(b"#timestamp,filename\n1,../x.png\n")


def test_camera_index_no_duplicates():
    assert camera_index(b"#timestamp,filename\n1,a.png\n2,b.png\n") == [(1, "a.png"), (2, "b.png")]
    with pytest.raises(ValueError):
        camera_index(b"#timestamp,filename\n1,a.png\n2,a.png\n")
