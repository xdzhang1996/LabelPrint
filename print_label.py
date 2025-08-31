# -*- coding: utf-8 -*-
"""
Burari 80mm 热敏打印小工具（GUI 版，YAML 文本）
- 支持：普通段落（**粗体** 或 '''粗体'''）、ASCII 表格(|---|)对齐
- 表格块：自动切换等宽字体、不自动换行；若太宽自动降字号以适配票宽
"""

import os
from datetime import datetime, date, timedelta
from pathlib import Path

# 打印
from escpos.printer import Network
from PIL import Image, ImageDraw, ImageFont, ImageOps

# GUI
import tkinter as tk
from tkinter import ttk, messagebox

# ========= 基本配置 =========
PRINTER_IP   = "192.168.2.104"
PRINTER_PORT = 9100
TIMEOUT_SEC  = 10

LOGO_PATH     = "logo_burari.png"
PRINT_LOGO    = True
LOGO_WIDTH_PX = 300

CANVAS_WIDTH = 576
FONT_SIZE    = 32          # 正文字号（可调）
LINE_HEIGHT  = 38
MARGIN_X     = 12
MARGIN_Y     = 12

TEMPLATE_MAP = {
    0: "Nudeln.yaml",
    1: "Reinigungsplan.yaml",
    2: "Warenausgangskontrolle.yaml",
    3: "Wareneingangskontrolle.yaml",
    4: "Temperaturkontrolle.yaml",
    5: "Schädlingsmonitoring.yaml",
    6: "Schulung.yaml",
    7: "Warelisten.yaml",
    8: "Tantan Sauce.yaml",
    9: "Shoyu Sauce.yaml",
    10: "Miso Sauce.yaml",
    11: "Blanko.yaml",
}

# ========= 字体 =========
def _load_font(paths, size):
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return None

def get_fonts(size=FONT_SIZE):
    """返回 (regular, bold, mono, mono_bold)"""
    reg = _load_font([
        r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyh.ttf",
        r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/System/Library/Fonts/PingFang.ttc",
    ], size) or ImageFont.load_default()

    bold = _load_font([
        r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
    ], size) or reg

    mono = _load_font([
        r"C:\Windows\Fonts\consola.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf",
    ], size) or reg  # 找不到就退回

    mono_bold = _load_font([
        r"C:\Windows\Fonts\consolaz.ttf",  # Consolas Bold
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    ], size) or mono

    return reg, bold, mono, mono_bold

def font_line_h(font, extra=6):
    try:
        a, d = font.getmetrics()
        return a + d + extra
    except Exception:
        try:
            b = font.getbbox("Ag")
            return (b[3] - b[1]) + extra
        except Exception:
            return LINE_HEIGHT

def text_w(s, font):
    try:
        w, _ = font.getsize(s)
    except Exception:
        b = font.getbbox(s)
        w = b[2] - b[0]
    return w

# ========= Logo =========
def prepare_logo(path, target_width=LOGO_WIDTH_PX):
    img = Image.open(path).convert("L")
    img = ImageOps.autocontrast(img)
    w, h = img.size
    if w != target_width and w > 0:
        h = int(h * target_width / w)
        img = img.resize((target_width, h), Image.LANCZOS)
    img = img.point(lambda x: 0 if x < 180 else 255, mode="1")
    return img

# ========= 行内粗体解析 =========
def parse_rich_segments(line: str):
    segs, i, bold, buf = [], 0, False, ""
    while i < len(line):
        if line.startswith("**", i):
            if buf: segs.append((buf, bold)); buf = ""
            bold = not bold; i += 2; continue
        if line.startswith("'''", i):
            if buf: segs.append((buf, bold)); buf = ""
            bold = not bold; i += 3; continue
        buf += line[i]; i += 1
    if buf: segs.append((buf, bold))
    return segs

def draw_segment(draw, x, y, text, font, bold=False):
    # 叠画模拟粗体（等宽/常规都适用）
    if bold:
        for dx, dy in ((0,0),(1,0),(0,1),(1,1)):
            draw.text((x+dx, y+dy), text, font=font, fill="black")
    else:
        draw.text((x, y), text, font=font, fill="black")

def wrap_lines_rich(text: str, font_reg, font_bold, max_width: int):
    """普通段落：支持行内粗体的自动换行"""
    out = []
    limit = max_width - 2*MARGIN_X
    for raw in text.splitlines():
        if raw == "":
            out.append([]); continue
        segs = parse_rich_segments(raw)
        line = []
        cur_txt, cur_b = "", False

        def line_w(segments):
            return sum(text_w(t, font_bold if b else font_reg) for t, b in segments if t)

        for txt, is_b in segs:
            for ch in txt:
                test = line.copy()
                if line and cur_b == is_b:
                    test[-1] = (cur_txt + ch, is_b)
                else:
                    test.append((ch, is_b))
                if line_w(test) <= limit:
                    cur_txt = (cur_txt + ch) if cur_b == is_b else ch
                    if line and cur_b == is_b:
                        line[-1] = (cur_txt, is_b)
                    else:
                        line.append((cur_txt, is_b))
                    cur_b = is_b
                else:
                    out.append(line)
                    line = [(ch, is_b)]
                    cur_txt, cur_b = ch, is_b
        out.append(line)
    return out

# ========= 内容分块：ASCII 表格 vs 普通文本 =========
def is_ascii_table_line(s: str) -> bool:
    st = s.strip()
    if not st: return False
    # 以 | 开头，或包含 --- 与 | 的典型表格线
    if st.startswith("|"): return True
    if ("|" in st) and (set(st.replace(" ", "")) <= set("|-:+.=~")):
        return True
    return False

def split_blocks(text: str):
    """
    将全文拆成块：("table", [lines]) 或 ("text", [lines])
    连续的表格行合并为一个 table 块，其余为 text 块
    """
    lines = text.splitlines()
    blocks = []
    i = 0
    while i < len(lines):
        if is_ascii_table_line(lines[i]):
            j = i
            buf = []
            while j < len(lines) and is_ascii_table_line(lines[j]):
                buf.append(lines[j]); j += 1
            blocks.append(("table", buf))
            i = j
        else:
            j = i
            buf = []
            while j < len(lines) and not is_ascii_table_line(lines[j]):
                buf.append(lines[j]); j += 1
            blocks.append(("text", buf))
            i = j
    return blocks

# ========= 渲染 =========
def render_text_to_image(text: str) -> Image.Image:
    # 先用较大画布，最后裁剪
    img = Image.new("RGB", (CANVAS_WIDTH, 12000), "white")
    draw = ImageDraw.Draw(img)

    reg, bold, mono, mono_bold = get_fonts(FONT_SIZE)
    lh_text = font_line_h(reg, extra=6)

    y = MARGIN_Y

    def draw_text_block(lines):
        nonlocal y
        wrapped = wrap_lines_rich("\n".join(lines), reg, bold, CANVAS_WIDTH)
        for segs in wrapped:
            x = MARGIN_X
            if not segs:  # 空行
                y += lh_text // 2
                continue
            for txt, is_b in segs:
                if not txt: continue
                f = bold if is_b else reg
                w = text_w(txt, f)
                draw_segment(draw, x, y, txt, f, bold=is_b)
                x += w
            y += lh_text
        y += 4  # 段后距

    def draw_ascii_table(lines):
        """
        用等宽字体逐行绘制，不换行；若最宽一行超票宽则降低字号直至适配
        """
        nonlocal y
        # 计算块内最长行像素宽
        size = FONT_SIZE
        while True:
            _, _, mono_cur, mono_bold_cur = get_fonts(size)
            line_px = max(text_w(ln, mono_cur) for ln in lines) if lines else 0
            if line_px <= CANVAS_WIDTH - 2*MARGIN_X or size <= 20:
                break
            size -= 1  # 降字号直至能容
        lh = font_line_h(mono_cur, extra=6)

        for ln in lines:
            # 表格行直接原样输出；保持空格/竖线对齐
            draw.text((MARGIN_X, y), ln, font=mono_cur, fill="black")
            y += lh
        y += 2

    # 渲染：按块走
    for kind, lines in split_blocks(text):
        if kind == "table":
            draw_ascii_table(lines)
        else:
            draw_text_block(lines)

    # 计算高度并裁剪
    h = max(y + MARGIN_Y, 80)
    return img.crop((0, 0, CANVAS_WIDTH, h))

# ========= 占位符 =========
def substitute_placeholders(content: str, mhd_days: int):
    today = date.today()
    now = datetime.now()
    mhd = (today + timedelta(days=mhd_days)).strftime("%d/%m/%Y")
    return (content
            .replace("{{DATE}}", today.strftime("%Y-%m-%d"))
            .replace("{{TIME}}", now.strftime("%H:%M"))
            .replace("{{MHD}}", mhd))

def read_template_file(template_num: int) -> str:
    fname = TEMPLATE_MAP.get(template_num)
    if not fname:
        raise FileNotFoundError("未知模板编号")
    p = Path(fname)
    if not p.exists():
        raise FileNotFoundError(f"找不到模板文件：{fname}")
    return p.read_text(encoding="utf-8")

# ========= 打印 =========
def do_print(text_img, copies: int):
    p = Network(PRINTER_IP, port=PRINTER_PORT, timeout=TIMEOUT_SEC)
    try:
        for _ in range(max(copies, 1)):
            if PRINT_LOGO and os.path.exists(LOGO_PATH):
                logo_img = prepare_logo(LOGO_PATH, target_width=LOGO_WIDTH_PX)
                p.set(align="center")
                p.image(logo_img, high_density_vertical=True, high_density_horizontal=True, impl="bitImageColumn")
                p.set(align="left")
            p.image(text_img, high_density_vertical=True, high_density_horizontal=True, impl="bitImageColumn")
            p.cut()
    finally:
        p.close()

# ========= GUI =========
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Burari 80mm 打印")
        self.geometry("420x460")
        self.resizable(False, False)

        ttk.Label(self, text="选择模板：").pack(anchor="w", padx=12, pady=(12, 4))
        self.var_template = tk.IntVar(value=0)
        opts = [
            ("0 Nudeln（默认） Nudeln.yaml", 0),
            ("1 清洁计划  Reinigungsplan.yaml", 1),
            ("2 出库检查  Warenausgangskontrolle.yaml", 2),
            ("3 入库检查  Wareneingangskontrolle.yaml", 3),
            ("4 温度控制  Temperaturkontrolle.yaml", 4),
            ("5 害虫监控  Schädlingsmonitoring.yaml", 5),
            ("6 培训单    Schulung.yaml", 6),
            ("7 点货单    Warelisten.yaml", 7),
            ("8 Tantan   Tantan Sauce.yaml", 8),
            ("9 Shoyu   Shoyu Sauce.yaml", 9),
            ("10 Miso   Miso Sauce.yaml", 10),
            ("11 空白单    Blanko.yaml", 11),
        ]
        for t, v in opts:
            ttk.Radiobutton(self, text=t, variable=self.var_template, value=v).pack(anchor="w", padx=18)

        frm = ttk.Frame(self)
        frm.pack(fill="x", padx=12, pady=8)
        ttk.Label(frm, text="打印份数：").grid(row=0, column=0, sticky="w")
        self.var_copies = tk.StringVar(value="1")
        ttk.Entry(frm, textvariable=self.var_copies, width=6).grid(row=0, column=1, padx=(6, 18), sticky="w")

        ttk.Label(frm, text="MHD + 天数：").grid(row=0, column=2, sticky="w")
        self.var_mhd = tk.StringVar(value="10")
        ttk.Entry(frm, textvariable=self.var_mhd, width=6).grid(row=0, column=3, padx=6, sticky="w")

        self.btn = ttk.Button(self, text="打印", command=self.on_print)
        self.btn.pack(pady=12)

        self.status = tk.StringVar(value=f"打印机：{PRINTER_IP}:{PRINTER_PORT}")
        ttk.Label(self, textvariable=self.status, foreground="#555").pack(pady=(4, 8))

    def on_print(self):
        try:
            tnum = int(self.var_template.get())
            copies = max(1, int(self.var_copies.get()))
            mhd_days = max(0, int(self.var_mhd.get()))
        except ValueError:
            messagebox.showerror("错误", "份数/MHD天数需要为整数")
            return

        try:
            content = read_template_file(tnum)
            content = substitute_placeholders(content, mhd_days)
            img = render_text_to_image(content)
            do_print(img, copies)
            self.status.set("打印完成 ✅")
            messagebox.showinfo("完成", "打印完成")
        except Exception as e:
            self.status.set("打印失败 ❌")
            messagebox.showerror("打印错误", str(e))

def main():
    App().mainloop()

if __name__ == "__main__":
    main()
