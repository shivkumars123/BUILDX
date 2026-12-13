"""
civil_suite/ai_engine.py
Thread-safe 5-Key Alternating Gemini API Balancer & Civil Engineering AI Engine.
Loads keys from environment / .env without ever storing or exposing raw secrets in code.
"""
import base64
import json
import logging
import os
import re
import threading
import time
import requests

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, '.env')

SYSTEM_INSTRUCTION = (
    "You are ConstructAI Pro's Senior Civil Engineering AI Assistant. "
    "Serve civil engineering students, site engineers, structural engineers, "
    "architects, quantity surveyors, and project managers accurately and practically. "
    "Follow Indian Standards (IS-456:2000, IS-800:2007, IS-1893:2016, IS-875, NBC-2016, "
    "CPWD DSR 2023, MoRTH) and international engineering principles. "
    "Rules:\n"
    "1. Always state formulas, units, assumptions, and code clause references.\n"
    "2. Never fabricate or guess calculated numbers; use only numbers present in the user/context data or clearly show step-by-step derivations.\n"
    "3. Distinguish preliminary guidance from final code-compliant design; remind users that licensed Civil/Structural Engineers must certify safety-critical designs.\n"
    "4. Keep responses crisp, structured with clear bullet points and tables where helpful."
)


def _load_env_file():
    """Load .env via python-dotenv or lightweight fallback without overwriting existing env vars."""
    if not os.path.exists(ENV_PATH):
        return
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_PATH, override=False)
        return
    except Exception:
        pass
    try:
        with open(ENV_PATH, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except Exception as e:
        logger.warning("Failed reading .env: %s", e)


def _mask_key(key: str) -> str:
    if not key or len(key) < 10:
        return '****'
    return f"{key[:6]}••••{key[-4:]}"


class GeminiKeyBalancer:
    """Alternates across up to N Gemini API keys with automatic cooldown & failover."""

    def __init__(self):
        self._lock = threading.Lock()
        self._keys = []
        self._next_idx = 0
        self._cooldown_until = {}
        self._stats = {}
        self.reload_keys()

    def reload_keys(self):
        _load_env_file()
        found = []
        for i in range(1, 11):
            val = os.environ.get(f'GEMINI_API_KEY_{i}', '').strip().strip('"').strip("'")
            if val and val not in found:
                found.append(val)
        extra = os.environ.get('GEMINI_API_KEYS', '').strip()
        if extra:
            for part in extra.split(','):
                val = part.strip().strip('"').strip("'")
                if val and val not in found:
                    found.append(val)
        single = os.environ.get('GEMINI_API_KEY', '').strip().strip('"').strip("'")
        if single and single not in found:
            found.append(single)

        with self._lock:
            self._keys = found
            for idx, k in enumerate(found):
                if idx not in self._stats:
                    self._stats[idx] = {
                        'slot': idx + 1,
                        'masked': _mask_key(k),
                        'requests': 0,
                        'successes': 0,
                        'errors': 0,
                        'last_status': 'ready',
                    }

    def acquire_ordered_candidates(self) -> list:
        """
        Advance round-robin pointer by 1 so consecutive requests alternate Key 1->2->3->4->5->1,
        returning ordered list of (slot_idx, key) starting with the next healthy key.
        """
        with self._lock:
            n = len(self._keys)
            if n == 0:
                return []
            start = self._next_idx % n
            self._next_idx = (self._next_idx + 1) % n
            now = time.time()

            healthy = []
            cooling = []
            for offset in range(n):
                idx = (start + offset) % n
                if self._cooldown_until.get(idx, 0) <= now:
                    healthy.append((idx, self._keys[idx]))
                else:
                    cooling.append((idx, self._keys[idx]))
            return healthy + cooling

    def record_success(self, idx: int):
        with self._lock:
            st = self._stats.get(idx)
            if st:
                st['requests'] += 1
                st['successes'] += 1
                st['last_status'] = 'ok'
            self._cooldown_until.pop(idx, None)

    def record_failure(self, idx: int, status_code: int, cooldown_sec: int = 60):
        with self._lock:
            st = self._stats.get(idx)
            if st:
                st['requests'] += 1
                st['errors'] += 1
                st['last_status'] = f'http_{status_code}'
            if status_code in (429, 500, 502, 503, 504):
                self._cooldown_until[idx] = time.time() + cooldown_sec

    def get_status(self) -> dict:
        with self._lock:
            now = time.time()
            slots = []
            for idx, k in enumerate(self._keys):
                st = dict(self._stats.get(idx, {}))
                cd = max(0, round(self._cooldown_until.get(idx, 0) - now))
                st['cooldown_sec'] = cd
                slots.append(st)
            return {
                'configured_keys': len(self._keys),
                'next_slot': (self._next_idx % len(self._keys) + 1) if self._keys else 0,
                'model': os.environ.get('GEMINI_MODEL', 'gemini-2.5-flash'),
                'slots': slots,
            }


_balancer = GeminiKeyBalancer()


def get_ai_status() -> dict:
    return _balancer.get_status()


def _call_gemini(
    contents: list,
    temperature: float = 0.3,
    max_tokens: int = 4096,
    response_mime_type: str = None,
) -> dict:
    candidates = _balancer.acquire_ordered_candidates()
    if not candidates:
        raise RuntimeError(
            "No Gemini API keys configured. Set GEMINI_API_KEY_1..5 in .env or host environment variables."
        )

    primary_model = os.environ.get('GEMINI_MODEL', 'gemini-2.5-flash').strip() or 'gemini-2.5-flash'
    models_to_try = [primary_model]
    if primary_model != 'gemini-2.0-flash':
        models_to_try.append('gemini-2.0-flash')

    gen_cfg = {
        'temperature': temperature,
        'maxOutputTokens': max_tokens,
    }
    if response_mime_type:
        gen_cfg['responseMimeType'] = response_mime_type

    payload = {
        'systemInstruction': {'parts': [{'text': SYSTEM_INSTRUCTION}]},
        'contents': contents,
        'generationConfig': gen_cfg,
    }

    last_err = None
    for slot_idx, api_key in candidates:
        for model_name in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            try:
                resp = requests.post(
                    url,
                    headers={
                        'x-goog-api-key': api_key,
                        'Content-Type': 'application/json',
                    },
                    json=payload,
                    timeout=35,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    cand = (data.get('candidates') or [{}])[0]
                    parts = (cand.get('content') or {}).get('parts') or []
                    text = '\n'.join(p.get('text', '') for p in parts if p.get('text')).strip()
                    if not text:
                        raise RuntimeError("Empty AI response returned.")
                    _balancer.record_success(slot_idx)
                    return {
                        'text': text,
                        'model': model_name,
                        'key_slot': slot_idx + 1,
                        'pool_size': len(candidates),
                    }
                if resp.status_code == 404 and model_name != models_to_try[-1]:
                    continue
                _balancer.record_failure(slot_idx, resp.status_code)
                err_msg = resp.text[:240]
                last_err = f"Slot {slot_idx + 1} HTTP {resp.status_code}: {err_msg}"
                logger.warning("Gemini key slot %d failed (%d); rotating", slot_idx + 1, resp.status_code)
                break  # move to next key in pool
            except requests.RequestException as exc:
                _balancer.record_failure(slot_idx, 503, cooldown_sec=30)
                last_err = f"Slot {slot_idx + 1} network error: {exc}"
                break

    raise RuntimeError(f"All {len(candidates)} Gemini API keys failed. Last error: {last_err}")


def ask_engineering_ai(
    prompt: str,
    history: list = None,
    context: dict = None,
    image_bytes: bytes = None,
    image_mime: str = None,
) -> dict:
    """General Civil Engineering AI Q&A with optional workspace context and multimodal image input."""
    contents = []
    for turn in (history or [])[-8:]:
        role = 'model' if turn.get('role') == 'model' else 'user'
        txt = str(turn.get('text', '')).strip()
        if txt:
            contents.append({'role': role, 'parts': [{'text': txt}]})

    parts = []
    if context:
        ctx_str = json.dumps(context, indent=2)[:8000]
        parts.append({'text': f"Active ConstructAI Pro Engineering Context:\n```json\n{ctx_str}\n```\n\nUser Question:\n{prompt}"})
    else:
        parts.append({'text': prompt})

    if image_bytes and image_mime:
        b64 = base64.b64encode(image_bytes).decode('ascii')
        parts.append({'inline_data': {'mime_type': image_mime, 'data': b64}})

    contents.append({'role': 'user', 'parts': parts})
    return _call_gemini(contents, temperature=0.25, max_tokens=2048)


MODULE_PROMPTS = {
    'estimation': (
        "Audit this construction cost estimate and BOQ as a Senior Quantity Surveyor (India / CPWD DSR / IS-456):\n"
        "1. Summarize key cost drivers (₹/sqft, material vs labour split, GST impact).\n"
        "2. Check cement/steel/concrete intensity against IS-456 & CPWD thumb rules.\n"
        "3. Provide 4 actionable value engineering & procurement cost-saving steps with realistic % impact.\n"
        "4. Note assumptions and limitations."
    ),
    'drawing': (
        "Review this 2D CAD floor plan geometry & takeoff as a Senior Architect & Structural Coordinator (NBC-2016 / IS-456):\n"
        "1. Evaluate room dimensions, circulation, and NBC-2016 minimum room/light/ventilation compliance.\n"
        "2. Review column grid alignment, wall spans, and door/window count adequacy.\n"
        "3. Suggest 3 practical layout or framing improvements."
    ),
    'modeling': (
        "Review this 3D BIM & Preliminary IS-456:2000 Structural Design as a Senior Structural Engineer:\n"
        "1. Check slab thickness & L/d ratio, beam sizing & Mu/Mu,lim ratio, column axial stress/steel %, and pad footing bearing pressure.\n"
        "2. Comment on seismic base shear (IS-1893) and concrete/steel material economy (kg steel per m³ concrete).\n"
        "3. List detailing checks (IS-13920 ductile detailing, development length, stirrups) required before GFC drawings."
    ),
    'structural': (
        "Diagnose this STAAD.Pro Frame FEA / ETABS Seismic & Modal analysis result as a Senior Structural Analyst:\n"
        "1. Highlight governing bending moments, shear forces, support reactions, and any members near/above capacity (utilization >= 0.85).\n"
        "2. If ETABS data is provided, evaluate fundamental period T1 vs code Ta, seismic vs wind base shear, and IS-1893 storey drift (<= 0.004h).\n"
        "3. Recommend targeted section/stiffness optimizations."
    ),
    'planning': (
        "Analyze this Construction CPM Schedule & S-Curve Cashflow as a Senior Planning Engineer (Primavera P6 / MS Project):\n"
        "1. Review total project duration and Critical Path activities (zero-float bottlenecks).\n"
        "2. Suggest practical fast-tracking / crashing opportunities and float utilization.\n"
        "3. Flag cashflow peaks and Indian site risks (monsoon, curing periods, long-lead MEP procurement)."
    ),
    'site': (
        "Audit these Construction Site Ops logs (DPR, WIR, RFI, NCR, Pour Cards, Concrete Cubes & HIRA) as a Senior QA/QC & HSE Manager:\n"
        "1. Evaluate daily manpower productivity trends, weather/machinery hindrances, and stalled open RFIs/NCRs.\n"
        "2. Verify concrete pour cube strength against IS-456:2000 Cl. 16.1 / IS-516 acceptance criteria and check curing/slump notes.\n"
        "3. Prioritize High-Risk HIRA hazards (>= 12 score) with hierarchy-of-controls PPE & engineering mitigations.\n"
        "4. State assumptions, clause references, and mandatory Site Engineer sign-off disclaimer."
    ),
    'survey': (
        "Inspect this Surveying & Geomatics dataset (Bowditch/Transit Traverse, Levelling RL Sheet, Contours & Cut/Fill Volumes) as a Senior Geomatics Engineer:\n"
        "1. Check linear misclosure and relative precision against urban/control survey standards (1:3000 to 1:10000).\n"
        "2. Verify Levelling arithmetic check (Sum BS - Sum FS vs Last RL - First RL) and identify potential rod-reading/turning-point anomalies.\n"
        "3. Assess Cut vs Fill earthwork balance, net borrow/spoils (m3), and haul-optimization opportunities."
    ),
    'specialized': (
        "Review these Specialized Civil Engineering calculations (IS-6403 Geotech, Retaining Wall Stability, Manning/CPHEEO Hydraulics, IRC:37/73 Highways, ECBC Building Physics):\n"
        "1. Check geotechnical bearing capacity safety factors, water-table reduction sensitivity, and retaining wall overturning/sliding >= 1.5 FOS margins.\n"
        "2. Verify Manning flow velocities (0.6-3.0 m/s self-cleansing range) and WTP/STP hydraulic retention parameters.\n"
        "3. Validate IRC:37/73 stopping sight distance & design MSA pavement thickness, and ECBC wall U-value / NBC-2016 ventilation >= 10% ratios.\n"
        "4. Explicitly call out boundary limits and laboratory soil/traffic test verification requirements."
    ),
    'indian': (
        "Audit these Indian Construction Ecosystem financials (CPWD DSR 2023 vs State PWD SOR, Works Contract GST, Tender Variance, RA Bill Deductions & RERA 70/30 Escrow):\n"
        "1. Explain regional rate drivers between CPWD base DSR and selected State PWD multiplier / local cost index.\n"
        "2. Review tender bid variance (flagging Abnormally Low Bids < -15% requiring Additional Performance Security justification).\n"
        "3. Verify RA Bill statutory deductions (IT TDS 194C, GST-TDS 2%, BOCW Cess 1%, Retention) and RERA 70% Escrow withdrawal headroom.\n"
        "4. Include compliance disclaimer requiring Chartered Accountant / Legal Contract review before billing."
    ),
}


def build_grounded_snapshot(module: str, data: dict) -> dict:
    """Compute verified deterministic engineering checks directly from live BUILDX outputs."""
    mod = (module or 'estimation').lower()
    d = data if isinstance(data, dict) else {}
    checks = []
    standards = []
    assumptions = []

    if mod == 'estimation':
        standards = ['IS-456:2000', 'NBC-2016', 'CPWD DSR 2023', 'ICE Carbon v3.0']
        area = _f(d.get('builtup_area_sqft') or d.get('total_builtup_area_sqft'))
        cost = _f(d.get('total_cost'))
        psf = _f(d.get('cost_per_sqft'))
        if area > 0:
            checks.append(f"Built-up Area: {area:,.1f} sqft")
        if cost > 0:
            checks.append(f"Estimated Base Cost: INR {cost:,.0f} ({psf:,.0f}/sqft)")
        assumptions.append('Rates reflect configured regional index & market price overrides.')

    elif mod == 'drawing':
        standards = ['NBC-2016 Part 3 & Part 8', 'IS-962 CAD Conventions']
        ents = d.get('entities') if isinstance(d.get('entities'), list) else []
        checks.append(f"Active 2D Entities: {len(ents)} ({d.get('unit', 'm')})")
        if d.get('builtup_area_sqft'):
            checks.append(f"Computed CAD Footprint: {_f(d.get('builtup_area_sqft')):,.1f} sqft")

    elif mod == 'modeling':
        standards = ['IS-456:2000', 'IS-2502:1963', 'IS-1893:2016']
        bbs = d.get('bbs') or {}
        if bbs.get('total_steel_kg'):
            checks.append(f"Total Rebar Weight (IS-2502): {_f(bbs.get('total_steel_kg')):,.1f} kg")
        clashes = d.get('clashes') or {}
        if 'total_clashes' in clashes:
            cnt = int(_f(clashes.get('total_clashes')))
            checks.append(f"BIM Clash Check: {cnt} conflict(s) detected" if cnt else "BIM Clash Check: 0 clashes detected")

    elif mod == 'structural':
        standards = ['IS-456:2000', 'IS-800:2007', 'IS-1893:2016 Cl. 7.11.1', 'IS-875 Part 3']
        et = d.get('etabs') if isinstance(d.get('etabs'), dict) else (d if 'max_drift_ratio' in d else {})
        if et.get('max_drift_ratio') is not None:
            drift = _f(et.get('max_drift_ratio'))
            ok = drift <= 0.004
            checks.append(f"ETABS Max Storey Drift: {drift:.5f} vs IS-1893 limit 0.00400 ({'PASS' if ok else 'EXCEEDS'})")
        fea = d.get('fea') if isinstance(d.get('fea'), dict) else d
        if fea.get('max_displacement_mm') is not None:
            checks.append(f"Max Nodal Deflection: {_f(fea.get('max_displacement_mm')):.2f} mm")

    elif mod == 'planning':
        standards = ['CPM Precedence Method', 'PMI EVM Practice Standard']
        if d.get('project_duration_days'):
            checks.append(f"Project Duration: {_f(d.get('project_duration_days')):.1f} days")
        evm = d.get('evm') or {}
        if evm.get('cpi') is not None and evm.get('spi') is not None:
            cpi, spi = _f(evm.get('cpi'), 1.0), _f(evm.get('spi'), 1.0)
            checks.append(f"EVM Health: CPI={cpi:.2f} ({'Under Budget' if cpi >= 1 else 'Over Budget'}), SPI={spi:.2f} ({'On/Ahead' if spi >= 1 else 'Behind Schedule'})")

    elif mod == 'site':
        standards = ['IS-456:2000 Cl. 16 (Cube Acceptance)', 'IS-1200', 'BOCW HSE Guidelines']
        recs = d.get('records') if isinstance(d.get('records'), list) else []
        open_qa = int(_f(d.get('openIssues') or sum(1 for r in recs if r.get('record_type') in ('rfi', 'ncr') and str(r.get('status', '')).lower() in ('open', 'pending'))))
        pours = int(_f(d.get('pourCount') or sum(1 for r in recs if r.get('record_type') == 'pour')))
        high_hira = sum(1 for r in recs if r.get('record_type') == 'hira' and _f((r.get('data') or {}).get('risk_score')) >= 12)
        checks.append(f"Logged Site Records: {int(_f(d.get('recordsCount') or len(recs)))} | Open RFI/NCR: {open_qa} | Pours: {pours}")
        if high_hira:
            checks.append(f"High-Risk HIRA Activities (score >= 12): {high_hira} requiring immediate engineering controls")
        if d.get('latestCrew'):
            checks.append(f"Latest Site Crew Strength: {int(_f(d.get('latestCrew')))} workers")

    elif mod == 'survey':
        standards = ['Survey of India Traverse Accuracy Norms', 'Bowditch & Transit Rules']
        trav = d.get('traverse') if isinstance(d.get('traverse'), dict) else {}
        if trav.get('linear_misclosure_m') is not None:
            checks.append(f"Traverse Misclosure: {_f(trav.get('linear_misclosure_m')):.4f} m ({trav.get('relative_precision_str', 'N/A')})")
        lvl = d.get('levelling') if isinstance(d.get('levelling'), dict) else {}
        if 'arithmetic_check_ok' in lvl:
            checks.append(f"Levelling Arithmetic Check: {'PASS' if lvl.get('arithmetic_check_ok') else 'MISMATCH'}")
        ew = d.get('earthwork') if isinstance(d.get('earthwork'), dict) else {}
        if ew.get('cut_volume_m3') is not None or ew.get('fill_volume_m3') is not None:
            checks.append(f"Earthwork Volume: Cut {_f(ew.get('cut_volume_m3')):,.1f} m3 vs Fill {_f(ew.get('fill_volume_m3')):,.1f} m3")

    elif mod == 'specialized':
        standards = ['IS-6403:1981', 'Rankine Earth Pressure', 'CPHEEO Sewerage/Water', 'IRC:37-2018', 'ECBC 2017']
        geo = d.get('geotech') or {}
        if geo.get('q_net_safe_kpa') is not None:
            checks.append(f"Geotech Net Safe SBC (IS-6403): {_f(geo.get('q_net_safe_kpa')):.1f} kPa (settlement {_f(geo.get('estimated_settlement_mm')):.1f} mm)")
        rw = d.get('retaining') or {}
        if rw.get('fos_overturning') is not None:
            checks.append(f"Retaining Wall FOS: Overturning {_f(rw.get('fos_overturning')):.2f} | Sliding {_f(rw.get('fos_sliding')):.2f}")
        hyd = d.get('hydraulics') or {}
        if hyd.get('velocity_m_s') is not None:
            v = _f(hyd.get('velocity_m_s'))
            checks.append(f"Manning Channel Velocity: {v:.2f} m/s ({'Self-cleansing OK' if 0.6 <= v <= 3.0 else 'Check scour/silting range 0.6-3.0 m/s'})")
        phy = d.get('physics') or {}
        if phy.get('wall_u_value_w_m2k') is not None:
            checks.append(f"Envelope Thermal U-Value: {_f(phy.get('wall_u_value_w_m2k')):.2f} W/m2K ({'ECBC OK' if phy.get('ecbc_u_compliant') else 'Exceeds ECBC 0.44'})")

    elif mod == 'indian':
        standards = ['CPWD DSR 2023', 'State PWD SSR', 'GST SAC 9954', 'RERA Act Sec. 4(2)(l)(D)']
        comp = d.get('dsr_comparison') or {}
        if comp.get('cpwd_total_inr') is not None:
            checks.append(f"CPWD DSR Base: INR {_f(comp.get('cpwd_total_inr')):,.0f} vs State SOR: INR {_f(comp.get('state_total_inr')):,.0f}")
        ev = d.get('tender_evaluation') or {}
        rr = ev.get('rera_escrow') or {}
        if 'compliant' in rr:
            checks.append(f"RERA 70/30 Escrow Status: {'COMPLIANT' if rr.get('compliant') else 'OVERDRAWN'} (Eligible balance INR {_f(rr.get('eligible_balance_to_withdraw_inr')):,.0f})")

    if not checks:
        checks.append(f"Workspace snapshot attached for {mod} review; verify numerical inputs and units before sign-off.")
    assumptions.append('Preliminary engineering assistance only; licensed Civil/Structural Engineer approval required.')
    return {'module': mod, 'checks': checks, 'standards': standards, 'assumptions': assumptions}


def _build_deterministic_audit(module: str, data: dict, question: str = '', err_note: str = '') -> dict:
    """Grounded deterministic fallback when live Gemini API calls are offline or unavailable."""
    snap = build_grounded_snapshot(module, data or {})
    lines = [
        f"## Grounded Engineering Review ({snap['module'].upper()})",
        f"**Applicable Standards:** {', '.join(snap['standards'])}" if snap['standards'] else "",
        "",
        "### Verified Numerical Checks",
        *[f"- {c}" for c in snap['checks']],
        "",
        "### Engineering Assumptions & Limitations",
        *[f"- {a}" for a in snap['assumptions']],
    ]
    if question:
        lines.extend(["", f"### Query Context", f"- Focus: {question}"])
    if err_note:
        lines.extend(["", f"_Live LLM unavailable ({err_note}); returned verified local engineering checks instead._"])
    return {
        'text': '\n'.join(ln for ln in lines if ln is not None),
        'model': 'grounded-deterministic',
        'key_slot': 0,
        'pool_size': len(_balancer._keys),
        'grounded_checks': snap['checks'],
    }


def analyze_module_context(module: str, data: dict, question: str = '') -> dict:
    """Run grounded domain-specific AI engineering review on live output from any BUILDX module."""
    mod_key = (module or 'estimation').lower()
    base_prompt = MODULE_PROMPTS.get(mod_key, MODULE_PROMPTS['estimation'])
    snapshot = build_grounded_snapshot(mod_key, data or {})
    if question:
        base_prompt = f"{base_prompt}\n\nAdditional Engineer Focus:\n{question}"
    try:
        res = ask_engineering_ai(
            base_prompt,
            context={'module': mod_key, 'verified_checks': snapshot, 'data': data},
        )
        res['grounded_checks'] = snapshot['checks']
        return res
    except RuntimeError as exc:
        logger.warning("analyze_module_context falling back to deterministic check: %s", exc)
        return _build_deterministic_audit(mod_key, data or {}, question=question, err_note=str(exc)[:140])


def _extract_json_object(raw_text: str) -> dict:
    """Safely extract and parse a JSON object from LLM output, tolerating fences/control chars."""
    text = (raw_text or '').strip()
    if text.startswith('```'):
        text = re.sub(r'^```[a-zA-Z]*\s*', '', text)
        text = re.sub(r'\s*```$', '', text)
    m = re.search(r'\{.*\}', text, re.DOTALL)
    candidate = m.group(0) if m else text
    try:
        return json.loads(candidate, strict=False)
    except json.JSONDecodeError:
        cleaned = re.sub(r'[\x00-\x1f]+', ' ', candidate)
        return json.loads(cleaned, strict=False)


def _f(val, default: float = 0.0) -> float:
    try:
        return float(default if val is None else val)
    except (TypeError, ValueError):
        return float(default)


def _sanitize_cad_entities(entities: list) -> list:
    clean = []
    for e in (entities or []):
        if not isinstance(e, dict):
            continue
        t = str(e.get('type', '')).lower()
        if t == 'room':
            clean.append({
                'type': 'room', 'layer': str(e.get('layer') or 'A-WALL'),
                'x': _f(e.get('x'), 0), 'y': _f(e.get('y'), 0),
                'w': max(0.2, _f(e.get('w'), 3)), 'h': max(0.2, _f(e.get('h'), 3)),
                'label': str(e.get('label', 'Room'))[:40],
            })
        elif t in ('wall', 'line', 'dim'):
            item = {
                'type': t,
                'layer': str(e.get('layer') or ('A-ANNO-DIMS' if t == 'dim' else 'A-WALL')),
                'x1': _f(e.get('x1'), 0), 'y1': _f(e.get('y1'), 0),
                'x2': _f(e.get('x2'), 0), 'y2': _f(e.get('y2'), 0),
            }
            if t == 'wall' and e.get('thickness') is not None:
                item['thickness'] = max(0.05, _f(e.get('thickness'), 0.23))
            clean.append(item)
        elif t == 'polyline':
            pts = []
            for p in (e.get('points') or []):
                if isinstance(p, dict) and 'x' in p and 'y' in p:
                    pts.append({'x': _f(p.get('x'), 0), 'y': _f(p.get('y'), 0)})
                elif isinstance(p, (list, tuple)) and len(p) >= 2:
                    pts.append({'x': _f(p[0], 0), 'y': _f(p[1], 0)})
            if len(pts) >= 2:
                clean.append({
                    'type': 'polyline',
                    'layer': str(e.get('layer') or 'A-WALL'),
                    'points': pts,
                    'closed': bool(e.get('closed', False)),
                })
        elif t == 'circle':
            clean.append({
                'type': 'circle', 'layer': str(e.get('layer') or 'A-DETAIL'),
                'x': _f(e.get('x'), 0), 'y': _f(e.get('y'), 0),
                'r': max(0.01, _f(e.get('r'), 0.5)),
            })
        elif t == 'arc':
            clean.append({
                'type': 'arc', 'layer': str(e.get('layer') or 'A-DOOR'),
                'x': _f(e.get('x'), 0), 'y': _f(e.get('y'), 0),
                'r': max(0.01, _f(e.get('r'), 0.5)),
                'a1': _f(e.get('a1'), 0), 'a2': _f(e.get('a2'), 90.0),
            })
        elif t == 'column':
            clean.append({
                'type': 'column', 'layer': str(e.get('layer') or 'S-COL'),
                'x': _f(e.get('x'), 0), 'y': _f(e.get('y'), 0),
                'size': max(0.05, _f(e.get('size'), 0.30)),
            })
        elif t in ('door', 'window'):
            clean.append({
                'type': t,
                'layer': str(e.get('layer') or ('A-DOOR' if t == 'door' else 'A-WIND')),
                'x': _f(e.get('x'), 0), 'y': _f(e.get('y'), 0),
                'width': max(0.1, _f(e.get('width'), 0.9 if t == 'door' else 1.2)),
                'angle': _f(e.get('angle'), 0),
            })
        elif t == 'text':
            clean.append({
                'type': 'text', 'layer': str(e.get('layer') or 'A-TEXT'),
                'x': _f(e.get('x'), 0), 'y': _f(e.get('y'), 0),
                'height': max(0.04, min(2.0, _f(e.get('height'), 0.22))),
                'text': str(e.get('text', 'Label'))[:80],
            })
    return clean


def _cad_bbox_and_summary(entities: list, limit: int = 250) -> tuple:
    xs, ys = [], []
    lines = []
    for i, e in enumerate(entities):
        t = e.get('type')
        if t == 'room':
            xs.extend([e['x'], e['x'] + e['w']])
            ys.extend([e['y'], e['y'] + e['h']])
        elif t in ('wall', 'line', 'dim'):
            xs.extend([e['x1'], e['x2']])
            ys.extend([e['y1'], e['y2']])
        elif t == 'polyline':
            for p in e.get('points', []):
                xs.append(p['x'])
                ys.append(p['y'])
        elif t in ('circle', 'arc'):
            xs.extend([e['x'] - e['r'], e['x'] + e['r']])
            ys.extend([e['y'] - e['r'], e['y'] + e['r']])
        elif t in ('column', 'door', 'window', 'text'):
            xs.append(e['x'])
            ys.append(e['y'])
        if i < limit:
            compact = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in e.items()}
            if t == 'polyline' and len(compact.get('points', [])) > 12:
                pts = compact['points']
                compact['points'] = pts[:6] + pts[-4:]
                compact['note'] = f"{len(pts)} pts truncated"
            lines.append(f"[{i}] {json.dumps(compact, ensure_ascii=False)}")
    bbox = [round(min(xs), 3), round(min(ys), 3), round(max(xs), 3), round(max(ys), 3)] if xs else [0, 0, 10, 10]
    if len(entities) > limit:
        lines.append(f"... ({len(entities) - limit} more entities omitted; use add/layer/translate_all/scale_all ops safely)")
    return bbox, "\n".join(lines)


def _transform_entity(e: dict, dx: float = 0.0, dy: float = 0.0, factor: float = 1.0) -> dict:
    out = dict(e)
    t = out.get('type')
    if t == 'room':
        out['x'] = out['x'] * factor + dx
        out['y'] = out['y'] * factor + dy
        out['w'] = out['w'] * factor
        out['h'] = out['h'] * factor
    elif t in ('wall', 'line', 'dim'):
        out['x1'] = out['x1'] * factor + dx
        out['y1'] = out['y1'] * factor + dy
        out['x2'] = out['x2'] * factor + dx
        out['y2'] = out['y2'] * factor + dy
    elif t == 'polyline':
        out['points'] = [{'x': p['x'] * factor + dx, 'y': p['y'] * factor + dy} for p in out.get('points', [])]
    elif t in ('circle', 'arc'):
        out['x'] = out['x'] * factor + dx
        out['y'] = out['y'] * factor + dy
        out['r'] = out['r'] * factor
    elif t == 'column':
        out['x'] = out['x'] * factor + dx
        out['y'] = out['y'] * factor + dy
        out['size'] = out['size'] * factor
    elif t in ('door', 'window'):
        out['x'] = out['x'] * factor + dx
        out['y'] = out['y'] * factor + dy
        out['width'] = out['width'] * factor
    elif t == 'text':
        out['x'] = out['x'] * factor + dx
        out['y'] = out['y'] * factor + dy
    return out


def _apply_cad_ops(base_entities: list, parsed: dict) -> list:
    """Apply incremental AI CAD patch operations onto existing entities (or accept full entities)."""
    ops = parsed.get('ops')
    if not isinstance(ops, list) or not ops:
        if isinstance(parsed.get('entities'), list) and parsed.get('entities'):
            return _sanitize_cad_entities(parsed['entities'])
        raise ValueError("AI CAD edit response contained neither 'ops' nor replacement 'entities'.")

    working = [dict(e) for e in base_entities]
    delete_set = set()

    for op_item in ops:
        if not isinstance(op_item, dict):
            continue
        action = str(op_item.get('op', '')).lower().strip()
        if action == 'add':
            ent = op_item.get('entity')
            if isinstance(ent, dict):
                cleaned = _sanitize_cad_entities([ent])
                working.extend(cleaned)
            elif isinstance(op_item.get('entities'), list):
                working.extend(_sanitize_cad_entities(op_item['entities']))
        elif action == 'update':
            try:
                idx = int(op_item.get('idx'))
            except (TypeError, ValueError):
                continue
            patch = op_item.get('patch')
            if 0 <= idx < len(working) and isinstance(patch, dict) and idx not in delete_set:
                merged = dict(working[idx])
                merged.update(patch)
                cleaned = _sanitize_cad_entities([merged])
                if cleaned:
                    working[idx] = cleaned[0]
        elif action == 'delete':
            indices = op_item.get('indices')
            if isinstance(indices, list):
                for raw_i in indices:
                    try:
                        idx = int(raw_i)
                        if 0 <= idx < len(working):
                            delete_set.add(idx)
                    except (TypeError, ValueError):
                        pass
            elif op_item.get('idx') is not None:
                try:
                    idx = int(op_item.get('idx'))
                    if 0 <= idx < len(working):
                        delete_set.add(idx)
                except (TypeError, ValueError):
                    pass
            target_layer = op_item.get('layer')
            target_type = op_item.get('type')
            target_label = op_item.get('label')
            if target_layer or target_type or target_label:
                for i, ent in enumerate(working):
                    if target_layer and ent.get('layer') != target_layer:
                        continue
                    if target_type and ent.get('type') != str(target_type).lower():
                        continue
                    if target_label and str(ent.get('label', '')).lower() != str(target_label).lower():
                        continue
                    delete_set.add(i)
        elif action == 'translate_all':
            dx = _f(op_item.get('dx'), 0)
            dy = _f(op_item.get('dy'), 0)
            working = [_transform_entity(e, dx=dx, dy=dy, factor=1.0) for e in working]
        elif action == 'scale_all':
            factor = max(0.05, min(20.0, _f(op_item.get('factor'), 1.0)))
            working = [_transform_entity(e, dx=0.0, dy=0.0, factor=factor) for e in working]

    final_list = [e for i, e in enumerate(working) if i not in delete_set]
    return _sanitize_cad_entities(final_list)


def generate_cad_plan_json(
    description: str,
    existing_entities: list = None,
    mode: str = 'auto',
    project_name: str = None,
) -> dict:
    """
    Generate or edit 2D CAD Drawing Studio JSON entities from a natural-language prompt.
    When existing_entities are supplied and mode != 'new', preserves untouched geometry
    (including imported DXF polylines, circles, arcs, walls, dimensions, rooms) via patch ops.
    """
    sanitized_existing = _sanitize_cad_entities(existing_entities or [])
    is_edit = (mode != 'new') and len(sanitized_existing) > 0

    if is_edit:
        bbox, summary_text = _cad_bbox_and_summary(sanitized_existing)
        prompt = (
            "You are modifying an existing 2D AutoCAD-style floor plan / DXF drawing.\n"
            "Coordinate system: meters, +X right, +Y down.\n"
            f"Current Project Name: {project_name or 'CAD_Drawing'}\n"
            f"Total Existing Entities: {len(sanitized_existing)} | Bounding Box [minX, minY, maxX, maxY]: {bbox}\n"
            "Indexed Entities:\n"
            f"{summary_text}\n\n"
            "Supported Entity Types:\n"
            '- room: {"type":"room","layer":"A-WALL","x":0,"y":0,"w":4,"h":3.5,"label":"Bedroom"}\n'
            '- wall/line/dim: {"type":"wall|line|dim","layer":"A-WALL","x1":0,"y1":0,"x2":4,"y2":0,"thickness":0.23}\n'
            '- polyline: {"type":"polyline","layer":"A-WALL","points":[{"x":0,"y":0},{"x":4,"y":0},{"x":4,"y":3}],"closed":false}\n'
            '- circle: {"type":"circle","layer":"A-DETAIL","x":2,"y":2,"r":0.5}\n'
            '- arc: {"type":"arc","layer":"A-DOOR","x":2,"y":2,"r":0.9,"a1":0,"a2":90}\n'
            '- column: {"type":"column","layer":"S-COL","x":0,"y":0,"size":0.3}\n'
            '- door/window: {"type":"door|window","layer":"A-DOOR|A-WIND","x":2,"y":0,"width":0.9,"angle":0}\n'
            '- text: {"type":"text","layer":"A-TEXT","x":2,"y":2,"text":"Note"}\n\n'
            "Return ONE valid JSON object that edits the drawing using incremental \"ops\" (preferred, preserves existing DXF entities) "
            "or full \"entities\" only if completely redesigning from scratch.\n"
            "Allowed ops:\n"
            '- {"op": "add", "entity": {...}}\n'
            '- {"op": "update", "idx": 0, "patch": {"w": 5.0, "label": "Master Bedroom"}}\n'
            '- {"op": "delete", "indices": [2, 3]}  (or {"op": "delete", "layer": "A-ANNO-DIMS"} / {"op": "delete", "label": "Store"})\n'
            '- {"op": "translate_all", "dx": 1.0, "dy": 0.5}\n'
            '- {"op": "scale_all", "factor": 1.2}\n\n'
            "Response Schema:\n"
            "{\n"
            '  "project_name": "string",\n'
            '  "summary": "one short line describing edits made",\n'
            '  "ops": [ ... ]\n'
            "}\n"
            "Keep all existing untouched entities intact by only outputting needed ops. Keep strings single-line.\n\n"
            f"User Edit Request: {description}"
        )
    else:
        prompt = (
            "Convert the following architectural floor plan request into a single valid JSON object.\n"
            "Coordinate system: meters, origin (0,0) top-left, +X right, +Y down. Typical plot 8m–18m.\n"
            "Schema:\n"
            "{\n"
            '  "project_name": "string",\n'
            '  "summary": "one short line",\n'
            '  "entities": [\n'
            '    {"type": "room", "layer": "A-WALL", "x": 0, "y": 0, "w": 5.0, "h": 4.0, "label": "Living Room"},\n'
            '    {"type": "column", "layer": "S-COL", "x": 0, "y": 0, "size": 0.30},\n'
            '    {"type": "door", "layer": "A-DOOR", "x": 2.0, "y": 0, "width": 0.9, "angle": 0},\n'
            '    {"type": "window", "layer": "A-WIND", "x": 0, "y": 1.5, "width": 1.5, "angle": 1.5708},\n'
            '    {"type": "dim", "layer": "A-ANNO-DIMS", "x1": 0, "y1": -0.7, "x2": 10.0, "y2": -0.7}\n'
            "  ]\n"
            "}\n"
            "Ensure rooms share walls cleanly without overlapping interiors, place columns at room corners, "
            "include doors/windows, and add outer width/depth dimension lines. Keep strings single-line.\n\n"
            f"Request: {description}"
        )

    res = _call_gemini(
        [{'role': 'user', 'parts': [{'text': prompt}]}],
        temperature=0.2,
        max_tokens=8192,
        response_mime_type='application/json',
    )
    parsed = _extract_json_object(res['text'])
    if is_edit:
        entities = _apply_cad_ops(sanitized_existing, parsed)
        default_name = project_name or 'AI_Edited_Drawing'
        default_summary = 'Applied AI edits to drawing'
    else:
        entities = _sanitize_cad_entities(parsed.get('entities', []))
        default_name = 'AI_Generated_Plan'
        default_summary = 'AI-generated layout'

    if not entities and not is_edit:
        raise ValueError("AI CAD response contained no valid geometry entities.")
    res['plan'] = {
        'project_name': str(parsed.get('project_name') or default_name)[:60],
        'summary': str(parsed.get('summary') or default_summary)[:160],
        'entities': entities,
        'edited': is_edit,
    }
    return res


def suggest_bim_spec_form(description: str, has_2d: bool = False, current_params: dict = None, cad_summary: dict = None) -> dict:
    """
    Analyze a user's 2D-to-3D prompt alongside full CAD sheet clusters (Floor Plans,
    Elevations, Sections, Structural Grids, and per-floor built-up areas) to pre-fill
    the Essential 3D BIM Specification Form with accurate level heights & wall widths.
    """
    cur = current_params or {}
    cad_sum = cad_summary if isinstance(cad_summary, dict) else {}
    elev = cad_sum.get('elevation_specs') if isinstance(cad_sum.get('elevation_specs'), dict) else {}
    cad_floors_list = cad_sum.get('floor_plans') if isinstance(cad_sum.get('floor_plans'), list) else []

    inferred_floors = max(
        int(_f(cur.get('floors'), 0)),
        int(_f(cad_sum.get('suggested_floors'), 0)),
        len(cad_floors_list),
        2 if ('villa' in description.lower() or 'g+1' in description.lower()) else 1,
    )
    inferred_floors = max(1, min(20, inferred_floors))
    base_heights = elev.get('floor_heights_m') if isinstance(elev.get('floor_heights_m'), list) and elev.get('floor_heights_m') else None
    default_fh = elev.get('floor_height_m') or cur.get('floor_height_m') or 3.1

    base = {
        'floors': inferred_floors,
        'floor_height_m': round(max(2.6, min(6.0, _f(default_fh, 3.1))), 2),
        'level_heights_m': [round(max(2.6, min(6.0, _f(h, default_fh))), 2) for h in base_heights[:inferred_floors]] if base_heights else [],
        'wall_thickness_m': round(max(0.08, min(0.60, _f(cur.get('wall_thickness_m'), 0.23))), 3),
        'int_wall_thickness_m': round(max(0.06, min(0.45, _f(cur.get('int_wall_thickness_m'), 0.115))), 3),
        'slab_thickness_m': round(max(0.10, min(0.35, _f(elev.get('slab_thickness_m') or cur.get('slab_thickness_m'), 0.15))), 3),
        'plinth_height_m': round(max(0.0, min(1.8, _f(elev.get('plinth_height_m') if elev.get('plinth_height_m') is not None else cur.get('plinth_height_m'), 0.45))), 2),
        'parapet_height_m': round(max(0.0, min(1.8, _f(elev.get('parapet_height_m') if elev.get('parapet_height_m') is not None else cur.get('parapet_height_m'), 0.90))), 2),
        'door_height_m': round(max(1.8, min(3.0, _f(elev.get('door_height_m') or cur.get('door_height_m'), 2.10))), 2),
        'window_sill_m': round(max(0.2, min(1.5, _f(elev.get('window_sill_m') or cur.get('window_sill_m'), 0.90))), 2),
        'window_height_m': round(max(0.5, min(2.4, _f(cur.get('window_height_m'), 1.20))), 2),
        'roof_type': str(elev.get('roof_type') or cur.get('roof_type') or 'flat').lower() if str(elev.get('roof_type') or cur.get('roof_type') or 'flat').lower() in ('flat', 'pitched') else 'flat',
        'concrete_grade': str(cur.get('concrete_grade', 'M25')),
        'steel_grade': str(cur.get('steel_grade', 'Fe500D')),
        'sbc_kpa': round(max(60.0, min(600.0, _f(cur.get('sbc_kpa'), 180.0))), 0),
        'use_2d_drawing': bool(has_2d),
    }

    sheet_ctx_str = json.dumps({
        'detected_views': cad_sum.get('detected_views', [])[:8],
        'floor_plans_summary': [
            {
                'level': fp.get('level_name'),
                'builtup_area_m2': fp.get('builtup_area_m2'),
                'walls': len(fp.get('cad_walls') or []),
                'columns': len(fp.get('cad_columns') or []),
            }
            for fp in cad_floors_list[:6]
        ],
        'elevation_specs': elev,
        'builtup_area_m2': cad_sum.get('builtup_area_m2'),
        'grid_axes': cad_sum.get('cad_grid'),
        'grid_lines_filtered': cad_sum.get('grid_lines_filtered_count', 0),
    }) if cad_sum else '{}'

    prompt = (
        "You are a Senior BIM Architect & Structural Engineer preparing an Essential 3D Specification Form before converting a 2D CAD sheet into 3D BIM.\n"
        f"Active 2D Drawing Available: {has_2d}\n"
        f"Whole-Sheet Analyzed Views, Elevation/Section Heights & Built-Up Zones: {sheet_ctx_str}\n"
        f"Current Defaults (already seeded from parsed Elevation/Section + Plan views): {json.dumps(base)}\n"
        "Carefully synthesize BOTH the parsed Floor Plan(s), Elevation/Section heights, Structural Grid, Built-up Footprint per level, and the User Prompt.\n"
        "- Never treat Elevation/Section lines or Structural Grid axes as extruded room walls.\n"
        "- Respect per-storey height variations if parsed from Elevation/Section or requested in the prompt via level_heights_m.\n"
        "- Provide 2-4 concise essential_notes explaining the detected Plan/Elevation/Section views, built-up separation per floor, and heights/wall widths to confirm.\n"
        "Return ONLY ONE JSON object:\n"
        "{\n"
        '  "summary": "short 1-line summary of the separated 2D-to-3D plan, elevation & built-up conversion",\n'
        '  "params": {\n'
        '    "floors": 2, "floor_height_m": 3.2, "level_heights_m": [3.2, 3.0], "wall_thickness_m": 0.23, "int_wall_thickness_m": 0.115,\n'
        '    "slab_thickness_m": 0.15, "plinth_height_m": 0.45, "parapet_height_m": 0.9, "door_height_m": 2.1,\n'
        '    "window_sill_m": 0.9, "window_height_m": 1.2, "roof_type": "flat", "concrete_grade": "M25",\n'
        '    "steel_grade": "Fe500D", "sbc_kpa": 180, "use_2d_drawing": true\n'
        '  },\n'
        '  "essential_notes": [\n'
        '    {"field": "Plan & Built-Up Separation", "advice": "Confirmed separated built-up plates per floor & grid beams"},\n'
        '    {"field": "Elevation & Section Heights", "advice": "Confirm per-storey height (m), plinth & parapet"}\n'
        '  ]\n'
        "}\n\n"
        f"User Prompt: {description or 'Mindfully separate Plan, Elevation, Section, Grid & Built-Up Area and convert into a 3D BIM model'}"
    )

    res = _call_gemini(
        [{'role': 'user', 'parts': [{'text': prompt}]}],
        temperature=0.2,
        max_tokens=2048,
        response_mime_type='application/json',
    )
    parsed = _extract_json_object(res['text'])
    p_raw = parsed.get('params') if isinstance(parsed.get('params'), dict) else {}
    conc = str(p_raw.get('concrete_grade', base['concrete_grade'])).upper()
    if conc not in ('M20', 'M25', 'M30', 'M35'):
        conc = base['concrete_grade']
    steel = str(p_raw.get('steel_grade', base['steel_grade']))
    if steel not in ('Fe415', 'Fe500D', 'Fe550'):
        steel = base['steel_grade']
    rt = str(p_raw.get('roof_type', base['roof_type'])).lower()
    if rt not in ('flat', 'pitched'):
        rt = base['roof_type']

    final_floors = max(1, min(20, int(_f(p_raw.get('floors'), base['floors']))))
    fh = round(max(2.6, min(6.0, _f(p_raw.get('floor_height_m'), base['floor_height_m']))), 2)
    raw_lh = p_raw.get('level_heights_m') if isinstance(p_raw.get('level_heights_m'), list) and p_raw.get('level_heights_m') else base['level_heights_m']
    level_heights = [round(max(2.4, min(6.5, _f(x, fh))), 2) for x in raw_lh[:final_floors]] if raw_lh else []
    wsill = round(max(0.2, min(1.5, _f(p_raw.get('window_sill_m'), base['window_sill_m']))), 2)
    spec = {
        'summary': str(parsed.get('summary') or 'AI pre-filled 3D BIM specs from whole-sheet plan & elevation')[:200],
        'params': {
            'floors': final_floors,
            'floor_height_m': fh,
            'level_heights_m': level_heights,
            'wall_thickness_m': round(max(0.08, min(0.60, _f(p_raw.get('wall_thickness_m'), base['wall_thickness_m']))), 3),
            'int_wall_thickness_m': round(max(0.06, min(0.45, _f(p_raw.get('int_wall_thickness_m'), base['int_wall_thickness_m']))), 3),
            'slab_thickness_m': round(max(0.10, min(0.35, _f(p_raw.get('slab_thickness_m'), base['slab_thickness_m']))), 3),
            'plinth_height_m': round(max(0.0, min(1.8, _f(p_raw.get('plinth_height_m'), base['plinth_height_m']))), 2),
            'parapet_height_m': round(max(0.0, min(1.8, _f(p_raw.get('parapet_height_m'), base['parapet_height_m']))), 2),
            'door_height_m': round(max(1.8, min(fh - 0.1, _f(p_raw.get('door_height_m'), base['door_height_m']))), 2),
            'window_sill_m': wsill,
            'window_height_m': round(max(0.4, min(fh - wsill - 0.1, _f(p_raw.get('window_height_m'), base['window_height_m']))), 2),
            'roof_type': rt,
            'concrete_grade': conc,
            'steel_grade': steel,
            'sbc_kpa': round(max(60.0, min(600.0, _f(p_raw.get('sbc_kpa'), base['sbc_kpa']))), 0),
            'use_2d_drawing': bool(p_raw.get('use_2d_drawing', has_2d)),
        },
        'essential_notes': parsed.get('essential_notes') if isinstance(parsed.get('essential_notes'), list) else [],
    }
    res['spec'] = spec
    return res


def apply_bim_prompt_edits(prompt_text: str, bim_elements: list, building_inputs: dict) -> dict:
    """
    When user supplies a custom 3D prompt (e.g., add porch canopy, overhead water tank, mumty, pergola,
    or resize/delete marks), generate and apply safe 3D AABB element operations onto generated BIM elements.
    """
    if not prompt_text or not prompt_text.strip():
        return {'elements': bim_elements, 'summary': 'Built parametric 3D BIM model', 'ops_applied': 0}

    L = float(building_inputs.get('length_m', 15.0))
    W = float(building_inputs.get('width_m', 12.0))
    F = int(building_inputs.get('floors', 2))
    H = float(building_inputs.get('floor_height_m', 3.1))

    sample_marks = [
        {k: el[k] for k in ('mark', 'ifc_type', 'level', 'x', 'y', 'z', 'dx', 'dy', 'dz') if k in el}
        for el in bim_elements[:80]
    ]
    prompt = (
        "You are editing a 3D BIM model centered around X=[-L/2..+L/2], Z=[-W/2..+W/2], with Y=0 at Ground and +Y UP.\n"
        f"Building Envelope: Length={L}m (X from {-L/2:.2f} to {L/2:.2f}), Width={W}m (Z from {-W/2:.2f} to {W/2:.2f}), "
        f"Floors={F}, FloorHeight={H}m, RoofY={F*H:.2f}m.\n"
        f"Sample Elements: {json.dumps(sample_marks[:40])}\n\n"
        "If the user requested custom 3D additions or targeted edits (like a front porch canopy, mumty room on roof, "
        "overhead tank, balcony slab, louver pergola, or changing/removing a specific element), return JSON \"ops\". "
        "If the parametric building + extruded 2D walls/openings/parapet already satisfy the prompt, return \"ops\": [].\n"
        "Schema:\n"
        "{\n"
        '  "summary": "short 1-line summary",\n'
        '  "ops": [\n'
        '    {"op": "add", "element": {"mark": "PORCH-1", "ifc_type": "IfcSlab", "discipline": "Architectural", "level": "Level 1", "level_idx": 1, "x": -2.0, "y": 2.9, "z": 6.0, "dx": 4.0, "dy": 0.18, "dz": 2.2, "section": "Entrance Canopy", "material": "M25"}},\n'
        '    {"op": "update", "mark": "L1-WALL-1", "patch": {"dy": 3.5}},\n'
        '    {"op": "delete", "marks": ["MEP-SHAFT-1"]}\n'
        "  ]\n"
        "}\n\n"
        f"User Prompt: {prompt_text}"
    )

    res = _call_gemini(
        [{'role': 'user', 'parts': [{'text': prompt}]}],
        temperature=0.2,
        max_tokens=4096,
        response_mime_type='application/json',
    )
    parsed = _extract_json_object(res['text'])
    ops = parsed.get('ops') if isinstance(parsed.get('ops'), list) else []

    working = [dict(el) for el in bim_elements]
    deleted_marks = set()
    ops_count = 0
    valid_ifc = {'IfcSlab', 'IfcWall', 'IfcColumn', 'IfcBeam', 'IfcFooting', 'IfcDoor', 'IfcWindow', 'IfcStair', 'IfcRoof', 'IfcDistributionFlowElement'}

    for op_item in ops:
        if not isinstance(op_item, dict):
            continue
        act = str(op_item.get('op', '')).lower().strip()
        if act == 'add' and isinstance(op_item.get('element'), dict):
            el = op_item['element']
            ifc_t = str(el.get('ifc_type', 'IfcSlab'))
            if ifc_t not in valid_ifc:
                ifc_t = 'IfcSlab'
            dx = round(max(0.08, _f(el.get('dx'), 2.0)), 3)
            dy = round(max(0.08, _f(el.get('dy'), 0.2)), 3)
            dz = round(max(0.08, _f(el.get('dz'), 2.0)), 3)
            working.append({
                'mark': str(el.get('mark', f'AI-EL-{len(working)+1}'))[:32],
                'ifc_type': ifc_t,
                'discipline': str(el.get('discipline', 'Architectural'))[:24],
                'level_idx': int(_f(el.get('level_idx'), 1)),
                'level': str(el.get('level', 'Custom 3D'))[:32],
                'x': round(_f(el.get('x'), 0), 3),
                'y': round(_f(el.get('y'), 0), 3),
                'z': round(_f(el.get('z'), 0), 3),
                'dx': dx, 'dy': dy, 'dz': dz,
                'section': str(el.get('section', 'AI Custom Element'))[:60],
                'material': str(el.get('material', 'RCC / Steel'))[:40],
                'volume_m3': round(dx * dy * dz, 3),
                'grid_ref': 'AI Custom',
            })
            ops_count += 1
        elif act == 'update' and op_item.get('mark') and isinstance(op_item.get('patch'), dict):
            target_m = str(op_item['mark'])
            p = op_item['patch']
            for item in working:
                if item.get('mark') == target_m:
                    for fk in ('x', 'y', 'z', 'dx', 'dy', 'dz'):
                        if fk in p:
                            val = _f(p[fk], item[fk])
                            item[fk] = round(max(0.05, val) if fk.startswith('d') else val, 3)
                    item['volume_m3'] = round(item['dx'] * item['dy'] * item['dz'], 3)
                    ops_count += 1
                    break
        elif act == 'delete' and isinstance(op_item.get('marks'), list):
            for m in op_item['marks']:
                deleted_marks.add(str(m))
            ops_count += 1

    final_elements = [e for e in working if e.get('mark') not in deleted_marks]
    return {
        'elements': final_elements,
        'summary': str(parsed.get('summary') or 'Applied AI 3D modifications')[:160],
        'ops_applied': ops_count,
        'key_slot': res.get('key_slot'),
        'pool_size': res.get('pool_size'),
        'model': res.get('model'),
    }


DRAFT_TEMPLATES = {
    'dpr': "Draft a structured Daily Progress Report (DPR) Executive Summary including Date, Workforce & Machinery Utilization, Physical Progress vs Target, Material Consumption, Delays/Hindrances, and Next-24h Priority Actions.",
    'rfi': "Draft a formal Request for Information (RFI) including RFI Reference, Structural/Architectural Drawing Clash or Ambiguity Statement, Applicable IS/NBC Code Clause, Contractor Proposed Detail, and Consultant Action Required.",
    'ncr': "Draft a formal Non-Conformance Report (NCR) including Defect Description, Root Cause Analysis, Referenced Tolerance/IS Standard (IS-456/IS-1200), Immediate Containment, Structural Remediation Proposal, and Re-Inspection Criteria.",
    'hira': "Draft a Hazard Identification & Risk Assessment (HIRA) Method Statement listing Activity Steps, Hazards, Pre-Control Risk Rating, Engineering/PPE Controls per BOCW Rules, Emergency Rescue Plan, and Toolbox Talk Checklist.",
    'recovery': "Draft a CPM Delay Recovery & Crashing Action Plan highlighting Critical Path Activities (Total Float = 0), Selective Resource Crashing / Overlap Shifts, Trade Sequence Adjustments, Cost Impact Notice, and Weekly Milestone Targets.",
}


def generate_site_draft(draft_type: str, context: dict = None, notes: str = '') -> dict:
    """Generate structured grounded construction site / planning documentation drafts."""
    dtype = (draft_type or 'dpr').lower().strip()
    mod = 'planning' if dtype == 'recovery' else 'site'
    snapshot = build_grounded_snapshot(mod, context or {})
    instruction = DRAFT_TEMPLATES.get(dtype, DRAFT_TEMPLATES['dpr'])
    prompt = (
        f"{instruction}\n\nVerified Workspace Summary:\n"
        + "\n".join(f"- {c}" for c in snapshot['checks'])
        + (f"\n\nField Notes / Instructions:\n{notes}" if notes else "")
    )
    try:
        res = ask_engineering_ai(prompt, context={'draft_type': dtype, 'verified_checks': snapshot, 'data': context or {}})
        res['grounded_checks'] = snapshot['checks']
        return res
    except RuntimeError as exc:
        logger.warning("generate_site_draft offline fallback (%s): %s", dtype, exc)
        fallback_lines = [
            f"## Structured {dtype.upper()} Draft (Grounded Template)",
            f"**Standards:** {', '.join(snapshot['standards'])}",
            "",
            "### Observed Workspace Metrics",
            *[f"- {c}" for c in snapshot['checks']],
            "",
            f"### Draft Notes ({dtype.upper()})",
            f"- Engineer Input: {notes or 'Standard shift log / pending inspection details'}",
            "- Verification: Inspect drawings, rebar cover, concrete slump/cube logs, and site safety controls before execution.",
            "",
            f"_Offline grounded template generated ({str(exc)[:120]}); verify and sign by Site/Project Engineer._",
        ]
        return {
            'text': '\n'.join(fallback_lines),
            'model': 'grounded-deterministic',
            'key_slot': 0,
            'pool_size': len(_balancer._keys),
            'grounded_checks': snapshot['checks'],
        }
