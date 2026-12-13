# SPDX-License-Identifier: MIT
"""7B display adapter and a full-screen 1024x600 clinical/Lottie demo."""

import asyncio
from clinical_demo import ClinicalDemo, _prepare_rotation, _set_rotation, _flush_rotated
from waveshare_p4.display7b import BoardDisplay7B


class LandscapeDisplay7B(BoardDisplay7B):
    """Native 1024x600 landscape; vendor mounting is upright at 180 degrees."""

    ROTATIONS = (0, 180)

    def __init__(self, rotation=180, **kwargs):
        _prepare_rotation(self, rotation)
        super().__init__(**kwargs)
        _set_rotation(self, rotation)

    def _flush(self, display, area, px_map):
        return _flush_rotated(self, display, area, px_map)


class ClinicalDemo7B(ClinicalDemo):
    def __init__(self, rotation=180, **kwargs):
        super().__init__(rotation=rotation, display_class=LandscapeDisplay7B,
                         **kwargs)


def main(rotation=180):
    app = ClinicalDemo7B(rotation=rotation)
    try:
        print("Clinical 7B UI ready: 1024x600, rotation=%d; CTRL-C exits." % rotation)
        asyncio.run(app.board.run())
    finally:
        app.deinit()


if __name__ == "__main__":
    main()
