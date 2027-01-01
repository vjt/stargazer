// The page's side of the sky: gives the canvas to the worker, passes the fingers on.
// Returns a function that says something to the sky (the messages are in sky-worker.js),
// or null when this browser cannot draw in a worker: the app works without a sky too.
export function openSky(canvas, words, hear) {
  if (!canvas.transferControlToOffscreen) return null;
  let worker;
  const say = message => worker.postMessage(message);
  const size = () => {
    const { width, height } = canvas.getBoundingClientRect();
    return { width, height, dpr: Math.min(devicePixelRatio, 2) };  // a third dot per point costs double and shows nothing
  };
  const resized = new ResizeObserver(() => say({ size: size() }));
  const touch = state => e => {
    const { left, top } = canvas.getBoundingClientRect();
    say({ touch: [e.pointerId, state, e.clientX - left, e.clientY - top] });
  };

  function start() {
    worker = new Worker('sky-worker.js');
    worker.onmessage = ({ data }) => data.lost ? whenSeen(again) : hear(data);
    worker.onerror = e => hear({ failed: e.message || 'worker' });
    const off = canvas.transferControlToOffscreen(), first = size();
    off.width = first.width * first.dpr;
    off.height = first.height * first.dpr;
    worker.postMessage({ start: { canvas: off, words, ...first } }, [off]);
    resized.observe(canvas);
    canvas.onpointerdown = e => { canvas.setPointerCapture(e.pointerId); touch(1)(e); };
    canvas.onpointermove = e => { if (e.buttons) touch(-1)(e); };
    canvas.onpointerup = canvas.onpointercancel = touch(0);
    canvas.addEventListener('wheel', e => { e.preventDefault(); say({ zoom: [2 ** (-e.deltaY / 300), e.offsetX, e.offsetY] }); }, { passive: false });
  }

  // The browser took the graphics away, as a phone does to an app in the background, and with them all that the engine had drawn
  // and loaded there. The engine cannot begin again in the same place, and a canvas is given away only once: both are made new.
  function again() {
    worker.terminate();
    resized.disconnect();
    const old = canvas;
    old.replaceWith(canvas = old.cloneNode());
    start();
    hear({ again: true });
  }

  start();
  return say;
}

// While nobody looks, the graphics would be taken away again, or not given at all.
function whenSeen(act) {
  if (!document.hidden) act();
  else document.addEventListener('visibilitychange', () => whenSeen(act), { once: true });
}
