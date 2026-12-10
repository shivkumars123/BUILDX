import os, math, logging, re, collections
logger = logging.getLogger(__name__)

os.environ.setdefault("EZDXF_DISABLE_FONT_MANAGER", "1")
try:
    import ezdxf
    EZDXF_AVAILABLE = True
except ImportError:
    EZDXF_AVAILABLE = False
    logger.warning("ezdxf not found — using fallback parser")

from config import UNIT_TO_METER, WALL_HEIGHT_M

# ── Layer name keyword sets ────────────────────────────────────────────────────
WALL_LAYERS   = {"wall","a-wall","walls","wl","wall_line","partition","pvt-wall","a-wall-patt"}
DOOR_LAYERS   = {"door","doors","a-door","dr","door-frame","d-","opening"}
WINDOW_LAYERS = {"window","windows","win","a-window","wndw","win-frame","glazing"}
DIM_LAYERS    = {"dim","dimension","dimensions","anno-dims","a-anno-dims","defpoints"}
FURN_LAYERS   = {"furniture","furhatch","furn","fitout"}

# ── INSERT block name keywords ─────────────────────────────────────────────────
DOOR_BLOCK_KW   = ["door","wcdoor","yq_wcdoor","gate"]
WINDOW_BLOCK_KW = ["window","glazing","curtain"]


def _dist(x1, y1, x2, y2):
    return math.hypot(x2 - x1, y2 - y1)


def _polygon_area(verts):
    n = len(verts)
    if n < 3:
        return 0.0
    return abs(sum(
        verts[i][0] * verts[(i+1)%n][1] - verts[(i+1)%n][0] * verts[i][1]
        for i in range(n)
    )) / 2


def _polygon_perimeter(verts):
    n = len(verts)
    return sum(
        _dist(verts[i][0], verts[i][1], verts[(i+1)%n][0], verts[(i+1)%n][1])
        for i in range(n)
    )


def _layer_match(layer, kw_set):
    l = layer.lower().strip()
    return any(kw in l for kw in kw_set)


class DXFParser:
    def parse(self, dxf_path):
        if EZDXF_AVAILABLE:
            return self._parse_ezdxf(dxf_path)
        return self._parse_fallback(dxf_path)

    # ── ezdxf path ─────────────────────────────────────────────────────────────
    def _parse_ezdxf(self, dxf_path):
        doc   = ezdxf.readfile(dxf_path)
        msp   = doc.modelspace()
        units = doc.header.get("$INSUNITS", 0)
        scale = UNIT_TO_METER.get(units, 0.001)

        all_line_lengths  = []
        wall_line_lengths = []
        closed_poly_areas  = []
        closed_poly_perims = []
        circle_radii  = []
        arc_count     = 0
        text_items    = []
        hatch_count   = 0
        door_set      = set()
        window_set    = set()
        insert_doors  = 0
        insert_windows = 0

        for i, e in enumerate(msp):
            et    = e.dxftype()
            layer = (e.dxf.layer or "").lower().strip()

            if et == "LINE":
                sx, sy = e.dxf.start.x, e.dxf.start.y
                ex, ey = e.dxf.end.x,   e.dxf.end.y
                ln = _dist(sx, sy, ex, ey)
                if ln > 0.1:
                    all_line_lengths.append(ln)
                    if _layer_match(layer, WALL_LAYERS) and not _layer_match(layer, DIM_LAYERS):
                        wall_line_lengths.append(ln)
                if _layer_match(layer, DOOR_LAYERS):
                    door_set.add(("line", i))
                elif _layer_match(layer, WINDOW_LAYERS):
                    window_set.add(("line", i))

            elif et == "LWPOLYLINE":
                try:
                    pts = [(p[0], p[1]) for p in e.get_points()]
                    if not _layer_match(layer, FURN_LAYERS):
                        if e.closed and len(pts) >= 3:
                            a = _polygon_area(pts)
                            if a > 0:
                                closed_poly_areas.append(a)
                                closed_poly_perims.append(_polygon_perimeter(pts))
                    if _layer_match(layer, DOOR_LAYERS):
                        door_set.add(("poly", i))
                    elif _layer_match(layer, WINDOW_LAYERS):
                        window_set.add(("poly", i))
                except Exception:
                    pass

            elif et == "ARC":
                arc_count += 1
                if _layer_match(layer, DOOR_LAYERS):
                    door_set.add(("arc", i))
                elif _layer_match(layer, WINDOW_LAYERS):
                    window_set.add(("arc", i))

            elif et == "CIRCLE":
                circle_radii.append(e.dxf.radius)

            elif et == "HATCH":
                hatch_count += 1
                # Extract HATCH boundary polygon for room area
                try:
                    for path in e.paths:
                        verts = [(v.x, v.y) for v in getattr(path, 'vertices', [])]
                        if len(verts) >= 3:
                            n2 = len(verts)
                            a2 = abs(sum(verts[i][0]*verts[(i+1)%n2][1]-verts[(i+1)%n2][0]*verts[i][1] for i in range(n2)))/2
                            if a2 > 0: closed_poly_areas.append(a2)
                except Exception: pass

            elif et == "INSERT":
                bname = (e.dxf.name or "").lower()
                if any(kw in bname for kw in DOOR_BLOCK_KW):
                    insert_doors += 1
                elif any(kw in bname for kw in WINDOW_BLOCK_KW):
                    insert_windows += 1
                if _layer_match(layer, DOOR_LAYERS):
                    door_set.add(("ins_layer", i))
                elif _layer_match(layer, WINDOW_LAYERS):
                    window_set.add(("ins_layer", i))

            elif et in ("TEXT", "MTEXT"):
                try:
                    t = e.dxf.text if et == "TEXT" else e.text
                    if t:
                        text_items.append(t.strip())
                except Exception:
                    pass

        door_count   = max(len(door_set),   insert_doors)
        window_count = max(len(window_set), insert_windows)

        return self._build_features(
            scale, all_line_lengths, wall_line_lengths,
            closed_poly_areas, closed_poly_perims,
            circle_radii, arc_count, hatch_count,
            door_count, window_count, text_items
        )

    # ── fallback text parser ───────────────────────────────────────────────────
    def _parse_fallback(self, dxf_path):
        with open(dxf_path, "r", errors="ignore") as f:
            raw = f.read()

        m     = re.search(r"\$INSUNITS\s*\n\s*70\s*\n\s*(\d+)", raw)
        units = int(m.group(1)) if m else 0
        scale = UNIT_TO_METER.get(units, 0.001)

        ent_start = raw.find("\nENTITIES\n")
        ent_raw   = raw[ent_start:] if ent_start >= 0 else raw

        all_lines = []; wall_lines = []
        for blk in re.finditer(r"\n  0\nLINE\n(.*?)(?=\n  0\n|\Z)", ent_raw, re.DOTALL):
            content = blk.group(1)
            lm      = re.search(r"\n  8\n([^\n]+)", content)
            layer   = lm.group(1).strip().lower() if lm else ""
            coords  = re.findall(r"\n [12][01]\n([\-\d.]+)", content)
            if len(coords) >= 4:
                try:
                    sx,sy,ex,ey = float(coords[0]),float(coords[1]),float(coords[2]),float(coords[3])
                    ln = _dist(sx, sy, ex, ey)
                    if ln > 0.1:
                        all_lines.append(ln)
                        if _layer_match(layer, WALL_LAYERS) and not _layer_match(layer, DIM_LAYERS):
                            wall_lines.append(ln)
                except Exception:
                    pass

        circle_radii = []
        for blk in re.finditer(r"\n  0\nCIRCLE\n(.*?)(?=\n  0\n|\Z)", ent_raw, re.DOTALL):
            rm = re.search(r"\n 40\n([\d.]+)", blk.group(1))
            if rm:
                try: circle_radii.append(float(rm.group(1)))
                except: pass

        poly_areas = []; poly_perims = []
        for blk in re.finditer(r"\n  0\nLWPOLYLINE\n(.*?)(?=\n  0\n|\Z)", ent_raw, re.DOTALL):
            content = blk.group(1)
            lm      = re.search(r"\n  8\n([^\n]+)", content)
            layer   = lm.group(1).strip().lower() if lm else ""
            if _layer_match(layer, FURN_LAYERS):
                continue
            pts = re.findall(r" 10\r?\n([\-\d.]+)\r?\n 20\r?\n([\-\d.]+)", content)
            if len(pts) >= 3:
                try:
                    verts = [(float(x), float(y)) for x, y in pts]
                    a = _polygon_area(verts)
                    if a > 0:
                        poly_areas.append(a)
                        poly_perims.append(_polygon_perimeter(verts))
                except Exception:
                    pass

        texts = [
            m2.group(1).strip()
            for m2 in re.finditer(r"\n  1\n([^\n]{1,200})", ent_raw)
            if m2.group(1).strip()
        ]

        door_count = 0; window_count = 0
        for blk in re.finditer(r"\n  0\n(?:LINE|ARC|LWPOLYLINE|INSERT)\n(.*?)(?=\n  0\n|\Z)", ent_raw, re.DOTALL):
            lm    = re.search(r"\n  8\n([^\n]+)", blk.group(1))
            layer = lm.group(1).strip().lower() if lm else ""
            if _layer_match(layer, DOOR_LAYERS):
                door_count += 1
            elif _layer_match(layer, WINDOW_LAYERS):
                window_count += 1

        for bname in re.findall(r"\n  0\nINSERT\n.*?\n  2\n([^\n]+)", raw, re.DOTALL):
            bn = bname.strip().lower()
            if any(kw in bn for kw in DOOR_BLOCK_KW):
                door_count += 1
            elif any(kw in bn for kw in WINDOW_BLOCK_KW):
                window_count += 1

        # ── HATCH boundary areas — most reliable room geometry ──────────
        hatch_areas = []
        for blk in re.finditer(r"\n  0\nHATCH\n(.*?)(?=\n  0\n|\Z)", ent_raw, re.DOTALL):
            pts = re.findall(r"\n 10\n([\-\d.]+)\n 20\n([\-\d.]+)", blk.group(1))
            if len(pts) >= 3:
                try:
                    v = [(float(x),float(y)) for x,y in pts]
                    n = len(v)
                    a = abs(sum(v[i][0]*v[(i+1)%n][1]-v[(i+1)%n][0]*v[i][1] for i in range(n)))/2
                    if a > 0: hatch_areas.append(a)
                except Exception: pass
        hatch_count = raw.count("\n  0\nHATCH\n")

        return self._build_features(
            scale, all_lines, wall_lines,
            poly_areas, poly_perims,
            circle_radii, 0, hatch_count,
            door_count, window_count, texts
        )

    # ── unified feature builder ────────────────────────────────────────────────
    def _build_features(self, scale, all_line_lengths, wall_line_lengths,
                        closed_poly_areas, closed_poly_perims,
                        circle_radii, arc_count, hatch_count,
                        door_count, window_count, text_items):

        area_m2 = 0.0; area_sqft = 0.0; area_source = "geometry"

        # ── Priority 1: explicit AREA text annotation ─────────────────────────
        for t in text_items:
            m = re.search(r"AREA\s*=?\s*([\d,\.]+)\s*(SQM|SQ\.M|M2|SQFT|SQ\.FT|SFT)", t, re.I)
            if m:
                val  = float(m.group(1).replace(",", ""))
                unit = m.group(2).upper()
                if any(u in unit for u in ("SQFT", "SQ.FT", "SFT")):
                    area_sqft = val; area_m2 = val / 10.7639
                else:
                    area_m2 = val; area_sqft = val * 10.7639
                area_source = "text:area-annotation"
                logger.info("Area from text annotation: %.1f sqft", area_sqft)
                break

        # ── Priority 2: imperial room dims  N'-M" x N'-M" ────────────────────
        if area_m2 == 0.0:
            imp = re.findall(r"(\d+)'[\-\s]?(\d+)\"?\s*[xX\u00d7]\s*(\d+)'[\-\s]?(\d+)\"?",
                             " ".join(text_items))
            if imp:
                room_areas = []
                for ft1, in1, ft2, in2 in imp:
                    w = int(ft1) + int(in1) / 12
                    h = int(ft2) + int(in2) / 12
                    if 20 < w * h < 1000:
                        room_areas.append(w * h)
                if room_areas:
                    # Deduplicate: remove rooms within 12% of a larger one
                    # (same room dimensioned twice, or bay window counted twice)
                    room_areas.sort(reverse=True)
                    unique_rooms = []
                    for ra in room_areas:
                        if not any(abs(ra - u)/max(u,1) < 0.12 for u in unique_rooms):
                            unique_rooms.append(ra)
                    # 1.15x for circulation (corridors, staircase, walls)
                    area_sqft   = sum(unique_rooms) * 1.15
                    area_m2     = area_sqft / 10.7639
                    area_source = f"text:imperial-rooms({len(unique_rooms)}deduped)"
                    logger.info("Area from imperial rooms: %.1f sqft (%d unique of %d)",
                                area_sqft, len(unique_rooms), len(room_areas))
                    # Derive scale from polyline cross-match
                    if closed_poly_areas:
                        raw_s = sorted(closed_poly_areas, reverse=True)
                        for ra in raw_s[1:6]:
                            if ra <= 0: continue
                            for rs in sorted(room_areas, reverse=True)[:3]:
                                imp_ft = math.sqrt(rs / ra)
                                imp_m  = imp_ft * 0.3048
                                if 0.0001 <= imp_m <= 1.0:
                                    bld = raw_s[0] * imp_m**2 * 10.7639
                                    if area_sqft * 0.3 < bld < area_sqft * 4:
                                        scale = imp_m
                                        break

        # ── Priority 3: metric mm dims  NNNNxMMMM ─────────────────────────────
        if area_m2 == 0.0:
            mm_dims = [
                (int(a), int(b))
                for a, b in re.findall(r"(\d{3,5})[xX\u00d7](\d{3,5})", " ".join(text_items))
                if 500 <= int(a) <= 15000 and 500 <= int(b) <= 15000
            ]
            if mm_dims:
                rm2 = [a * b / 1e6 for a, b in mm_dims if 1 < a * b / 1e6 < 300]
                if rm2:
                    area_m2     = sum(rm2) * 1.30
                    area_sqft   = area_m2 * 10.7639
                    area_source = f"text:metric-mm-rooms({len(rm2)})"
                    logger.info("Area from metric mm dims: %.1f sqft", area_sqft)

        # ── Priority 4: closed polyline/HATCH geometry with smart scale ──────
        if area_m2 == 0.0 and closed_poly_areas:
            raw_areas = sorted(closed_poly_areas, reverse=True)

            # Smart scale: find scale where MEDIAN area = typical room (10-40 m2)
            # This is more reliable than "first scale that gives plausible total"
            best_scale_name = None
            best_confidence = 0
            for try_scale, name in [
                (0.001, "mm"), (0.0254, "inch"), (0.3048, "ft"), (0.01, "cm"), (1.0, "m")
            ]:
                areas_m2_try = [a * try_scale**2 for a in raw_areas]
                rooms_try = [a for a in areas_m2_try if 1.5 < a < 500]
                if len(rooms_try) < 2:
                    continue
                rooms_try.sort()
                median_m2 = rooms_try[len(rooms_try)//2]
                total_m2  = sum(rooms_try)
                # Confidence: median room in 8-60m2 = very likely correct scale
                if 8 <= median_m2 <= 60 and 20 < total_m2 < 200000:
                    confidence = len(rooms_try)  # more rooms = higher confidence
                    if confidence > best_confidence:
                        best_confidence  = confidence
                        best_scale_name  = name
                        best_scale_val   = try_scale
                        best_total_m2    = total_m2
                        best_room_count  = len(rooms_try)

            if best_scale_name:
                area_m2     = best_total_m2
                area_sqft   = area_m2 * 10.7639
                scale       = best_scale_val
                area_source = f"hatch/poly:scale={best_scale_name}({best_room_count}rooms)"
                logger.info("Area from geometry [%s]: %.1f sqft (%d rooms)",
                            best_scale_name, area_sqft, best_room_count)
            else:
                # Fallback: first scale giving plausible building area
                for try_scale, name in [(0.001,"mm"),(0.0254,"inch"),(0.3048,"ft"),(0.01,"cm"),(1.0,"m")]:
                    bld_sqft = raw_areas[0] * (try_scale**2) * 10.7639
                    if 50 < bld_sqft < 200000:
                        area_sqft = bld_sqft; area_m2 = area_sqft/10.7639
                        scale = try_scale; area_source = f"polyline:scale={name}"
                        break

        # ── Priority 5: wall perimeter last resort ────────────────────────────
        if area_m2 == 0.0:
            use = wall_line_lengths if wall_line_lengths else all_line_lengths
            if use:
                med  = sorted(use)[len(use) // 2]
                sane = [l for l in use if l < med * 500]
                wl_m = min(sum(sane) * scale, 2000)
                if wl_m > 0:
                    area_m2     = (wl_m / 4) ** 2
                    area_sqft   = area_m2 * 10.7639
                    area_source = "wall-perimeter-fallback"
                    logger.warning("Area from wall perimeter: %.1f sqft", area_sqft)

        # ── Cap ───────────────────────────────────────────────────────────────
        if area_sqft > 500000:
            area_sqft = 500000
            area_m2   = area_sqft / 10.7639

        # ── Wall length: prefer WALL-layer lines ──────────────────────────────
        use_wl = wall_line_lengths if len(wall_line_lengths) >= 5 else all_line_lengths
        if use_wl:
            s = sorted(use_wl)
            n = len(s)
            # IQR filter: keep lines within Q1-1.5*IQR to Q3+1.5*IQR
            q1 = s[n//4]; q3 = s[(3*n)//4]
            iqr = q3 - q1
            lo  = max(0, q1 - 1.5*iqr)
            hi  = q3 + 3.0*iqr   # allow longer walls (3x IQR on high end)
            filtered = [l for l in s if lo <= l <= hi] if iqr > 0 else s
            if not filtered: filtered = s  # safety fallback
            wall_length_m = min(sum(filtered) * scale, 5000)
        else:
            wall_length_m = (area_m2 ** 0.5) * 4 * 3

        # ── Door/window clamp to IS norms ─────────────────────────────────────
        max_doors   = max(3,  int(area_sqft / 120))
        max_windows = max(4,  int(area_sqft /  80))
        min_doors   = max(3,  int(area_sqft / 350))
        min_windows = max(4,  int(area_sqft / 220))
        if not (min_doors <= door_count <= max_doors):
            door_count   = max(min_doors,   min(door_count   or min_doors,   max_doors))
        if not (min_windows <= window_count <= max_windows):
            window_count = max(min_windows, min(window_count or min_windows, max_windows))

        # ── Room count — text labels with strict filters ─────────────────────────
        ROOM_KW = {"bedroom","bed room","bath","toilet","wc","kitchen","hall",
                   "living","dining","lounge","office","room","store","corridor",
                   "passage","lobby","porch","garage","verandah","terrace","study",
                   "pooja","prayer","pantry","utility","balcony","drawing"}
        SPEC_KW  = {"mm","dado","tile","flooring","specification","indicates",
                    "drawing no","except","high in","below","above","detail",
                    "note","refer","section","schedule","finish","coat","rcc"}
        # Circulation labels — real features but not countable rooms
        CIRC_KW  = {"wide passage","wide corridor","circulation","staircase",
                    "stair","lift","ramp","to terrace","to ground","to first"}
        labelled_rooms = []
        for t in text_items:
            clean = re.sub(r"\\[A-Za-z0-9;.,]+","",t).strip().lower()
            clean = re.sub(r"[{}^|]","",clean).strip()
            # Strip trailing dimension annotations e.g. "toilet x 1800" → "toilet"
            clean = re.sub(r"\s*[xX×]\s*\d+.*$","",clean).strip()
            if (len(clean) <= 25 and
                any(kw in clean for kw in ROOM_KW) and
                not any(sw in clean for sw in SPEC_KW) and
                not any(cw in clean for cw in CIRC_KW) and
                sum(1 for c in clean if c.isalpha()) / max(len(clean),1) > 0.35):
                labelled_rooms.append(clean[:25])
        # Deduplicate: unique room names only (same label = same room drawn twice)
        unique_rooms = list(dict.fromkeys(labelled_rooms))
        if len(unique_rooms) >= 2:
            room_count = len(unique_rooms)
        elif hatch_count and 2 <= hatch_count <= 40:
            room_count = hatch_count
        else:
            room_count = max(1, int(area_sqft / 200))

        # ── Perimeter ─────────────────────────────────────────────────────────
        if closed_poly_perims:
            plaus = sorted(
                [p * scale for p in closed_poly_perims if 5 <= p * scale <= 2000],
                reverse=True
            )
            perimeter_m = plaus[0] if plaus else (area_m2 ** 0.5) * 4
        else:
            perimeter_m = (area_m2 ** 0.5) * 4

        # ── Structural proxies ────────────────────────────────────────────────
        wall_thickness_m = 0.23
        wall_volume_m3   = wall_length_m * wall_thickness_m * WALL_HEIGHT_M
        slab_area_m2     = area_m2
        concrete_vol_m3  = slab_area_m2 * 0.15
        steel_qty_kg     = concrete_vol_m3 * 120
        formwork_area_m2 = slab_area_m2 * 1.2
        column_count     = max(4, int(area_m2 / 20))
        beam_length_m    = wall_length_m * 0.60
        carpet_area_sqft = area_sqft * 0.70
        floor_area_ratio = round(area_m2 / max(perimeter_m**2 / (4 * math.pi), 1), 4)
        complexity       = min(10, round(len(circle_radii) / max(1, area_sqft / 100), 2))

        logger.info(
            "Parser done: %.1f sqft (%s) | doors=%d windows=%d wall=%.1fm",
            area_sqft, area_source, door_count, window_count, wall_length_m
        )

        return {
            "total_builtup_area_sqft": round(area_sqft, 2),
            "total_builtup_area_m2":   round(area_m2, 4),
            "carpet_area_sqft":        round(carpet_area_sqft, 2),
            "total_area":              round(area_sqft, 2),
            "room_count":              room_count,
            "num_rooms":               room_count,
            "door_count":              door_count,
            "window_count":            window_count,
            "openings":                door_count + window_count,
            "wall_length_m":           round(wall_length_m, 2),
            "wall_length":             round(wall_length_m, 2),
            "wall_thickness_m":        round(wall_thickness_m, 4),
            "wall_thickness":          round(wall_thickness_m, 4),
            "wall_volume_m3":          round(wall_volume_m3, 2),
            "perimeter_m":             round(perimeter_m, 2),
            "perimeter":               round(perimeter_m, 2),
            "slab_area_m2":            round(slab_area_m2, 2),
            "slab_area":               round(slab_area_m2, 2),
            "concrete_volume_m3":      round(concrete_vol_m3, 2),
            "concrete_volume":         round(concrete_vol_m3, 2),
            "steel_qty_kg":            round(steel_qty_kg, 2),
            "steel_quantity":          round(steel_qty_kg, 2),
            "formwork_area_m2":        round(formwork_area_m2, 2),
            "formwork_area":           round(formwork_area_m2, 2),
            "column_count":            column_count,
            "footing_count":           column_count,
            "beam_length_m":           round(beam_length_m, 2),
            "beam_length":             round(beam_length_m, 2),
            "floor_area_ratio":        floor_area_ratio,
            "complexity":              complexity,
            "structural_load_estimate_t": round(area_m2 * 0.35, 2),
            "structure_complexity":    min(10, round(column_count / 2, 1)),
            "_area_source":            area_source,
            "_room_labels":            sorted(set(labelled_rooms))[:12],
        }


class PlanTypeDetector:
    ARCH_KW  = {"arch", "plan", "layout", "floor", "room", "door", "win",
                "residential", "house", "flat", "villa", "home"}
    STRCT_KW = {"struct", "beam", "column", "footing", "rcc", "slab",
                "steel", "foundation", "framing"}

    def detect(self, dxf_path):
        fname = os.path.basename(dxf_path).lower()
        a = sum(1 for k in self.ARCH_KW  if k in fname)
        s = sum(1 for k in self.STRCT_KW if k in fname)
        return "structural" if s > a else "architectural"
