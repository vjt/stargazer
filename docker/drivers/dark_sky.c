// Does the library take a hot point in a dark sky for a star? A picture of 8 bits as a guide camera gave it (docs/findings.md): more than half of the
// points are the same, the others differ by one or two, 200 are hot, each of them alone. One star is in it. INDIGO's own library finds 28.
#include <stdio.h>
#include <stdlib.h>
#include <indigo/indigo_bus.h>
#include <indigo/indigo_raw_utils.h>

#define WIDTH 1280
#define HEIGHT 960

int main(void) {
	static unsigned char sky[WIDTH * HEIGHT];
	static const int noise[] = { -1, -1, -1, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2 }, star[] = { 3, 30, 60, 30, 3 };
	indigo_star_detection stars[50];
	int found = 0;
	srandom(1);
	for (int i = 0; i < WIDTH * HEIGHT; i++) {
		sky[i] = 16 + noise[random() % 20];
	}
	for (int i = 0; i < 200; i++) {
		sky[random() % (WIDTH * HEIGHT)] = 20 + random() % 30;
	}
	for (int y = 0; y < 5; y++) {
		for (int x = 0; x < 5; x++) {
			sky[(400 + y) * WIDTH + 700 + x] = 16 + star[x] * star[y] / 60;
		}
	}
	// as the guider does when nobody has changed anything: radius 8, and not too near to the edges
	indigo_find_stars_precise_clipped(INDIGO_RAW_MONO8, sky, 8, WIDTH, HEIGHT, 50, 64, 48, WIDTH - 128, HEIGHT - 96, 0, 0, 0, 0, stars, &found);
	printf("dark sky: %d found, the first at %.0f, %.0f\n", found, found ? stars[0].x : 0, found ? stars[0].y : 0);
	return found != 1 || (int)(stars[0].x + 0.5) / 2 != 351 || (int)(stars[0].y + 0.5) / 2 != 201;
}
