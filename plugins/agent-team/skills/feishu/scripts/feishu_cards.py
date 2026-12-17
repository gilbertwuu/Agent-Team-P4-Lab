"""Offline Feishu card builder. No credentials, network, schedules or writes."""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("需要非空文字")
    return " ".join(value.split())


def safe(value):
    return text(value).translate(str.maketrans("<>[]*_~\x60\\", "＜＞［］＊＿～｀＼"))


def link(value):
    url = text(value["url"])
    p = urlsplit(url)
    if (p.scheme != "https" or not p.hostname or p.username is not None
            or re.search(r'[\s<>()\[\]\\\x00-\x1f"\x60]', url)):
        raise ValueError("请核对原链，特殊字符请用 URL 编码")
    return "[" + safe(value["label"]) + "](" + url + ")"


def md(content):
    return {"tag": "markdown", "content": content}


def plain(content):
    return {"tag": "plain_text", "content": content}


def grey(content):
    return '<font color="grey">' + content + '</font>'


def fit_image(src, dest):
    """Use only with an approved source image. Preserve content and aspect."""
    from PIL import Image, ImageOps
    with Image.open(src) as original:
        if original.width * original.height > 25000000 or getattr(original, "is_animated", False):
            raise ValueError("请使用适当大小的静态原图")
        im = ImageOps.exif_transpose(original).convert("RGBA")
        im.thumbnail((1280, 720), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (1280, 720), "white")
        canvas.paste(im, ((1280-im.width)//2, (720-im.height)//2), im)
        with Path(dest).open("xb") as f:
            canvas.save(f, format="PNG")


def graphic(item, issue):
    g = item.get("image")
    if not isinstance(g, dict):
        return None
    w, h = g.get("width"), g.get("height")
    if (g.get("issue") != issue or g.get("source") not in [s["url"] for s in item["links"]]
            or g.get("kind") not in ("screenshot", "original", "cover")
            or type(w) is not int or type(h) is not int or h <= 0 or w*9 != h*16
            or not isinstance(g.get("key"), str) or not re.fullmatch(r"img_[a-zA-Z0-9_-]+", g["key"])):
        return None
    return dict(tag="img", img_key=g["key"], alt=plain(text(item["title"])),
                scale_type="fit_horizontal", preview=True)


def panel(title, blocks, expanded):
    icon = dict(tag="standard_icon", token="down-small-ccm_outlined", color="grey", size="16px 16px")
    header = dict(title=md(title), vertical_align="center", padding="12px 12px 12px 12px",
                  icon_position="right", icon=icon, icon_expanded_angle=180)
    return dict(tag="collapsible_panel", expanded=expanded, background_color="grey",
                header=header, padding="0px 12px 12px 12px", vertical_spacing="12px",
                elements=blocks)


def digest(data, issue, images):
    lead = data["lead"]
    elements = [md(grey(safe(data["period"]))), md("**"+safe(lead["title"])+"**\n"+safe(lead["summary"]))]
    counts = []
    seen = set()
    for section in data["sections"]:
        name, items = safe(section["name"]), section["items"]
        if name in seen:
            raise ValueError("板块名称重复")
        seen.add(name)
        count = str(len(items[1:])) + safe(section["unit"])
        counts.append(name + " " + count)
        heading = "**"+name+"**  "+grey("· "+count)
        blocks = []
        if items:
            heading += "\n" + safe(items[0]["title"])
        else:
            blocks.append(md("本期没有可单列的已核实更新。"))
        for rank, item in enumerate(items, 1):
            if not item["links"]:
                raise ValueError("条目缺少原链")
            links = "　".join(link(x) for x in item["links"])
            if rank > 1:
                blocks.append(dict(tag="hr"))
            image = graphic(item, issue) if images else None
            if image:
                blocks.append(image)
            title = safe(item["title"])
            if item.get("metric"):
                title += " · "+safe(item["metric"])
            lines = ["**"+str(rank)+". "+title+"**", safe(item["summary"])]
            if item.get("details"):
                lines.append(grey(safe(item["details"])))
            blocks.append(md("\n".join(lines + [links])))
        blocks.append(md(grey(safe(section["note"]))))
        elements.append(panel(heading, blocks, len(counts)==1))
    if not counts:
        raise ValueError("缺少板块")
    if data.get("qa") is True:
        elements.extend([dict(tag="hr"), md(grey("可在这里直接追问，注明板块和名次即可。"))])
    body = dict(vertical_spacing="12px", padding="0px 16px 16px 16px", elements=elements)
    return body, "、".join(counts)


def report(data):
    elements = []
    for field in ("period", "recent", "week", "coverage", "next"):
        row = data[field]
        if elements:
            elements.append(dict(tag="hr"))
        elements.append(md("**"+safe(row["title"])+"**\n"+safe(row["summary"])))
    return {"elements": elements}, safe(data["period"]["title"])


def build(data, *, images=True, limit=27500):
    issue = text(data["issue"])
    title = text(data["title"])
    header = dict(title=plain(title))
    if data["layout"] == "digest":
        body, summary = digest(data, issue, images)
    elif data["layout"] == "report":
        header["template"] = "turquoise"
        body, summary = report(data)
    else:
        raise ValueError("未知版式")
    config = dict(enable_forward=False, summary=dict(content=title+" · "+summary))
    card = dict(schema="2.0", header=header, config=config, body=body)
    if len(encode(card).encode("utf-8")) > limit:
        if images and data["layout"] == "digest":
            return build(data, images=False, limit=limit)
        raise ValueError("超出本地预算，发送前改用已核验的备用稿")
    return card


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--fit":
        fit_image(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 2:
        print(encode(build(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))))
    else:
        raise SystemExit("feishu_cards.py INPUT.json 或 feishu_cards.py --fit SOURCE OUTPUT.png")
