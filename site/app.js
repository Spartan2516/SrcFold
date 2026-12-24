{
  // The paper strip. Panels in `open` stay flat; every other panel folds.
  const strip = document.getElementById('strip');
  const button = document.getElementById('fold');
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const wide = { count: 22, open: [4, 11, 14, 19] };
  const narrow = { count: 10, open: [2, 7] };
  const PLEAT = 0.13; // width of a folded panel, as a share of its real width
  let folded = 1; // 0 is flat, 1 is folded
  let frame = 0;

  // Repeatable "random" numbers, so the lines never jump between frames.
  const noise = (a, b) => {
    const n = Math.sin(a * 127.1 + b * 311.7) * 43758.5453;
    return n - Math.floor(n);
  };

  function draw() {
    const W = strip.clientWidth, H = strip.clientHeight;
    if (!W) return;
    const { count, open } = W < 640 ? narrow : wide;
    const squeeze = 1 - (1 - PLEAT) * folded;
    const full = (W + 24) / (open.length + (count - open.length) * squeeze);
    const depth = full * Math.sqrt(1 - squeeze * squeeze) * 0.22;
    const height = H * (0.52 + 0.26 * folded);
    const top = (H - height + depth) / 2;
    const quad = (x0, y0, x1, y1, h) =>
      `${x0.toFixed(1)},${y0.toFixed(1)} ${x1.toFixed(1)},${y1.toFixed(1)} ${x1.toFixed(1)},${(y1 + h).toFixed(1)} ${x0.toFixed(1)},${(y0 + h).toFixed(1)}`;
    let x = -12, y = top, back = true, shadows = '', panels = '';

    for (let i = 0; i < count; i++) {
      const isOpen = open.includes(i);
      const x1 = x + full * (isOpen ? 1 : squeeze);
      let y1 = y, fill = '#fff';
      if (!isOpen) {
        y1 = back ? y - depth : y + depth;
        fill = back ? `color-mix(in srgb, #ffb29d ${folded * 100}%, #fff)` : `color-mix(in srgb, #ffe3da ${folded * 100}%, #fff)`;
        back = !back;
      }
      shadows += `<polygon points="${quad(x, y + height, x1, y1 + height, 14)}" fill="#d63d1c"/>`;
      panels += `<polygon points="${quad(x, y, x1, y1, height)}" fill="${fill}" stroke="#1d1210" stroke-opacity=".28" stroke-width=".7"/>`;

      const lines = 15;
      for (let j = 0; j < lines; j++) {
        if (noise(i, j + 50) < 0.14) continue;
        const from = 0.1 + 0.09 * Math.floor(noise(i, j) * 3);
        const to = Math.min(0.9, from + 0.18 + noise(i + 9, j) * 0.55);
        const at = height * (0.08 + (j / lines) * 0.88);
        const px = t => x + (x1 - x) * t, py = t => y + (y1 - y) * t + at;
        panels += `<polygon points="${quad(px(from), py(from), px(to), py(to), height * 0.022)}" fill="#1d1210" fill-opacity="${isOpen ? 0.88 : 0.88 - 0.6 * folded}"/>`;
      }
      x = x1; y = y1;
    }
    strip.setAttribute('viewBox', `0 0 ${W} ${H}`);
    strip.innerHTML = shadows + panels;
  }

  function foldTo(target) {
    cancelAnimationFrame(frame);
    if (still.matches) { folded = target; draw(); return; }
    const from = folded, start = performance.now();
    const tick = now => {
      const t = Math.min(1, Math.max(0, (now - start) / 900));
      folded = from + (target - from) * (1 - Math.pow(1 - t, 3));
      draw();
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
  }

  let isFolded = true;
  button.hidden = false;
  button.addEventListener('click', () => {
    isFolded = !isFolded;
    button.textContent = isFolded ? 'Unfold the repository' : 'Fold it again';
    foldTo(isFolded ? 1 : 0);
  });
  const resize = new ResizeObserver(draw);
  resize.observe(strip);

  // Benchmark bars. Source: the real-commit results in the project's benchmarks folder.
  const methods = ['SrcFold, default', 'SrcFold, no imports', 'Keyword count'];
  const results = [
    ['In the first 3 files', [46.6, 46.0, 29.5]],
    ['In the first 5 files', [59.0, 56.0, 44.7]],
    ['In the first 10 files', [73.0, 71.4, 53.0]],
    ['Within 16,000 tokens', [37.5, 40.8, 23.0]],
  ];
  document.getElementById('charts').innerHTML = results.map(([title, values]) =>
    `<div><h3>${title}</h3>${values.map((v, i) =>
      `<div class="row${i ? '' : ' main'}"><span>${methods[i]}</span><i style="width:${v}%"></i><span>${v.toFixed(1)}%</span></div>`).join('')}</div>`).join('');

  // Copy buttons.
  for (const code of document.querySelectorAll('.cmds code, pre code')) {
    const text = code.textContent;
    code.innerHTML = code.innerHTML.replace(/--\w+/g, '<span class="opt">$&</span>');
    const copy = document.createElement('button');
    copy.type = 'button';
    copy.className = 'copy';
    copy.textContent = 'Copy';
    copy.setAttribute('aria-label', `Copy: ${text}`);
    copy.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(text);
        copy.textContent = 'Copied';
      } catch {
        getSelection().selectAllChildren(code);
        copy.textContent = 'Selected';
      }
      setTimeout(() => { copy.textContent = 'Copy'; }, 1800);
    });
    code.after(copy);
  }

  // Show the terminal recording only when the file is there.
  const demo = document.getElementById('demo-img');
  const show = () => { if (demo.naturalWidth) document.getElementById('demo').hidden = false; };
  demo.addEventListener('load', show);
  show();
}
