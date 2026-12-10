// Shared by the Twitch pages, /local and /exp-table. Only the chosen town is downloaded.
"use strict";
globalThis.TownBackground = (() => {
  const towns = {sleepywood: ['sleepywood.webp', 'sleepywood-forest.webp'], kerning: ['kerning.webp', 'kerning-sky.webp'],
    'forgotten-hollow': ['forgotten-hollow.webp'], happyville: ['happyville.webp', 'happyville-lights.svg', 'happyville-sleigh.webp', 'happyville-sky-mask.webp']};
  const body = document.body, today = new Date();
  const override = new URLSearchParams(location.search).get('background');
  const rotation = Object.keys(towns).filter(town => town !== 'happyville');
  const defaultTown = today.getMonth() === 11 ? 'happyville' : rotation[(today.getDate() - 1) % rotation.length];
  const town = Object.hasOwn(towns, override ?? '') ? override : defaultTown;
  const festive = town === 'happyville';
  const sky = document.querySelector?.('.sky');
  let load = 0;
  body.dataset.festive = 'false';
  if (festive) {
    body.insertAdjacentHTML('afterbegin', `<svg class="winter-defs" width="0" height="0" aria-hidden="true" focusable="false"><defs>
      <linearGradient id="winter-snow-shade" x2="0" y2="1"><stop stop-color="#e8f2f9"/><stop offset=".7" stop-color="#deedf6"/><stop offset="1" stop-color="#cadfec"/></linearGradient>
      <g id="winter-frost-traces"><path fill="none" stroke="currentColor" stroke-width=".7" stroke-linejoin="round" opacity="1" d="M6.2 324.6l-3 -4.1M1 154.9l1.1 -3M1 154.9l6.5 -4.7M0.9 179.6l-0.8 1.5M0.9 179.6l6.1 -8.3M2.8 304l-2.7 0.4M2.8 304l1 -5.3M7 14l-6.3 0.1M7.5 272.2l-4.7 1M9.2 266.2l-8.5 1.8M4.1 267.3l0.3 -2.6M1.2 332.8l2 0.4M1.2 332.8l-1.2 3M2 349l-0.2 -6.1M2 349l2.1 5.7M4.6 398.8l2.3 1.9M2 82.3l6.4 5.4M5.9 85.5l3.3 -1.9M0.9 309.5l-0.8 -0.6M0.9 309.5l-0.8 -5M0.9 309.5l1.9 -5.5M0.3 239.9l1.7 -0.8M0.3 239.9l1.2 5.4M3.8 292.3l-3.6 4.8M3.8 292.3l-2.7 5.8M0.1 308.9l0 -4.4M1 95.1l8 4M1 95.1l9.2 2.5M1.4 368.4l4.9 10.2M4.4 374.5l3 -1M1.4 368.4l2.6 -13.7M3 360.1l2.5 -5.7M1.2 10.4l-0.5 3.6M1.2 10.4l5.8 3.6M2 239.1l2 -5.3M2 239.1l-0.5 6.2M1.7 342.9l-1.7 -7M2.4 393.7l2.2 5.1M2.4 393.7l6 4.4M1.2 144.8l1 7.1M1.2 144.8l7.8 -0.8M4.4 136.6l2.5 0.8M1.3 260.9l0.9 -1.3M1.3 260.9l-0.6 7.1M0.1 181.1l6.9 -9.8M0.1 335.9l4.1 -0.5M3.8 298.7l-2.7 -0.7M3.8 298.7l-3.6 -1.6M4.8 333.3l-1.5 0M4.8 333.3l-0.7 2M4.3 247.3l-2.8 -2M4.3 247.3l-1.6 5.1M7.9 312.1l-7 -2.6M7.5 150.2l-5.4 1.7M6.8 231.4l-2.7 2.4M2.3 259.6l0.5 -7.2M2.3 259.6l-1.6 8.4M0.7 14l7.8 3.1M0.3 41.9l10 -0.3M0.3 41.9l11 -4.8M4.1 335.3l-0.8 -2.1M4.1 335.3l-2.9 -2.5M0.7 268l-0.5 3.9M0.7 268l2.1 5.1M2.8 273.1l-2.6 -1.3M0.8 132.2l3.6 4.4M0.8 132.2l5.1 -3.5M0.8 132.2l7 2.1M0.2 297.1l0.9 1M5.9 68.2l-3.6 -3.6M0.2 271.9l7.3 0.3"/><path fill="none" stroke="currentColor" stroke-width=".5" stroke-linejoin="round" opacity="0.412" d="M10.9 10.6l-3.8 3.4M10.9 10.6l-2.4 6.6M8.5 398.1l1.5 0.8M8.5 398.1l-1.5 2.6M6.3 378.6l7.6 2.7M6.3 378.6l7.7 5.7M6.2 324.6l3.7 2M6.2 324.6l3.1 6.1M12.3 82.4l-1 -3.6M11.3 37.1l-1 4.6M14.8 232.8l-8 -1.5M14.8 232.8l-10.8 0.9M7 14l1.5 3.2M6.3 218.3l9.5 0.5M6.3 218.3l3.6 12.3M7.5 272.2l-0.3 4.2M9.2 266.2l-1.7 6M5.3 118.4l4.3 5.9M5.3 118.4l6.8 -4.7M16 304.2l-8 7.9M16 304.2l-13.2 -0.2M4.6 398.8l3.9 -0.7M2 82.3l9.3 -3.5M7.6 80.1l3.9 -3.7M9.6 124.3l-3.7 4.4M4 354.6l6.7 -8.1M7.8 134.3l-0.9 3.1M7.8 134.3l-3.4 2.3M7.8 134.3l-1.9 -5.6M12.1 244.7l-7.8 2.6M1.2 10.4l9.7 0.2M10.8 346.5l-8.8 2.4M5.5 348l0.2 -2.5M10.8 346.5l-9 -3.6M5.3 344.4l0.2 -3.7M10 398.9l-3 1.8M8.5 17.2l3.6 0.9M9 144l-1.5 6.2M9 144l-2.1 -6.6M0.1 181.1l13.7 -3M9.3 330.7l2.3 -1.3M9.3 330.7l0.6 -4.1M9.9 326.6l1.7 2.8M12 113.7l-1.1 -6M7.1 171.3l7.1 -0.7M7.1 171.3l6.8 6.8M7.9 312.1l2.1 4.4M6.8 231.4l3.1 -0.7M13.6 97.4l-3.4 0.2M8.9 99.1l1.2 -1.4M8.9 99.1l0.9 2.8M8.9 99.1l4.7 -1.7M15.8 365.6l-14.3 2.8M12.3 415.9l-2.3 -9M11 107.7l-1.1 -5.9M7.2 276.3l3.3 0.9M14.6 65.9l-8.7 2.4M12.4 274.9l-1.9 2.3M11 88.7l-2.5 -1M11 88.7l1.3 -6.4M8.9 335.2l-4.1 -1.9M8.9 335.2l0.4 -4.5M10 406.9l-3 -6.3M9.9 101.8l0.3 -4.2M3.3 320.5l6.7 -4.1M3.3 320.5l6.6 6.1M7.2 324.2l3.3 -1.8M5.9 68.2l5.6 -3M8.5 87.7l3.8 -5.3M12.9 300.4l-9.1 -1.6M7.4 299.4l0.2 -3.3M12.1 18.1l-5 -4.1M11.6 65.2l-9.3 -0.6"/><path fill="none" stroke="currentColor" stroke-width=".5" stroke-linejoin="round" opacity="0.088" d="M10.9 10.6l6.5 1.9M13.9 178.1l3.8 1.5M13.9 178.1l0.3 -7.5M12.3 82.4l0.6 -4.2M17.1 140.8l-1 -1.9M17.1 140.8l-8.1 3.2M12.2 142.7l0.4 -2.4M11.3 37.1l2.8 2.9M14.8 232.8l-4.9 -2.2M15.6 95.3l-2 2.1M15.6 95.3l4.1 1.5M15.6 95.3l-5.4 2.4M18.1 252.3l-1 5.3M18.1 252.3l-0.7 -8.8M17.7 247l1.9 -4.8M16 304.2l-3.1 -3.8M17.4 12.5l-5.3 5.6M13.9 336.1l1.2 -2.3M13.9 336.1l2.5 1.4M18.8 326l1.2 -3.4M18.8 326l0.4 -5.6M18.8 326l-2.1 -7.7M16 138.8l-7 5.2M19.2 320.3l0.8 2.2M19.2 320.3l-2.5 -2.1M19.2 320.3l-3.7 -2M14.4 41.8l-0.3 -1.9M14.4 41.8l-4.2 -0.2M12.1 244.7l5.4 -1.2M19.2 276.8l-4 1.4M19.2 276.8l-6.8 -1.9M12 113.7l5.8 5.8M16.7 318.3l-1.2 0.1M16.7 318.3l3.3 4.3M16.9 406.6l-1.4 3.5M16.9 406.6l-6.9 0.3M15.1 333.8l1.3 3.7M14.9 191l1.9 6.7M14.9 191l2.7 -11.4M14.9 191l-1 -12.9M12.3 415.9l3.2 -5.9M17.1 257.7l2.8 11M18.8 264.3l2.6 -0.8M15.5 410.1l-5.5 -3.2M14.6 65.9l-3 -0.6M15.2 278.2l-2.7 -3.3M19.3 149.9l-2.2 -9.2M19.3 149.9l-3.3 -11.1M19.3 149.9l-11.8 0.3M11.3 78.7l1.6 -0.6M19.9 268.7l-0.7 8.1M19.9 268.7l-7.5 6.2M19.7 96.7l-6.1 0.7M19.7 96.7l-3.5 6.5M17.8 119.5l-8.3 4.8M16.2 103.2l-2.6 -5.9M16.2 103.2l-6.3 -1.4M15.3 287.8l0 -4.9M15.3 287.8l-0.1 -9.6M15.3 287.8l-4.7 -10.6M14.1 384.3l-0.1 -3M15.7 218.8l-5.9 11.8M12.2 225.9l0.8 -0.6M17.6 179.5l-3.5 -8.9M15.3 283l-0.1 -4.8M15.3 283l3.9 -6.2M10 316.4l5.5 1.9M10.3 41.7l3.8 -1.7M14 3.9l-3.1 6.7M14 3.9l3.4 8.6M16 9.1l2.7 -1.3"/></g>
      <g id="winter-frost-corner"><path fill="none" stroke="currentColor" stroke-width=".7" stroke-linejoin="round" opacity="1" d="M43.4 0l-11.7 5.4M36.5 3.3l-0.3 -1.9M24.1 6.6l-1.3 -2.8M12.5 0.4l-0.3 0.1M12.5 0.4l0.9 0M22.7 3.8l0.5 -0.7M22.7 3.8l3.6 -0.9M31.8 5.4l-4 0.4M31.8 5.4l-3.7 -3.3M12.2 0.4l1.1 -0.1M26.9 0.7l0.9 -0.5M26.9 0.7l1.2 1.5M0.2 20.1l0.8 -0.1M0.2 20.1l7.2 -0.1M26.3 2.8l1.8 -0.7M26.3 2.8l0.6 -2.2M26.3 2.8l1.5 -2.7M0 8.4l0.1 -1.3M0 8.4l2.7 0.1M0.1 7l2.6 1.4M2.8 4.8l-2.7 2.2M2.8 4.8l-0.1 3.6M12.3 4.9l0.6 0.7M12.3 4.9l1.9 -2M4.8 0.8l2.6 0.5M4.8 0.8l-2 4M13 5.6l1.2 -2.7M23.2 3l3.1 -0.2M23.2 3l0.9 3.5M27.7 0.2l0.3 2M7.4 1.3l4.8 -0.9M27.8 5.9l-1.5 -3M27.8 5.9l0.2 -3.7M2.9 34.1l4.7 -4.3M14.2 2.9l-0.8 -2.5M1 20l6.4 0"/><path fill="none" stroke="currentColor" stroke-width=".5" stroke-linejoin="round" opacity="0.412" d="M7.8 22.8l-0.6 2.8M7.8 22.8l-0.4 -2.9M7.8 22.8l2.6 -4.7M26.1 8.3l-2 -1.8M26.1 8.3l1.8 -2.5M43.4 0l-4.7 12.5M40.6 7.5l1.1 -0.5M12.2 27.8l-3.4 1.7M7.2 25.6l0.4 4.3M16.8 9l-2.5 2.1M16.8 9l-3.9 -3.5M9.2 32.9l0 0.1M9.2 32.9l2 1.2M6.5 40.9l-0.1 1.2M6.5 40.9l2.6 -3.5M8.8 29.6l-1.2 0.3M8.8 29.6l3.1 -1.1M10.4 18.1l-3 1.9M11.1 34.1l-2 -1.1M11.1 34.1l-2.1 3.3M22.9 10.2l-0.2 1.6M22.9 10.2l3.2 -1.9M6.4 42.1l2.7 -4.8M7.6 29.8l1.6 3M9.2 33l-0.4 -3.4M13 5.6l-2.4 3M10.9 9.5l-0.6 0.7M10.9 9.5l-0.3 -1M14.3 11.2l-3.4 -1.6M10.6 8.5l-0.2 1.7M9.1 37.4l0.1 -4.4M2.9 34.1l6.3 -1.1"/><path fill="none" stroke="currentColor" stroke-width=".5" stroke-linejoin="round" opacity="0.088" d="M33.3 14.7l0.2 -0.6M33.3 14.7l1.1 2M33.5 14.1l0.9 2.6M33.5 14.1l3.4 0.9M18.8 31.8l-0.6 -0.1M18.8 31.8l0 -3.2M12.2 27.8l-0.3 0.6M40.2 37.6l-1.9 0.4M17.9 42.8l-1.2 -8.4M17.2 37.7l1.8 -4.7M17.9 42.8l-8.8 -5.4M12.6 39.5l0.2 -4.1M17.9 42.8l0.9 -10.9M18.5 36.2l2.2 -5.2M37 14.9l0.7 -1.2M37 14.9l1.6 0.1M15.2 15.5l-0.8 -4.3M15.2 15.5l-4.8 2.6M34.8 22.1l-3.1 -1.4M34.8 22.1l-0.8 -4.2M16.7 34.4l1.6 -2.6M16.7 34.4l2.1 -2.5M16.7 34.4l-5.6 -0.3M19.4 19.4l1.1 -1.7M19.4 19.4l3.8 -1.9M19.4 19.4l4.4 -2.8M23.8 16.5l-0.6 0.9M23.8 16.5l-3.3 1.1M38.6 15.1l-0.9 -1.4M38.6 15.1l1.6 1.7M38.7 12.5l-1 1.2M38.7 12.5l-0.1 2.6M40.2 16.8l-3.2 -1.9M40.2 16.8l-2.5 -3.1M31.7 20.7l2.3 -2.8M31.7 20.7l-1.5 -3.4M22.7 11.8l1.1 4.7M18.3 31.7l0.6 -3M23.2 17.4l-2.7 0.2M27.7 20l2.5 -2.8M27.7 20l4 0.7M16.5 26.1l2.3 2.6M16.5 26.1l-4.3 1.7M16.5 26.1l-4.7 2.4M34.5 16.6l-0.5 1.3M34 18l-0.6 -3.3"/></g>
      <pattern id="winter-frost-left" width="16" height="420" patternUnits="userSpaceOnUse"><use href="#winter-frost-traces"/></pattern>
      <pattern id="winter-frost-right" width="16" height="420" patternUnits="userSpaceOnUse"><use href="#winter-frost-traces" transform="translate(16 420) scale(-1)"/></pattern>
      <pattern id="winter-frost-bottom" width="420" height="20" patternUnits="userSpaceOnUse"><use href="#winter-frost-traces" transform="translate(0 20) rotate(-90)"/></pattern>
    </defs></svg>`);
    const curve = points => points.slice(1).map((q, i) => {
      const p = points[i], previous = points[i - 1] ?? p, next = points[i + 2] ?? q;
      const a = i === 0 ? 0 : (q.y - previous.y) / (q.x - previous.x);
      const b = i + 2 === points.length ? 0 : (next.y - p.y) / (next.x - p.x);
      const dx = (q.x - p.x) / 3;
      return 'C' + [p.x + dx, p.y + a * dx, q.x - dx, q.y - b * dx, q.x, q.y].map(n => n.toFixed(2)).join(' ');
    }).join('');
    const drawSnow = header => {
      const width = header.clientWidth;
      if (width < 64 || !width) return;
      const snow = header.querySelector('.header-snow'), phase = Number(snow.dataset.panel) * 2.137;
      const wave = (base, amplitude, end, shift) => {
        const points = [{x:18, y:end}];
        for (let x = 42; x < width - 32; x += 16) {
          const y = base + amplitude * (.6 * Math.sin(x * .095 + phase + shift) + .4 * Math.sin(x * .041 + phase * 1.7 + shift));
          points.push({x, y});
        }
        points.push({x:width - 18, y:end});
        return points;
      };
      const top = wave(8, 4, 8, 0), bottom = wave(20.8, 2.8, 20, 1.3), white = wave(14.5, 1.4, 14, .8);
      // Rounded ends join the waves tangentially, so variation cannot create clipped points.
      snow.querySelector('.snow-shape').setAttribute('d', `M18 8${curve(top)}C${width - 9} 8 ${width - 3} 16 ${width - 3} 22C${width - 3} 27 ${width - 10} 20 ${width - 18} 20${curve(bottom.reverse())}C10 20 3 27 3 22C3 16 9 8 18 8Z`);
      snow.querySelector('.snow-surface').setAttribute('d', `M0 0H${width}V14H${width - 18}${curve(white.reverse())}H0Z`);
    };
    const snowResize = new ResizeObserver(entries => {
      for (const {target} of entries) drawSnow(target);
    });
    document.querySelectorAll('.board > .board-header').forEach((header, index) => {
      header.parentElement.insertAdjacentHTML('afterbegin', '<svg class="panel-frost" aria-hidden="true" focusable="false"><rect width="16" height="100%" fill="url(#winter-frost-left)"/><svg x="100%" width="16" height="100%" overflow="visible"><rect x="-16" width="16" height="100%" fill="url(#winter-frost-right)"/></svg><svg y="100%" width="100%" height="20" overflow="visible"><rect width="100%" height="20" transform="translate(0 -20)" fill="url(#winter-frost-bottom)"/></svg><use href="#winter-frost-corner"/><use href="#winter-frost-corner" x="-100%" transform="scale(-1 1)" opacity=".65"/><use href="#winter-frost-corner" y="-100%" transform="scale(1 -1)" opacity=".8"/><use href="#winter-frost-corner" x="-100%" y="-100%" transform="scale(-1)" opacity=".5"/></svg>');
      header.insertAdjacentHTML('afterbegin', `<svg class="header-snow" data-panel="${index}" aria-hidden="true" focusable="false"><defs><path class="snow-shape" id="winter-snow-shape-${index}"/><clipPath id="winter-snow-body-${index}"><use href="#winter-snow-shape-${index}"/></clipPath></defs><g transform="translate(0 ${(index + 2.4) / .92}) scale(1 ${Math.max(.5, 1 - index / 20 - 2 / 18.4)})"><use href="#winter-snow-shape-${index}" fill="url(#winter-snow-shade)"/><path class="snow-surface" fill="#f7fbfe" clip-path="url(#winter-snow-body-${index})"/></g></svg>`);
      drawSnow(header);
      snowResize.observe(header);
    });
  }
  const visibility = () => { body.dataset.sceneryPaused = String(document.hidden); };
  visibility();
  document.addEventListener('visibilitychange', visibility);
  return {set(on) {
    body.dataset.motion = on ? 'on' : 'off';
    body.dataset.festive = String(on && festive);
    if (!on) {
      load++;
      delete body.dataset.background; delete body.dataset.backgroundState;
      sky?.replaceChildren();
      return;
    }
    if (body.dataset.background) return;
    body.dataset.background = town;
    body.dataset.backgroundState = 'loading';
    const request = ++load;
    Promise.all(towns[town].map(file => {
      const image = document.createElement('img');
      image.src = `/static/${file}`;
      return image.decode().then(() => image);
    })).then(images => {
      if (load !== request) return;
      if (town === 'happyville' && sky) {
        const sleigh = images[2];
        sleigh.className = 'holiday-sleigh'; sleigh.alt = '';
        const lane = document.createElement('div'); lane.className = 'holiday-sleigh-lane';
        lane.append(sleigh); sky.append(lane);
        const snow = document.createElement('div'); snow.className = 'holiday-snow';
        snow.setAttribute('aria-hidden', 'true');
        snow.insertAdjacentHTML('afterbegin', `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" focusable="false"><defs>
          <pattern id="winter-snow-crystals" width="512" height="320" patternUnits="userSpaceOnUse">
            <g fill="none" stroke="#e7f0ff" stroke-width="1.6" stroke-linecap="round">
              <path transform="translate(236 186) scale(.5)" d="M8 1V15M1.94 4.5L14.06 11.5M1.94 11.5L14.06 4.5"/>
              <path transform="translate(332 131) rotate(15 3.6 3.6) scale(.45)" d="M8 1V15M1.94 4.5L14.06 11.5M1.94 11.5L14.06 4.5"/>
            </g>
          </pattern></defs><rect width="100%" height="100%" fill="url(#winter-snow-crystals)"/></svg>`);
        sky.append(snow);
      }
      body.dataset.backgroundState = 'ready';
    }, () => {
      if (load === request) body.dataset.backgroundState = 'failed';
    });
  }};
})();
