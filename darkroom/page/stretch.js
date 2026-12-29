// The last step of the recipe, `mtf black middle 1` and `satu 1 1`, as Siril 1.4 calculates it (filters/mtf.c, filters/saturation.c): what one sees while a slider moves is what Siril then
// makes. The numbers of a picture come as codes, 16 bits for each colour (fits.py): the square of code / 65535. So the stretch is a table.
const VALUES = Float32Array.from({ length: 65536 }, (_, code) => (code / 65535) ** 2);

// levels: how many points of the green layer have each code. Returns the table, and the lightness above which colours are made stronger: median + sigma of the green layer after the stretch,
// without its black points.
export function stretch(levels, black, middle) {
  const table = new Float32Array(65536);
  let n = 0, sum = 0, squares = 0;
  for (let code = 0; code < 65536; code++) {
    const x = (VALUES[code] - black) / (1 - black);
    if (x <= 0) continue;
    const y = table[code] = (middle - 1) * x / ((2 * middle - 1) * x - middle);
    n += levels[code]; sum += levels[code] * y; squares += levels[code] * y * y;
  }
  return { table, edge: n ? table[half(levels, n, table)] + Math.sqrt(squares / n - (sum / n) ** 2) : 0 };
}

function half(levels, n, table) {
  let code = 0;
  for (let seen = 0; code < 65535; code++) if (table[code] && (seen += levels[code]) >= n / 2) break;
  return code;
}

// How bright the sky is, before the stretch: half of the points are darker.
export const sky = levels => VALUES[half(levels, levels.reduce((a, b) => a + b, 0), VALUES)];

// codes: red, green, blue of each point; pixels: red, green, blue, opaque.
export function paint(codes, pixels, { table, edge }) {
  for (let i = 0, o = 0; i < codes.length; i += 3, o += 4) {
    let r = table[codes[i]], g = table[codes[i + 1]], b = table[codes[i + 2]];
    const high = Math.max(r, g, b), low = Math.min(r, g, b), both = high + low;
    if (both > 2 * edge && high > low) {
      // Hue and lightness stay, the saturation of HSL doubles and ends at 1: each colour goes that much farther from the lightness.
      const light = both / 2, more = Math.min(2, (both <= 1 ? both : 2 - both) / (high - low));
      r = light + (r - light) * more; g = light + (g - light) * more; b = light + (b - light) * more;
    }
    pixels[o] = r * 255; pixels[o + 1] = g * 255; pixels[o + 2] = b * 255; pixels[o + 3] = 255;  // a clamped array rounds by itself
  }
}
