// The last step of the recipe, as `develop` calculates it (service/recipe.py): what one sees while a slider moves is what is then made. The numbers of a picture come as codes, 16 bits for
// each colour (fits.py): the square of code / 65535. So the stretch is a table.
const VALUES = Float32Array.from({ length: 65536 }, (_, code) => (code / 65535) ** 2);

// levels: how many points of the green layer have each code. Returns the table, and from where and how fast the colours grow stronger: the median and the square of sigma of the green layer
// after the stretch, without its black points.
export function stretch(levels, black, middle) {
  const table = new Float32Array(65536);
  let n = 0, sum = 0, squares = 0;
  for (let code = 0; code < 65536; code++) {
    const x = (VALUES[code] - black) / (1 - black);
    if (x <= 0) continue;
    const y = table[code] = (middle - 1) * x / ((2 * middle - 1) * x - middle);
    n += levels[code]; sum += levels[code] * y; squares += levels[code] * y * y;
  }
  return { table, dark: n ? table[half(levels, n, table)] : 0, spread: n ? squares / n - (sum / n) ** 2 : 1 };
}

function half(levels, n, table) {
  let code = 0;
  for (let seen = 0; code < 65535; code++) if (table[code] && (seen += levels[code]) >= n / 2) break;
  return code;
}

// How bright the sky is, before the stretch: half of the points are darker.
export const sky = levels => VALUES[half(levels, levels.reduce((a, b) => a + b, 0), VALUES)];

// codes: red, green, blue of each point; pixels: red, green, blue, opaque.
export function paint(codes, pixels, { table, dark, spread }) {
  for (let i = 0, o = 0; i < codes.length; i += 3, o += 4) {
    let r = table[codes[i]], g = table[codes[i + 1]], b = table[codes[i + 2]];
    const high = Math.max(r, g, b), low = Math.min(r, g, b), light = (high + low) / 2;
    if (light > dark && high > low) {
      // Hue and lightness stay, the saturation of HSL grows up to twice and ends at 1: each colour goes that much farther from the lightness.
      const over = (light - dark) ** 2, more = Math.min(1 + over / (over + spread), 2 * Math.min(light, 1 - light) / (high - low));
      r = light + (r - light) * more; g = light + (g - light) * more; b = light + (b - light) * more;
    }
    pixels[o] = r * 255; pixels[o + 1] = g * 255; pixels[o + 2] = b * 255; pixels[o + 3] = 255;  // a clamped array rounds by itself
  }
}
