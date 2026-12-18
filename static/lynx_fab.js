(function () {
  const toggle = document.querySelector('[data-lynx-toggle]');
  const drawer = document.querySelector('[data-lynx-drawer]');
  const frame = document.querySelector('[data-lynx-frame]');
  if (!toggle || !drawer || !frame) return;

  const closeBtn = document.querySelector('[data-lynx-close]');
  const expandBtn = document.querySelector('[data-lynx-expand]');
  const bubble = toggle.querySelector('[data-lynx-bubble]');
  const stage = toggle.querySelector('.lynx-stage');
  const bot = toggle.querySelector('.lynx-bot');
  const paws = toggle.querySelector('.lynx-peek-paws');

  // --- Drawer wiring + KPI filter bridge ---
  const pushFilters = () => {
    try {
      if (frame.contentWindow && typeof window.__KPI_ACTIVE_FILTERS__ === 'function') {
        frame.contentWindow.postMessage({ type: 'kpi_filters', filters: window.__KPI_ACTIVE_FILTERS__() }, '*');
      }
    } catch (_) {}
  };
  frame.addEventListener('load', pushFilters);
  window.addEventListener('kpi-filters-changed', pushFilters);

  const openLynx = () => {
    if (!frame.src && frame.dataset.src) frame.src = frame.dataset.src;
    drawer.classList.add('open');
    toggle.classList.add('is-open');
    drawer.setAttribute('aria-hidden', 'false');
    pushFilters();
  };
  const closeLynx = () => {
    drawer.classList.remove('open');
    toggle.classList.remove('is-open');
    drawer.setAttribute('aria-hidden', 'true');
  };
  toggle.addEventListener('click', () => (drawer.classList.contains('open') ? closeLynx() : openLynx()));
  closeBtn?.addEventListener('click', closeLynx);
  expandBtn?.addEventListener('click', () => drawer.classList.toggle('expanded'));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && drawer.classList.contains('open')) closeLynx();
  });

  if (!bot || !stage) return;

  // --- Role-aware prompt bubbles ---
  const roleKey = toggle.dataset.lynxRole || (
    document.body.classList.contains('role-admin') || document.body.classList.contains('app-admin') ? 'admin'
    : document.body.classList.contains('role-advisor') || document.body.classList.contains('app-advisor') ? 'advisor'
    : 'student'
  );
  const promptSets = {
    student: ['Try me · Need help?', 'Ask hours, leaves & reviews', 'Ask Lynx AI anything ✨'],
    advisor: ['Try me · Need help?', 'Assign reviews, fees & leaves', 'Open Advisor Lynx AI ✨'],
    admin: ['Try me · Need help?', 'Ask KPIs, advisors & interns', 'Open Admin Lynx AI ✨'],
  };
  const prompts = promptSets[roleKey] || promptSets.student;
  let promptIdx = 0;

  // --- Articulated SVG parts ---
  const headEl = bot.querySelector('.lx-head');
  const armL = bot.querySelector('.lx-arm-l');
  const armR = bot.querySelector('.lx-arm-r');
  const legL = bot.querySelector('.lx-leg-l');
  const legR = bot.querySelector('.lx-leg-r');
  const antEl = bot.querySelector('.lx-antenna');
  const eyesHappy = bot.querySelector('.lx-eyes-happy');
  const capeEl = bot.querySelector('.lx-cape');

  const setT = (el, v) => { if (el) el.style.transform = v; };
  const lerp = (a, b, u) => a + (b - a) * u;
  const ease = (u) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * (3 - 2 * u));

  const CYCLE_MS = 11200;
  let startTs = null;
  let prevLap = -1;

  function step(ts) {
    if (!startTs) startTs = ts;
    const elapsed = ts - startTs;
    const lap = Math.floor(elapsed / CYCLE_MS);
    if (lap !== prevLap) {
      prevLap = lap;
      if (bubble) {
        promptIdx = lap % prompts.length;
        bubble.textContent = prompts[promptIdx];
      }
    }

    const p = (elapsed % CYCLE_MS) / CYCLE_MS; // 0..1 continuous infinite loop

    let x = -22, y = 46, scaleX = 1, scaleY = 1, rot = 0, op = 1;
    let aL = 0, aR = 0, lL = 0, lR = 0, headTilt = 0, capeRot = 0;
    let behind = false, peeking = false, pose = 'idle';

    if (p < 0.05) {
      // Phase 1: Hidden behind button
      const u = ease(p / 0.05);
      x = -18; y = lerp(48, 38, u); op = 0; behind = true; pose = 'hide';
    } else if (p < 0.16) {
      // Phase 2: Peek from behind rim with paws gripping front edge!
      const u = ease(Math.min(1, (p - 0.05) / 0.04));
      x = -12; y = lerp(38, 22, u); op = 1; behind = true; peeking = u > 0.55; pose = 'peek';
      headTilt = Math.sin(elapsed * 0.008) * 4;
    } else if (p < 0.24) {
      // Phase 3: Climb & hop onto top edge of pill
      const u = (p - 0.16) / 0.08;
      x = lerp(-12, -26, ease(u));
      y = u < 0.6 ? lerp(22, -10, ease(u / 0.6)) : lerp(-10, 0, ease((u - 0.6) / 0.4));
      behind = u < 0.35;
      peeking = u < 0.22;
      aL = -40 * Math.sin(u * Math.PI); aR = 40 * Math.sin(u * Math.PI);
      pose = 'jump';
    } else if (p < 0.47) {
      // Phase 4: Walk briskly left -> right across the top rim of the button
      const u = (p - 0.24) / 0.23;
      const walkSwing = Math.sin(u * Math.PI * 5);
      x = lerp(-26, 26, ease(u));
      y = -Math.abs(walkSwing) * 3.2;
      rot = 4;
      lL = walkSwing * 26;
      lR = -walkSwing * 26;
      aL = -walkSwing * 28;
      aR = walkSwing * 28;
      capeRot = 8 + walkSwing * 7;
      pose = 'walk';
    } else if (p < 0.59) {
      // Phase 5: Joyful high jump with >< happy eyes & arcs
      const u = (p - 0.47) / 0.12;
      const arc = Math.sin(u * Math.PI);
      x = lerp(26, 12, ease(u));
      y = -24 * arc;
      rot = -6 * arc;
      scaleY = 1 + 0.07 * arc;
      scaleX = 1 - 0.04 * arc;
      aL = 55 * arc; aR = -55 * arc;
      lL = 24 * arc; lR = -24 * arc;
      capeRot = 20 * arc;
      pose = 'jump';
    } else if (p < 0.74) {
      // Phase 6: Sit & chill on top rim swinging legs + ♪ note
      const u = (p - 0.59) / 0.15;
      const swing = Math.sin(u * Math.PI * 4);
      x = 12; y = 3.5;
      lL = -36 + swing * 12;
      lR = -36 - swing * 12;
      aL = 16; aR = -16;
      headTilt = swing * 4;
      pose = 'sit';
    } else if (p < 0.89) {
      // Phase 7: Walk back right -> left cleanly (mirrored direction)
      const u = (p - 0.74) / 0.15;
      const walkSwing = Math.sin(u * Math.PI * 4);
      x = lerp(12, -22, ease(u));
      y = -Math.abs(walkSwing) * 3.0;
      scaleX = -1;
      rot = 4;
      lL = walkSwing * 25;
      lR = -walkSwing * 25;
      aL = -walkSwing * 26;
      aR = walkSwing * 26;
      capeRot = 8 + walkSwing * 6;
      pose = 'walk';
    } else {
      // Phase 8: Cute peek wave & slide smoothly behind button to hide before repeat
      const u = (p - 0.89) / 0.11;
      x = -22;
      if (u < 0.35) {
        y = lerp(0, 18, ease(u / 0.35));
        behind = true; peeking = true; pose = 'peek';
      } else {
        const d = ease((u - 0.35) / 0.65);
        y = lerp(18, 48, d);
        op = 1 - d;
        behind = true; peeking = d < 0.35; pose = 'hide';
      }
    }

    // Apply classes & transforms
    stage.classList.toggle('behind', behind);
    stage.classList.toggle('peeking', peeking);
    bot.className = 'lynx-bot pose-' + pose;
    bot.style.opacity = op.toFixed(3);
    bot.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0) scaleX(${scaleX.toFixed(3)}) scaleY(${scaleY.toFixed(3)}) rotate(${rot.toFixed(1)}deg)`;

    setT(legL, `rotate(${lL.toFixed(1)}deg)`);
    setT(legR, `rotate(${lR.toFixed(1)}deg)`);
    setT(armL, `rotate(${aL.toFixed(1)}deg)`);
    setT(armR, `rotate(${aR.toFixed(1)}deg)`);
    setT(headEl, `rotate(${headTilt.toFixed(1)}deg)`);
    setT(antEl, `rotate(${(Math.sin(elapsed * 0.005) * 6).toFixed(1)}deg)`);
    setT(capeEl, `rotate(${capeRot.toFixed(1)}deg)`);

    // Natural eye blink
    if (eyesHappy) {
      const blinkCycle = elapsed % 4200;
      eyesHappy.style.transform = (blinkCycle > 4060) ? 'scaleY(0.14)' : 'scaleY(1)';
    }

    // Align paws with current x while peeking
    if (paws && peeking) {
      paws.style.transform = `translate3d(calc(-50% + ${x.toFixed(1)}px), 0, 0)`;
    }

    // Show speech bubble while robot is visible above/peeking
    if (bubble) {
      const showBubble = !drawer.classList.contains('open') && p >= 0.08 && p <= 0.89;
      bubble.classList.toggle('show', showBubble);
      const bx = Math.max(-22, Math.min(18, x * 0.45));
      const by = Math.max(-18, Math.min(8, y * 0.35));
      if (showBubble) {
        bubble.style.transform = `translate3d(${bx.toFixed(1)}px, ${by.toFixed(1)}px, 0) scale(1)`;
      } else {
        bubble.style.transform = 'translate3d(0, 6px, 0) scale(.94)';
      }
    }

    window.requestAnimationFrame(step);
  }

  window.requestAnimationFrame(step);
})();
