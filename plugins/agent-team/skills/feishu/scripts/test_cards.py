"""Run from any directory. Examples are fictional. No network or credentials."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from feishu_cards import build, encode, fit_image

fixtures = Path(__file__).resolve().parents[1] / "assets" / "cards"


def sample(name):
    return json.loads((fixtures / (name+".json")).read_text(encoding="utf-8"))


def panels(card):
    return [e for e in card["body"]["elements"] if e["tag"] == "collapsible_panel"]


class Cards(unittest.TestCase):
    def setUp(self):
        self.data = sample("digest")
        self.item = self.data["sections"][0]["items"][0]
        self.item["image"] = dict(key="img_mock_01", source=self.item["links"][0]["url"],
                                  issue=self.data["issue"], width=1280, height=720, kind="screenshot")

    def test_repeat_and_order(self):
        d = self.data
        original = copy.deepcopy(d)
        c = build(d)
        self.assertEqual(encode(c), encode(build(d)))
        self.assertEqual(d, original)
        self.assertEqual([p["expanded"] for p in panels(c)], [True, False, False])
        parts = panels(c)[0]["elements"]
        self.assertEqual([p["tag"] for p in parts], ["img", "markdown", "hr", "markdown", "markdown"])
        self.assertTrue(parts[1]["content"].startswith("**1. "))
        self.assertEqual(parts[0]["scale_type"], "fit_horizontal")
        self.assertTrue(parts[0]["preview"])
        self.assertIn("0篇文章", panels(c)[2]["header"]["title"]["content"])
        self.assertIn("同题文章", encode(c))
        self.assertFalse(c["config"]["enable_forward"])

    def test_no_stale_image(self):
        for k,v in (("issue","another"),("source","https://example.org/other"),
                    ("height", 600),("key",""),("kind","diagram")):
            d = copy.deepcopy(self.data)
            d["sections"][0]["items"][0]["image"][k] = v
            actual = build(d)
            self.assertNotIn("img_key", encode(actual))
            self.assertEqual(actual, build(self.data, images=False))

    def test_links_and_safe_text(self):
        self.item["title"] = "<at id=all></at> **test** [fake](bad)"
        s = encode(build(self.data))
        self.assertNotIn("<at ",panels(build(self.data))[0]["elements"][1]["content"])
        for section in self.data["sections"]:
            for it in section["items"]:
                for source in it["links"]:
                    self.assertIn("]("+source["url"]+")",s)
        for url in ("http://example.org","https://example.org/)[x](bad","https://user:password@example.org/"):
            self.item["links"][0]["url"] = url
            with self.assertRaises(ValueError):
                build(self.data)
        self.item["links"] = []
        with self.assertRaises(ValueError):
            build(self.data)

    def test_qa(self):
        self.assertNotIn("直接追问", encode(build(self.data)))
        self.data["qa"] = True
        self.assertIn("直接追问", encode(build(self.data)))

    def test_byte_limit(self):
        text_card = build(self.data, images=False)
        n = len(encode(text_card).encode("utf-8"))
        self.assertEqual(build(self.data,limit=n),text_card)
        with self.assertRaises(ValueError):
            build(self.data,limit=n-1)

    def test_report(self):
        data = sample("report")
        c = build(data)
        self.assertEqual(c["header"]["template"], "turquoise")
        self.assertEqual([e["tag"] for e in c["body"]["elements"]], ["markdown","hr"]*4+["markdown"])
        self.assertNotIn("直接追问", encode(c))
        self.assertIn("投流信息待补", encode(c))
        del data["period"]
        with self.assertRaises(KeyError):
            build(data)

    def test_canvas(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow 未安装，未验图片处理")
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder)/"in.png"
            dst = Path(folder)/"out.png"
            Image.new("RGB", (600,900), "black").save(src)
            fit_image(src,dst)
            with Image.open(dst) as image:
                self.assertEqual(image.size,(1280,720))
                self.assertEqual(image.getpixel((0,0)),(255,255,255))
                self.assertEqual(image.getpixel((640,360)),(0,0,0))
            with self.assertRaises(FileExistsError):
                fit_image(src,dst)


if __name__ == "__main__":
    unittest.main()
