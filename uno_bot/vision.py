"""Screen understanding for UNO! Mobile on Waydroid (2880x1729).

Two recognition paths:
  * our hand: white-border card detection + corner-index glyph masks + face color
  * top discard: white oval-ring landmark at table center -> large center symbol
    matched over rotations with face color and hole-count topology

Templates live in uno_bot/templates/ (glyph masks + UI button crops). Anything
uncertain is reported as None so the runner can fall back to the game's own
auto-play instead of making a risky tap.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .cards import Card, Color, Kind, num

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"

SCREEN_W, SCREEN_H = 2880, 1729

# Fixed UI points (verified against live 2880x1729 screenshots).
POINT_DRAW_PILE = (742, 452)
POINT_CALL_UNO = (2609, 1339)
POINT_BACK = (144, 86)
POINT_GOWILD_ROOM_CARD = (1436, 789)     # lobby, 3-card layout
POINT_SINGLE_TAB = (1152, 295)
POINT_TIER_X2 = (446, 950)
POINT_QUICKSTART = (2203, 1614)
POINT_START = (1440, 1545)
POINT_SKIP_CENTER = (1440, 865)

# Wild color wheel (seen in Classic green room); fixed center UI overlay.
PICKER_COORDS = {
    Color.RED: (1531, 957),
    Color.GREEN: (1448, 717),
    Color.BLUE: (1223, 840),
    Color.YELLOW: (1417, 914),
}

# screen kind, template name, threshold, search region (x0, y0, x1, y1)
BUTTON_SPECS = [
    ("match", "call_uno", 0.70, (2300, 1050, 2880, 1620)),
    ("popup_claim", "claim_btn", 0.90, (450, 1400, 1650, 1729)),
    ("popup_claim", "claim_frame_btn", 0.88, (450, 1300, 1600, 1729)),
    ("popup_close", "rate_close", 0.72, (1800, 60, 2880, 760)),
    ("popup_close", "buy_close", 0.80, (2400, 150, 2800, 420)),
    ("popup_close", "offer_close", 0.88, (2350, 130, 2800, 430)),
    ("popup_close", "gift_close", 0.88, (2500, 40, 2880, 320)),
    ("popup_no", "no_btn", 0.90, (300, 1180, 1750, 1620)),
    ("popup_ada", "ada_next", 0.85, (1900, 1300, 2880, 1729)),
    ("popup_close", "ad_close", 0.88, (0, 1250, 900, 1600)),
    ("result", "playagain_btn", 0.90, (900, 1380, 2000, 1729)),
    ("start_confirm", "start_btn", 0.85, (900, 1380, 2000, 1729)),
    ("room", "quickstart_btn", 0.85, (1500, 1460, 2880, 1729)),
    ("lobby", "gowild_card", 0.85, (1100, 350, 1750, 1250)),
]

ACTION_CLASSES = ("reverse", "skip", "+2", "discard_all")
BLACK_CLASSES = ("+4", "wild")


@dataclass
class Screen:
    kind: str
    point: tuple[int, int] | None = None
    score: float = 0.0


@dataclass
class HandCard:
    card: Card | None
    x: int
    top: int
    confidence: float
    raw: str = ""

    @property
    def tap_point(self) -> tuple[int, int]:
        # Inside the visible left strip of the card, below the corner index.
        return (int(self.x + 55), int(min(self.top + 250, SCREEN_H - 30)))


@dataclass
class TopCard:
    card: Card | None
    color: Color | None
    confidence: float
    center: tuple[int, int]


def white_mask(im: np.ndarray) -> np.ndarray:
    b, g, r = cv2.split(im)
    mx = np.maximum(np.maximum(b, g), r)
    mn = np.minimum(np.minimum(b, g), r)
    return ((mn > 170) & ((mx - mn) < 60)).astype(np.uint8)


def _dot(a: np.ndarray, b: np.ndarray) -> float:
    af = a.astype(np.float32) / 255.0
    bf = b.astype(np.float32) / 255.0
    denom = float(np.sqrt((af * af).sum() * (bf * bf).sum())) + 1e-6
    return float((af * bf).sum() / denom)


def _norm_mask(mask: np.ndarray, size: tuple[int, int] = (48, 64)) -> np.ndarray:
    ys, xs = np.where(mask > 0)
    if len(xs) == 0:
        return np.zeros((size[1], size[0]), np.uint8)
    crop = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    crop = (crop > 0).astype(np.uint8) * 255
    return cv2.resize(crop, size, interpolation=cv2.INTER_AREA)


def _holes(mask: np.ndarray) -> int:
    m = (mask > 0).astype(np.uint8) * 255
    cnts, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:
        return 0
    h = hier[0]
    return sum(1 for i in range(len(cnts)) if h[i][3] >= 0 and cv2.contourArea(cnts[i]) > 12)


class Vision:
    GLYPH_ACCEPT = 0.55
    TOP_ACCEPT = 0.62

    def __init__(self, template_dir: Path = TEMPLATE_DIR) -> None:
        self.dir = Path(template_dir)
        meta_path = self.dir / "glyphs.json"
        if not meta_path.exists():
            raise RuntimeError(
                "Vision templates are not installed. Game-derived template images "
                "are not redistributed; see uno_bot/templates/README.md."
            )
        meta = json.loads(meta_path.read_text())
        self.glyphs: dict[str, list[np.ndarray]] = {}
        for cls, files in meta.items():
            masks = []
            for fn in files:
                m = cv2.imread(str(self.dir / fn), cv2.IMREAD_GRAYSCALE)
                if m is not None:
                    masks.append(m)
            if masks:
                self.glyphs[cls] = masks
        self.glyph_holes = {
            cls: [_holes(m) for m in masks] for cls, masks in self.glyphs.items()
        }
        self.top_glyphs: dict[str, list[np.ndarray]] = {}
        top_meta_path = self.dir / "top_glyphs.json"
        if top_meta_path.exists():
            top_meta = json.loads(top_meta_path.read_text())
            for cls, files in top_meta.items():
                masks = []
                for fn in files:
                    m = cv2.imread(str(self.dir / fn), cv2.IMREAD_GRAYSCALE)
                    if m is not None:
                        masks.append(m)
                if masks:
                    self.top_glyphs[cls] = masks
        self.buttons: dict[str, np.ndarray] = {}
        for _, name, _, _ in BUTTON_SPECS:
            t = cv2.imread(str(self.dir / f"{name}.png"))
            if t is not None:
                self.buttons[name] = t
        self.autoplay_cancel = cv2.imread(str(self.dir / "autoplay_cancel.png"))
        self.tap_to_skip = cv2.imread(str(self.dir / "tap_to_skip.png"))
        self.challenge_no = cv2.imread(str(self.dir / "challenge_no_btn.png"))

    # ------------------------------------------------------------- screen state
    def _match_button(
        self, im: np.ndarray, name: str, region: tuple[int, int, int, int] | None = None
    ) -> tuple[float, tuple[int, int]] | None:
        tmpl = self.buttons.get(name)
        if tmpl is None:
            return None
        x0, y0, x1, y1 = region or (0, 0, im.shape[1], im.shape[0])
        sub = im[y0:y1, x0:x1]
        if sub.shape[0] < tmpl.shape[0] or sub.shape[1] < tmpl.shape[1]:
            return None
        res = cv2.matchTemplate(sub, tmpl, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(res)
        pt = (loc[0] + x0 + tmpl.shape[1] // 2, loc[1] + y0 + tmpl.shape[0] // 2)
        return float(mx), pt

    def classify_screen(self, im: np.ndarray) -> Screen:
        best_unknown = 0.0
        for kind, name, thresh, region in BUTTON_SPECS:
            m = self._match_button(im, name, region)
            if m is None:
                continue
            score, pt = m
            best_unknown = max(best_unknown, score)
            if score >= thresh:
                return Screen(kind, pt, score)
        return Screen("unknown", None, best_unknown)

    # ------------------------------------------------------------- turn signal
    @staticmethod
    def gold_score(im: np.ndarray) -> int:
        crop = im[1190:1560, 180:580]
        b, g, r = cv2.split(crop)
        return int(((r > 225) & (g > 175) & (g < 235) & (b < 110) & (r - b > 120)).sum())

    def is_my_turn(self, im: np.ndarray) -> bool:
        return self.gold_score(im) > 7000

    def is_autoplay_overlay(self, im: np.ndarray) -> bool:
        if self.autoplay_cancel is None:
            return False
        x0, y0, x1, y1 = 1150, 1450, 1750, 1700
        sub = im[y0:y1, x0:x1]
        t = self.autoplay_cancel
        if sub.shape[0] < t.shape[0] or sub.shape[1] < t.shape[1]:
            return False
        res = cv2.matchTemplate(sub, t, cv2.TM_CCOEFF_NORMED)
        return float(res.max()) >= 0.85

    def challenge_prompt_point(self, im: np.ndarray) -> tuple[int, int] | None:
        """Detect the Wild Draw 4 challenge prompt; returns the NO/Draw Cards button."""
        t = self.challenge_no
        if t is None:
            return None
        x0, y0, x1, y1 = 700, 1050, 1600, 1400
        sub = im[y0:y1, x0:x1]
        if sub.shape[0] < t.shape[0] or sub.shape[1] < t.shape[1]:
            return None
        res = cv2.matchTemplate(sub, t, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(res)
        if float(mx) < 0.88:
            return None
        return (loc[0] + x0 + t.shape[1] // 2, loc[1] + y0 + t.shape[0] // 2)

    def is_skip_banner(self, im: np.ndarray) -> bool:
        """True on the post-match WIN/LOSE 'Tap to Skip' banner screen."""
        t = self.tap_to_skip
        if t is None:
            return False
        x0, y0, x1, y1 = 900, 1420, 2050, 1729
        sub = im[y0:y1, x0:x1]
        if sub.shape[0] < t.shape[0] or sub.shape[1] < t.shape[1]:
            return False
        res = cv2.matchTemplate(sub, t, cv2.TM_CCOEFF_NORMED)
        return float(res.max()) >= 0.85

    # ------------------------------------------------------------- hand cards
    @staticmethod
    def _detect_hand_boxes(im: np.ndarray) -> list[tuple[int, int]]:
        H, W = im.shape[:2]
        y0, x0, x1 = 1060, 500, 2450
        sub = im[y0:H, x0:x1]
        b, g, r = cv2.split(sub)
        gray = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
        mx = np.maximum(np.maximum(b, g), r)
        mn = np.minimum(np.minimum(b, g), r)
        white = (
            ((gray > 195) & ((mx - mn) < 55)) | ((r > 240) & (g > 220) & (b > 120))
        ).astype(np.uint8)
        hh, ww = white.shape
        col_top = np.full(ww, -1)
        col_len = np.zeros(ww, dtype=int)
        for x in range(ww):
            col = white[:, x]
            best_len, best_start = 0, -1
            start = None
            for y in range(hh):
                v = col[y]
                if v and start is None:
                    start = y
                if (not v or y == hh - 1) and start is not None:
                    end = y if not v else y + 1
                    if end - start > best_len:
                        best_len, best_start = end - start, start
                    start = None
            if best_len >= 120:
                col_top[x] = best_start + y0
                col_len[x] = best_len
        cand = np.where(col_len >= 220)[0] + x0
        groups: list[list[int]] = []
        for x in cand:
            if not groups or x - groups[-1][-1] > 8:
                groups.append([int(x)])
            else:
                groups[-1].append(int(x))
        raw = []
        for gr in groups:
            if len(gr) < 6:
                continue
            cols = np.array(gr) - x0
            lens = col_len[cols]
            tops = col_top[cols]
            good = lens >= max(220, int(lens.max() * 0.6))
            raw.append({"x": gr[0], "x1": gr[-1], "top": int(tops[good].min())})
        merged = []
        for c in raw:
            if merged and c["x"] - merged[-1]["x"] < 70:
                merged[-1]["x1"] = max(merged[-1]["x1"], c["x1"])
                merged[-1]["top"] = min(merged[-1]["top"], c["top"])
                continue
            merged.append(c)
        boxes: list[tuple[int, int]] = []
        for i, c in enumerate(merged):
            if i > 0 and c["x"] - merged[i - 1]["x"] > 230:
                continue  # right border of the last card
            boxes.append((c["x"], c["top"]))
        return boxes

    @staticmethod
    def _card_color(crop: np.ndarray) -> tuple[str, dict[str, float]]:
        h, w = crop.shape[:2]
        reg = crop[10:min(h, 170), 10:min(w, 170)]
        b, g, r = [c.astype(np.int32) for c in cv2.split(reg)]
        total = reg.shape[0] * reg.shape[1]
        stats = {
            "red": float(((r > 130) & (g < 95) & (b < 100)).sum() / total),
            "yellow": float(((r > 170) & (g > 140) & (b < 120)).sum() / total),
            "green": float(((g > 100) & (r < 120) & (b < 120) & (g > r + 30)).sum() / total),
            "blue": float(((b > 120) & (r < 90) & (b > g)).sum() / total),
            "black": float(((r < 85) & (g < 85) & (b < 90)).sum() / total),
        }
        return max(stats, key=stats.get), stats

    @staticmethod
    def _glyph_from_crop(crop: np.ndarray) -> tuple[np.ndarray | None, int]:
        m = white_mask(crop)
        m[:8, :] = 0  # ignore card's top border
        n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
        comps = []
        for i in range(1, n):
            x, y, w, h, area = stats[i]
            if area < 60:
                continue
            if w > 90 and h > 90:
                continue  # white oval art curve
            if x <= 10:
                continue
            comps.append((x, y, w, h, area, i))
        if not comps:
            return None, 0
        comps.sort(key=lambda t: t[0] + t[1])
        ax = comps[0][0] + comps[0][2] / 2.0
        ay = comps[0][1] + comps[0][3] / 2.0
        keep = np.zeros_like(m)
        for x, y, w, h, area, i in comps:
            cx, cy = x + w / 2.0, y + h / 2.0
            dist = ((cx - ax) ** 2 + (cy - ay) ** 2) ** 0.5
            # The big white oval art curve is a large component away from the
            # corner glyph; skip icons are also large but sit at the anchor.
            if dist > 65 and area > 1800 and w > 70 and h > 55:
                continue
            if abs(cx - ax) < 85 and abs(cy - ay) < 85 and w < 90 and h < 115:
                keep[lab == i] = 1
        if keep.sum() == 0:
            return None, 0
        return _norm_mask(keep), _holes(keep)

    @staticmethod
    def _card_from_class(cls: str, color_name: str) -> Card | None:
        if cls.isdigit():
            if color_name not in ("red", "yellow", "green", "blue"):
                return None
            return num(Color(color_name), int(cls))
        if color_name not in ("red", "yellow", "green", "blue", "black"):
            return None
        if cls == "reverse":
            return Card(Kind.REVERSE, color=Color(color_name)) if color_name != "black" else None
        if cls == "skip":
            return Card(Kind.SKIP, color=Color(color_name)) if color_name != "black" else None
        if cls == "+2":
            return Card(Kind.DRAW2, color=Color(color_name)) if color_name != "black" else None
        if cls == "discard_all":
            return Card(Kind.DISCARD_ALL, color=Color(color_name)) if color_name != "black" else None
        if cls == "+4":
            return Card(Kind.WILD_DRAW4)
        if cls == "wild":
            return Card(Kind.WILD)
        return None

    def _classify_candidates(
        self, glyph: np.ndarray, holes: int, color_name: str
    ) -> list[tuple[float, str]]:
        if color_name == "black":
            classes = [c for c in BLACK_CLASSES if c in self.glyphs]
        else:
            classes = [c for c in self.glyphs if c not in BLACK_CLASSES]
        out = []
        for cls in classes:
            idxs = list(range(len(self.glyphs[cls])))
            if cls.isdigit():
                matching = [i for i in idxs if self.glyph_holes[cls][i] == holes]
                if not matching:
                    continue
                idxs = matching
            score = max(_dot(glyph, self.glyphs[cls][i]) for i in idxs)
            out.append((score, cls))
        out.sort(reverse=True)
        return out

    def classify_card_crop(self, crop: np.ndarray) -> tuple[Card | None, float, str]:
        color_name, _ = self._card_color(crop)
        glyph, holes = self._glyph_from_crop(crop)
        if glyph is None:
            return None, 0.0, f"{color_name}:no-glyph"
        scores = self._classify_candidates(glyph, holes, color_name)
        if not scores:
            return None, 0.0, f"{color_name}:no-candidate"
        best_score, best_cls = scores[0]
        raw = f"{color_name}:{best_cls}@{best_score:.2f}"
        if best_score < self.GLYPH_ACCEPT:
            return None, best_score, raw
        card = self._card_from_class(best_cls, color_name)
        return card, best_score, raw

    def detect_hand(self, im: np.ndarray) -> list[HandCard]:
        out: list[HandCard] = []
        for x, top in self._detect_hand_boxes(im):
            t0 = max(0, top - 15)
            crop = im[t0:top + 210, x:x + 180]
            if crop.shape[0] < 120 or crop.shape[1] < 140:
                continue
            card, conf, raw = self.classify_card_crop(crop)
            out.append(HandCard(card=card, x=x, top=top, confidence=conf, raw=raw))
        return out

    # ------------------------------------------------------------- top discard
    @staticmethod
    def _find_top_center(im: np.ndarray) -> tuple[int, int] | None:
        x0, y0, x1, y1 = 1100, 600, 1800, 1150
        roi = im[y0:y1, x0:x1]
        b, g, r = cv2.split(roi)
        mx = np.maximum(np.maximum(b, g), r)
        mn = np.minimum(np.minimum(b, g), r)
        white = ((mn > 190) & ((mx - mn) < 50)).astype(np.uint8) * 255
        cnts, _ = cv2.findContours(white, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        best = None
        for c in cnts:
            a = cv2.contourArea(c)
            if not (25000 <= a <= 52000):
                continue
            m = cv2.moments(c)
            if m["m00"] == 0:
                continue
            cx = m["m10"] / m["m00"] + x0
            cy = m["m01"] / m["m00"] + y0
            d = ((cx - 1430) ** 2 + (cy - 870) ** 2) ** 0.5
            if d < 100 and (best is None or d < best[0]):
                best = (d, cx, cy)
        if best is None:
            return None
        return int(round(best[1])), int(round(best[2]))

    @staticmethod
    def _top_color(crop: np.ndarray, ccx: int, ccy: int) -> str:
        h, w = crop.shape[:2]
        yy, xx = np.mgrid[0:h, 0:w]
        mask = ((xx - ccx) ** 2 + (yy - ccy) ** 2) < (115 ** 2)
        reg = crop[mask]
        b, g, r = [c.astype(np.int32) for c in cv2.split(reg.reshape(-1, 1, 3))]
        n = max(1, len(r))
        stats = {
            "red": float(((r > 140) & (g < 95) & (b < 100)).sum() / n),
            "yellow": float(((r > 170) & (g > 140) & (b < 120)).sum() / n),
            "green": float(((g > 105) & (r < 120) & (b < 130) & (g > r + 30)).sum() / n),
            "blue": float(((b > 120) & (r < 90) & (b > g)).sum() / n),
            "black": float(((r < 80) & (g < 80) & (b < 85)).sum() / n),
        }
        return max(stats, key=stats.get)

    def detect_top_card(self, im: np.ndarray) -> TopCard | None:
        center = self._find_top_center(im)
        if center is None:
            return None
        cx, cy = center
        R = 180
        if cy - R < 0 or cy + R > im.shape[0] or cx - R < 0 or cx + R > im.shape[1]:
            return None
        crop = im[cy - R:cy + R, cx - R:cx + R]
        color_name = self._top_color(crop, R, R)
        if color_name == "black":
            # Wild/+4 on the discard pile: active color is not reliably readable
            # from the card face; let the game auto-play instead of guessing.
            return TopCard(card=None, color=None, confidence=0.0, center=center)
        if color_name not in ("red", "yellow", "green", "blue"):
            return None
        m = white_mask(crop)
        n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
        gm = np.zeros_like(m)
        for i in range(1, n):
            x, y, w, h, area = stats[i]
            if area < 120 or w > 145 or h > 150:
                continue
            if x <= 3 or y <= 3 or x + w >= 2 * R - 3 or y + h >= 2 * R - 3:
                continue
            if ((cent[i][0] - R) ** 2 + (cent[i][1] - R) ** 2) ** 0.5 > 85:
                continue
            gm[lab == i] = 1
        if gm.sum() == 0:
            return None
        holes = _holes(gm)
        ys, xs = np.where(gm > 0)
        base = gm[ys.min():ys.max() + 1, xs.min():xs.max() + 1] * 255
        base = cv2.copyMakeBorder(base, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=0)
        candidates: dict[str, list[np.ndarray]] = {}
        for c in self.glyphs:
            if c.isdigit():
                if holes in self.glyph_holes[c]:
                    candidates[c] = self.glyphs[c]
            elif c in ACTION_CLASSES:
                candidates[c] = self.glyphs[c]
        for c, masks in self.top_glyphs.items():
            candidates[c] = masks
        if not candidates:
            return None
        best: tuple[float, str] | None = None
        h0, w0 = base.shape
        for ang in range(0, 360, 10):
            M = cv2.getRotationMatrix2D((w0 / 2.0, h0 / 2.0), ang, 1.0)
            rot = cv2.warpAffine(base, M, (w0, h0))
            nm = _norm_mask(rot)
            for cls, masks in candidates.items():
                score = max(_dot(nm, t) for t in masks)
                if best is None or score > best[0]:
                    best = (score, cls)
        if best is None or best[0] < self.TOP_ACCEPT:
            return None
        score, cls = best
        if cls == "draw2_center":
            return TopCard(card=Card(Kind.DRAW2, color=Color(color_name)),
                           color=Color(color_name), confidence=score, center=center)
        # Action symbols on the tilted 3D discard pile are harder to separate
        # from each other; require higher confidence than for digits.
        if not cls.isdigit() and score < 0.78:
            return None
        card = self._card_from_class(cls, color_name)
        if card is None:
            return None
        return TopCard(card=card, color=Color(color_name), confidence=score, center=center)

    # ------------------------------------------------------------- color picker
    @staticmethod
    def is_color_picker(im: np.ndarray) -> bool:
        """Heuristic: bright red+green+blue wheel segments around (1400, 820)."""
        x0, y0, x1, y1 = 1050, 480, 1850, 1200
        roi = im[y0:y1, x0:x1]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        hue, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
        masks = {
            "red": ((hue < 8) | (hue > 172)),
            "green": (hue >= 50) & (hue <= 78),
            "blue": (hue >= 98) & (hue <= 125),
        }
        big = 0
        for m in masks.values():
            mm = (m & (sat > 150) & (val > 120)).astype(np.uint8)
            n, _, stats, _ = cv2.connectedComponentsWithStats(mm, 8)
            if n > 1 and int(stats[1:, 4].max()) > 40000:
                big += 1
        return big >= 3
