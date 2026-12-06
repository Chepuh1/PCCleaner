"""Значки: прозрачность из двух отрисовок (на чёрном и белом фоне)."""

import random
import unittest

try:
    from pcc.ui.icons import compose_alpha
    from pcc.compat import HAS_PIL
except ImportError:  # нет tkinter
    HAS_PIL = False


def render(size, seed):
    """Как DrawIconEx: значок со случайной прозрачностью на чёрном и белом фоне (BGRA)."""
    rnd = random.Random(seed)
    src, black, white = [], bytearray(), bytearray()
    for _ in range(size * size):
        a = rnd.choice([0, 255, 255, rnd.randint(1, 254)])
        src.append((rnd.randint(0, 255), rnd.randint(0, 255), rnd.randint(0, 255), a))
    for r, g, b, a in src:
        for bg, buf in ((0, black), (255, white)):
            buf += bytes([round(c * a / 255 + bg * (255 - a) / 255) for c in (b, g, r)] + [0])
    return src, bytes(black), bytes(white)


@unittest.skipUnless(HAS_PIL, "нужен Pillow")
class ComposeAlphaTest(unittest.TestCase):
    def test_restores_colors_and_alpha(self):
        for size in (16, 32, 48):
            src, black, white = render(size, size)
            img = compose_alpha(black, white, size)
            self.assertEqual(img.mode, "RGBA")
            self.assertEqual(img.size, (size, size))
            raw = img.tobytes()
            pixels = [tuple(raw[i:i + 4]) for i in range(0, len(raw), 4)]
            for (r, g, b, a), got in zip(src, pixels):
                self.assertLessEqual(abs(got[3] - a), 1)
                if a >= 64:  # у почти прозрачных пикселей цвет восстанавливается грубо
                    self.assertLessEqual(max(abs(got[0] - r), abs(got[1] - g), abs(got[2] - b)), 4)


if __name__ == "__main__":
    unittest.main()
