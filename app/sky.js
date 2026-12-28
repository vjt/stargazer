// The page's side of the sky: gives the canvas to the worker, passes the fingers on.
// Returns a function that says something to the sky (the messages are in sky-worker.js),
// or null when this browser cannot draw in a worker: the app works without a sky too.
export function openSky(canvas, words, hear) {
  if (!canvas.transferControlToOffscreen) return null;
  const worker = new Worker('sky-worker.js');
  const size = () => {
    const { width, height } = canvas.getBoundingClientRect();
    return { width, height, dpr: Math.min(devicePixelRatio, 2) };  // a third dot per point costs double and shows nothing
  };
  const off = canvas.transferControlToOffscreen(), first = size();
  off.width = first.width * first.dpr;
  off.height = first.height * first.dpr;
  worker.postMessage({ start: { canvas: off, words, ...first } }, [off]);
  worker.onmessage = ({ data }) => hear(data);
  worker.onerror = e => hear({ failed: e.message || 'worker' });
  const say = message => worker.postMessage(message);

  new ResizeObserver(() => say({ size: size() })).observe(canvas);
  const touch = state => e => {
    const { left, top } = canvas.getBoundingClientRect();
    say({ touch: [e.pointerId, state, e.clientX - left, e.clientY - top] });
  };
  canvas.onpointerdown = e => { canvas.setPointerCapture(e.pointerId); touch(1)(e); };
  canvas.onpointermove = e => { if (e.buttons) touch(-1)(e); };
  canvas.onpointerup = canvas.onpointercancel = touch(0);
  canvas.addEventListener('wheel', e => { e.preventDefault(); say({ zoom: [2 ** (-e.deltaY / 300), e.offsetX, e.offsetY] }); }, { passive: false });
  return say;
}
