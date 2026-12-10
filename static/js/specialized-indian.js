/* specialized-indian.js — Geotech, Hydraulics, Highways, Building Physics & Indian Ecosystem UI */
(function () {
  'use strict';

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));

  async function safeJson(res) {
    const txt = await res.text();
    try { return JSON.parse(txt); }
    catch (_) { throw new Error(`HTTP ${res.status}: non-JSON response`); }
  }

  // ══════════════════════════════════════════════════════════════════════════
  // PART 1: SPECIALIZED ENGINEERING (#panel-specialized)
  // ══════════════════════════════════════════════════════════════════════════
  const specPanel = document.getElementById('panel-specialized');
  if (specPanel) {
    const specResults = { geotech: null, retaining: null, hydraulics: null, highway: null, physics: null };

    const sBtns = specPanel.querySelectorAll('[data-spec-sub]');
    const sIds = ['geotech', 'hydraulics', 'highway', 'physics'];
    sBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = btn.dataset.specSub;
        sBtns.forEach((b) => {
          const on = b === btn;
          b.classList.toggle('active', on);
          b.setAttribute('aria-pressed', String(on));
        });
        sIds.forEach((id) => {
          const el = document.getElementById(`spec-sub-${id}`);
          if (el) el.hidden = id !== target;
        });
      });
    });

    function showWarnBox(elId, warnings) {
      const box = document.getElementById(elId);
      if (!box) return;
      if (warnings?.length) {
        box.hidden = false;
        box.innerHTML = '<strong>⚠️ Engineering Checks:</strong> ' + warnings.map(esc).join(' · ');
      } else {
        box.hidden = true;
      }
    }

    async function runGeotech() {
      const res = await fetch('/api/specialized/geotech', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          shape: document.getElementById('geo-shape')?.value || 'square',
          width_b_m: Number(document.getElementById('geo-b')?.value || 2.0),
          length_l_m: Number(document.getElementById('geo-l')?.value || 2.0),
          depth_df_m: Number(document.getElementById('geo-df')?.value || 1.5),
          water_table_dw_m: Number(document.getElementById('geo-dw')?.value || 4.0),
          cohesion_c_kpa: Number(document.getElementById('geo-c')?.value || 15),
          phi_deg: Number(document.getElementById('geo-phi')?.value || 28),
          gamma_kn_m3: Number(document.getElementById('geo-gamma')?.value || 18),
          fos: Number(document.getElementById('geo-fos')?.value || 2.5),
        }),
      });
      const data = await safeJson(res);
      if (data.status === 'success') {
        const g = data.geotech;
        specResults.geotech = g;
        const out = document.getElementById('geo-sbc-out');
        if (out) {
          out.hidden = false;
          out.innerHTML = `<strong>${esc(g.code)}:</strong> Net Safe <strong>${g.q_net_safe_kpa} kPa</strong> | Gross Safe <strong>${g.q_gross_safe_kpa} kPa</strong> | Net Ult ${g.q_net_ultimate_kpa} kPa<br>
            Nc=${g.factors.Nc}, Nq=${g.factors.Nq}, Nγ=${g.factors.Ngamma} | Settlement Est: <strong>${g.estimated_settlement_mm} mm</strong> | Water Factors: R'w=${g.water_factors.Rw_surcharge}, Rw=${g.water_factors.Rw_base}`;
        }
        showWarnBox('geo-sbc-warn', g.warnings);
      }
    }
    document.getElementById('geo-sbc-form')?.addEventListener('submit', (e) => { e.preventDefault(); runGeotech(); });

    async function runRetainingWall() {
      const res = await fetch('/api/specialized/retaining-wall', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          height_m: Number(document.getElementById('rw-h')?.value || 4.0),
          base_width_m: Number(document.getElementById('rw-b')?.value || 2.6),
          toe_m: Number(document.getElementById('rw-toe')?.value || 0.6),
          phi_deg: Number(document.getElementById('rw-phi')?.value || 30),
          gamma_soil: Number(document.getElementById('rw-gamma')?.value || 18),
          surcharge_kpa: Number(document.getElementById('rw-sur')?.value || 10),
          allowable_sbc_kpa: Number(document.getElementById('rw-sbc')?.value || 180),
        }),
      });
      const data = await safeJson(res);
      if (data.status === 'success') {
        const r = data.retaining_wall;
        specResults.retaining = r;
        const out = document.getElementById('rw-out');
        if (out) {
          out.hidden = false;
          const badge = (ok) => ok ? '✅ PASS' : '❌ FAIL';
          out.innerHTML = `<strong>Overall Stability: ${r.overall_safe ? 'SAFE ✅' : 'REVISION REQUIRED ⚠️'}</strong> (Ka=${r.Ka})<br>
            Overturning FoS: <strong>${r.fos_overturning}</strong> (${badge(r.checks.overturning_ok)}) · Sliding FoS: <strong>${r.fos_sliding}</strong> (${badge(r.checks.sliding_ok)})<br>
            Middle-Third |e|=${Math.abs(r.eccentricity_m)}m ≤ B/6=${r.b_by_6_m}m (${badge(r.checks.middle_third_ok)}) · Bearing Toe/Heel: <strong>${r.q_toe_kpa} / ${r.q_heel_kpa} kPa</strong> (${badge(r.checks.bearing_ok)})`;
        }
      }
    }
    document.getElementById('rw-form')?.addEventListener('submit', (e) => { e.preventDefault(); runRetainingWall(); });

    async function runHydraulics() {
      const res = await fetch('/api/specialized/hydraulics', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          shape: document.getElementById('hyd-shape')?.value || 'trapezoidal',
          width_m: Number(document.getElementById('hyd-w')?.value || 1.2),
          depth_m: Number(document.getElementById('hyd-y')?.value || 0.8),
          side_slope_z: Number(document.getElementById('hyd-z')?.value || 1.0),
          pipe_dia_m: Number(document.getElementById('hyd-dia')?.value || 0.9),
          manning_n: Number(document.getElementById('hyd-n')?.value || 0.015),
          bed_slope: Number(document.getElementById('hyd-s')?.value || 0.002),
          runoff_coeff_c: Number(document.getElementById('hyd-c')?.value || 0.65),
          rainfall_mm_hr: Number(document.getElementById('hyd-i')?.value || 75),
          catchment_ha: Number(document.getElementById('hyd-area')?.value || 12),
          plant_mld: Number(document.getElementById('hyd-mld')?.value || 10),
        }),
      });
      const data = await safeJson(res);
      if (data.status === 'success') {
        const h = data.hydraulics;
        specResults.hydraulics = h;
        const ch = h.channel, sw = h.stormwater, tr = h.treatment_cpheeo;
        const out = document.getElementById('hyd-out');
        if (out) {
          out.hidden = false;
          out.innerHTML = `<strong>Manning Drain:</strong> V = <strong>${ch.velocity_m_s} m/s</strong> · Q = <strong>${ch.discharge_m3_s} m³/s</strong> (${ch.discharge_mld} MLD) · Fr = ${ch.froude_number} (${ch.regime})<br>
            <strong>Stormwater Rational Runoff:</strong> Peak Q = <strong>${sw.rational_peak_m3_s} m³/s</strong> → Drain Capacity ${sw.capacity_adequate ? 'ADEQUATE ✅' : 'UNDERSIZED ❌'}<br>
            <strong>CPHEEO ${tr.design_flow_mld} MLD Plant:</strong> Clarifier ${tr.clarifier_surface_m2} m² · Rapid Sand Filter ${tr.rapid_sand_filter_m2} m² · STP Aeration Tank ${tr.stp_aeration_tank_m3} m³`;
        }
        showWarnBox('hyd-warn', h.warnings);
      }
    }
    document.getElementById('hyd-form')?.addEventListener('submit', (e) => { e.preventDefault(); runHydraulics(); });

    async function runHighway() {
      const res = await fetch('/api/specialized/highway', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          speed_kmph: Number(document.getElementById('hwy-v')?.value || 80),
          radius_m: Number(document.getElementById('hwy-r')?.value || 250),
          deflection_deg: Number(document.getElementById('hwy-delta')?.value || 36),
          grade_pct: Number(document.getElementById('hwy-grade')?.value || 2),
          cvpd_a: Number(document.getElementById('hwy-cvpd')?.value || 1200),
          growth_pct: Number(document.getElementById('hwy-growth')?.value || 5),
          design_life_yrs: Number(document.getElementById('hwy-life')?.value || 15),
          subgrade_cbr_pct: Number(document.getElementById('hwy-cbr')?.value || 8),
        }),
      });
      const data = await safeJson(res);
      if (data.status === 'success') {
        const hw = data.highway;
        specResults.highway = hw;
        const g = hw.geometry, p = hw.pavement_irc37;
        const out = document.getElementById('hwy-out');
        if (out) {
          out.hidden = false;
          out.innerHTML = `<strong>IRC:73 Geometry:</strong> Design e = <strong>${g.superelevation_design_pct}%</strong> | SSD Upgrade/Downgrade: <strong>${g.ssd_upgrade_m} / ${g.ssd_downgrade_m} m</strong> | Tangent T=${g.tangent_T_m}m · Curve L=${g.curve_length_Lc_m}m (Min R=${g.r_min_absolute_m}m)<br>
            <strong>IRC:37-2018 Flexible Pavement:</strong> Design Traffic = <strong>${p.design_msa} MSA</strong> (CBR ${p.subgrade_cbr_pct}%) → Crust: <strong>BC ${p.bc_mm}mm + DBM ${p.dbm_mm}mm + WMM ${p.wmm_mm}mm + GSB ${p.gsb_mm}mm = ${p.total_crust_mm} mm total</strong>`;
        }
        showWarnBox('hwy-warn', hw.warnings);
      }
    }
    document.getElementById('hwy-form')?.addEventListener('submit', (e) => { e.preventDefault(); runHighway(); });

    async function runPhysics() {
      const res = await fetch('/api/specialized/physics', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          wall_mm: Number(document.getElementById('phy-wall-mm')?.value || 230),
          wall_k_w_mk: Number(document.getElementById('phy-k')?.value || 0.81),
          insulation_mm: Number(document.getElementById('phy-insul-mm')?.value || 25),
          room_area_m2: Number(document.getElementById('phy-area')?.value || 24),
          ceiling_h_m: Number(document.getElementById('phy-h')?.value || 3.0),
          window_area_m2: Number(document.getElementById('phy-win')?.value || 4.5),
          facade_area_m2: Number(document.getElementById('phy-facade')?.value || 18),
          target_ach: Number(document.getElementById('phy-ach')?.value || 4),
        }),
      });
      const data = await safeJson(res);
      if (data.status === 'success') {
        const p = data.physics;
        specResults.physics = p;
        const out = document.getElementById('phy-out');
        if (out) {
          out.hidden = false;
          out.innerHTML = `<strong>Wall U-Value:</strong> ${p.wall_u_value_w_m2k} W/m²K (ECBC ≤ 0.44: ${p.ecbc_u_compliant ? 'COMPLIANT ✅' : 'EXCEEDS ⚠️'}) · WWR: ${p.wwr_pct}%<br>
            <strong>Ventilation (NBC-2016):</strong> Openable Window Ratio = <strong>${p.openable_floor_ratio_pct}%</strong> (${p.nbc_ventilation_ok ? 'PASS ≥ 10% ✅' : 'BELOW 10% ⚠️'}) · Mechanical Airflow = <strong>${p.vent_flow_m3_hr} m³/hr</strong> (${p.vent_flow_cfm} CFM)`;
        }
        showWarnBox('phy-warn', p.warnings);
      }
    }
    document.getElementById('phy-form')?.addEventListener('submit', (e) => { e.preventDefault(); runPhysics(); });

    document.getElementById('spec-pdf-btn')?.addEventListener('click', async () => {
      const name = document.getElementById('ws-project-name')?.value || 'ConstructAI_Specialized';
      const res = await fetch('/api/specialized/export-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project_name: name, ...specResults }),
      });
      if (!res.ok) return;
      const blob = await res.blob();
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `${name.replace(/\s+/g, '_')}_Specialized.pdf`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    });

    window.getSpecializedAIContext = () => ({ ...specResults });

    runGeotech();
    runRetainingWall();
    runHydraulics();
    runHighway();
    runPhysics();
  }

  // ══════════════════════════════════════════════════════════════════════════
  // PART 2: INDIAN STANDARDS, CPWD DSR, TENDER GST & RERA (#panel-indian-codes)
  // ══════════════════════════════════════════════════════════════════════════
  const indPanel = document.getElementById('panel-indian-codes');
  if (indPanel) {
    let dsrItems = [];
    let lastDsrComp = null;
    let lastTenderEval = null;

    const iBtns = indPanel.querySelectorAll('[data-ind-sub]');
    const iIds = ['dsr', 'tender', 'codes'];
    iBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = btn.dataset.indSub;
        iBtns.forEach((b) => {
          const on = b === btn;
          b.classList.toggle('active', on);
          b.setAttribute('aria-pressed', String(on));
        });
        iIds.forEach((id) => {
          const el = document.getElementById(`ind-sub-${id}`);
          if (el) el.hidden = id !== target;
        });
      });
    });

    async function initIndianCatalog() {
      try {
        const res = await fetch('/api/indian/catalog');
        const data = await safeJson(res);
        if (data.status !== 'success') return;
        dsrItems = (data.dsr_items || []).map((x) => ({ ...x, qty: x.default_qty }));

        const stSel = document.getElementById('ind-state-select');
        if (stSel && data.states) {
          stSel.innerHTML = Object.entries(data.states)
            .map(([k, v]) => `<option value="${esc(k)}" ${k === 'karnataka_pwd' ? 'selected' : ''}>${esc(v.label)} (${v.factor.toFixed(2)}×)</option>`)
            .join('');
        }

        const codesBody = document.getElementById('ind-codes-body');
        if (codesBody) {
          codesBody.innerHTML = (data.codes || []).map((c) => `<tr>
            <td><strong>${esc(c.code)}</strong></td>
            <td>${esc(c.edition)}</td>
            <td>${esc(c.scope)}</td>
          </tr>`).join('');
        }
        const morthBody = document.getElementById('ind-morth-body');
        if (morthBody) {
          morthBody.innerHTML = (data.morth_specs || []).map((m) => `<tr>
            <td><strong>${esc(m.section)}</strong></td>
            <td>${esc(m.item)}</td>
            <td>${esc(m.requirement)}</td>
          </tr>`).join('');
        }
        await runDsrCompare();
      } catch (e) {
        console.warn('Indian catalog load failed', e);
      }
    }

    async function runDsrCompare() {
      const stateCode = document.getElementById('ind-state-select')?.value || 'karnataka_pwd';
      const idxPct = Number(document.getElementById('ind-cost-index')?.value || 0);
      const res = await fetch('/api/indian/dsr-compare', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ state_code: stateCode, items: dsrItems, cost_index_pct: idxPct }),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') return;
      const comp = data.comparison;
      lastDsrComp = comp;
      const set = (id, t) => { const el = document.getElementById(id); if (el) el.textContent = t; };
      set('ind-kpi-cpwd', `₹ ${Math.round(comp.cpwd_total_inr).toLocaleString()}`);
      set('ind-kpi-state', `₹ ${Math.round(comp.state_total_inr).toLocaleString()}`);
      set('ind-kpi-var', `${comp.variance_inr >= 0 ? '+' : ''}₹ ${Math.round(comp.variance_inr).toLocaleString()}`);
      set('ind-kpi-mult', `${comp.effective_multiplier.toFixed(3)}×`);

      const body = document.getElementById('ind-dsr-body');
      if (body) {
        body.innerHTML = comp.rows.map((r, i) => `<tr>
          <td><strong>${esc(r.dsr_code)}</strong></td>
          <td>${esc(r.description)}</td>
          <td>${esc(r.unit)}</td>
          <td><input type="number" min="0" step="1" value="${r.qty}" data-dsr-qty="${i}" style="width:76px"/></td>
          <td>₹ ${r.material_inr}</td>
          <td>₹ ${r.labour_inr}</td>
          <td>₹ ${r.machinery_inr}</td>
          <td>₹ ${r.cpoh_15pct_inr}</td>
          <td><strong>₹ ${r.cpwd_dsr_rate}</strong></td>
          <td><strong>₹ ${r.state_sor_rate}</strong></td>
          <td><strong>₹ ${Math.round(r.state_amount_inr).toLocaleString()}</strong></td>
        </tr>`).join('');
      }
      const disc = document.getElementById('ind-dsr-disclaimer');
      if (disc) disc.textContent = comp.disclaimer;
    }

    document.getElementById('ind-dsr-body')?.addEventListener('change', (e) => {
      const inp = e.target;
      const i = Number(inp.dataset.dsrQty);
      if (Number.isInteger(i) && dsrItems[i]) {
        dsrItems[i].qty = Math.max(0, Number(inp.value || 0));
        runDsrCompare();
      }
    });
    document.getElementById('ind-dsr-run')?.addEventListener('click', runDsrCompare);
    document.getElementById('ind-state-select')?.addEventListener('change', runDsrCompare);

    document.getElementById('ind-dsr-xlsx')?.addEventListener('click', async () => {
      const stateCode = document.getElementById('ind-state-select')?.value || 'karnataka_pwd';
      const idxPct = Number(document.getElementById('ind-cost-index')?.value || 0);
      const res = await fetch('/api/indian/dsr-excel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ state_code: stateCode, items: dsrItems, cost_index_pct: idxPct }),
      });
      if (!res.ok) return;
      const blob = await res.blob();
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `CPWD_DSR_${stateCode}.xlsx`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    });

    async function runTenderGstRera() {
      const res = await fetch('/api/indian/tender-gst-rera', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          engineer_estimate_inr: Number(document.getElementById('tnd-est')?.value || 10000000),
          bid_quote_inr: Number(document.getElementById('tnd-bid')?.value || 9450000),
          gst_pct: Number(document.getElementById('tnd-gst')?.value || 18),
          ra_bill_gross_inr: Number(document.getElementById('tnd-ra')?.value || 2500000),
          is_govt_employer: !!document.getElementById('tnd-govt')?.checked,
          rera_collections_inr: Number(document.getElementById('rera-coll')?.value || 50000000),
          rera_est_total_cost_inr: Number(document.getElementById('rera-total')?.value || 80000000),
          rera_land_cost_inr: Number(document.getElementById('rera-land')?.value || 20000000),
          rera_completion_pct: Number(document.getElementById('rera-pct')?.value || 45),
          rera_withdrawn_inr: Number(document.getElementById('rera-drawn')?.value || 32000000),
        }),
      });
      const data = await safeJson(res);
      if (data.status !== 'success') return;
      const ev = data.evaluation;
      lastTenderEval = ev;
      const t = ev.tender, ra = ev.ra_bill, rr = ev.rera_escrow;
      const out = document.getElementById('tnd-out');
      if (out) {
        out.hidden = false;
        out.innerHTML = `<strong>Tender Evaluation:</strong> Variance <strong>${t.variance_pct >= 0 ? '+' : ''}${t.variance_pct}%</strong> (${esc(t.bid_status)})<br>
          Contract incl. ${t.gst_pct}% GST (SAC 9954): <strong>₹ ${Math.round(t.contract_value_incl_gst_inr).toLocaleString()}</strong> · EMD (2%): ₹ ${Math.round(t.emd_inr).toLocaleString()} · PG (3%): ₹ ${Math.round(t.performance_guarantee_inr).toLocaleString()}<br>
          <strong>RA Bill Net Payable:</strong> ₹ ${Math.round(ra.net_payable_inr).toLocaleString()} (Gross + GST − Retention ₹${Math.round(ra.retention_deducted_inr).toLocaleString()} − IT TDS ₹${Math.round(ra.it_tds_194c_inr).toLocaleString()} − GST-TDS ₹${Math.round(ra.gst_tds_2pct_inr).toLocaleString()} − 1% BOCW Cess ₹${Math.round(ra.bocw_cess_1pct_inr).toLocaleString()})<br>
          <strong>RERA 70/30 Escrow Status (${rr.compliant ? 'COMPLIANT ✅' : 'OVERDRAWN ⚠️'}):</strong> Mandatory 70% Escrow: ₹${Math.round(rr.mandatory_70pct_escrow_inr).toLocaleString()} · Certified Ceiling: ₹${Math.round(rr.certified_cost_ceiling_inr).toLocaleString()} · Eligible Balance to Withdraw: <strong>₹ ${Math.round(rr.eligible_balance_to_withdraw_inr).toLocaleString()}</strong>`;
      }
    }
    document.getElementById('tnd-rera-form')?.addEventListener('submit', (e) => { e.preventDefault(); runTenderGstRera(); });

    window.getIndianCodesAIContext = () => ({
      state_code: document.getElementById('ind-state-select')?.value || 'karnataka_pwd',
      cost_index_pct: Number(document.getElementById('ind-cost-index')?.value || 0),
      dsr_comparison: lastDsrComp || {},
      tender_evaluation: lastTenderEval || {},
    });

    initIndianCatalog();
    runTenderGstRera();
  }
})();
