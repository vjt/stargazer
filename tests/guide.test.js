// The past of the graph, out of a guiding log as INDIGO writes it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { past } from '../app/guide.js';

const LOG = `
Guiding started at 2026-12-28 06:45:20.800
Camera: 'CCD Guider Simulator', Guider: 'CCD Guider Simulator (guider)'
Calibration: RA = 0.6357 px/s, Dec = -0.6210 px/s, Angle = 38.000 deg
"Timestamp","X Dif","Y Dif","RA Dif","Dec Dif","RA Dif("")","Dec Dif("")","RMSE RA","RMSE Dec","RMSE RA("")","RMSE Dec("")","RA Corr","Dec Corr","Dither"
"2026-12-28 06:45:23.409",-0.031,0.038,-0.048,-0.011,-0.581,-0.129,0.034,0.008,0.411,0.091,0.094,-0.015,0
"2026-12-28 06:45:24.692",0.002,-0.051,0.033,0.039,0.397,0.469,0.034,0.023,0.406,0.281,-0.064,0.054,0
"2026-12-28 06:45:26.070",-0.067,0.043,-0.079,0.007,-0.954,0.087,0.049,0.020,0.593,0.247,0.150,0.014,0
`;

test('the lines of the log become points, in arc seconds and in the time of this phone', () => {
  const now = 5000000;
  for (const zone of [0, 1, -5, 5.75]) {
    const sent = Date.parse('2026-12-28T06:45:30Z') - zone * 3600000;  // the machine's clock says 06:45:30 in its own zone, HTTP says it in UTC
    const points = past(LOG, sent, now);
    assert.deepEqual(points.map(p => [p.ra, p.dec]), [[-0.581, -0.129], [0.397, 0.469], [-0.954, 0.087]]);
    assert.ok(Math.abs(now - points.at(-1).when - 4000) < 1000, `zone ${zone}: the last line is ${now - points.at(-1).when} ms old`);
    assert.equal(points[2].when - points[0].when, 2661);
  }
  assert.deepEqual(past('', 0, now), []);
});
