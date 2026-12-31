// Is a word heard that is written while the word before is still being told? Here the client writes it itself, in the middle of the telling:
// what a driver does once in some hundred times happens here each time. With INDIGO's own library none of the five is heard.
#include <stdio.h>
#include <indigo/indigo_bus.h>

static void text(indigo_property *p, int n) { indigo_set_text_item_value(p->items, n % 2 ? "odd" : "even"); }
static void number(indigo_property *p, int n) { p->items->number.value = n; }
static void sw(indigo_property *p, int n) { p->items->sw.value = n % 2; }
static void light(indigo_property *p, int n) { p->items->light.value = n % 2; }
static void state(indigo_property *p, int n) { p->state = n % 2; }

static void (*word)(indigo_property *, int);
static int next;
static bool heard;

static indigo_result told(indigo_client *client, indigo_device *device, indigo_property *p, const char *message) {
	heard = word == state || p->items->do_update;
	if (next) word(p, next);
	next = 0;
	return INDIGO_OK;
}

static int lost(const char *name, void (*kind)(indigo_property *, int), indigo_property *p) {
	static indigo_device device = INDIGO_DEVICE_INITIALIZER("Device", NULL, NULL, NULL, NULL, NULL);
	word = kind;
	word(p, 1);
	indigo_define_property(&device, p, NULL);
	word(p, 2);
	next = 3;
	indigo_update_property(&device, p, NULL);
	heard = false;
	indigo_update_property(&device, p, NULL);
	printf("%s: %s\n", name, heard ? "heard" : "LOST");
	return !heard;
}

int main(void) {
	static indigo_client client = { .name = "client", .version = INDIGO_VERSION_CURRENT, .update_property = told };
	indigo_start();
	indigo_attach_client(&client);
	return lost("text", text, indigo_init_text_property(NULL, "Device", "T", "", "", INDIGO_OK_STATE, INDIGO_RO_PERM, 1))
		+ lost("number", number, indigo_init_number_property(NULL, "Device", "N", "", "", INDIGO_OK_STATE, INDIGO_RO_PERM, 1))
		+ lost("switch", sw, indigo_init_switch_property(NULL, "Device", "S", "", "", INDIGO_OK_STATE, INDIGO_RO_PERM, INDIGO_ANY_OF_MANY_RULE, 1))
		+ lost("light", light, indigo_init_light_property(NULL, "Device", "L", "", "", INDIGO_OK_STATE, 1))
		+ lost("state", state, indigo_init_light_property(NULL, "Device", "P", "", "", INDIGO_OK_STATE, 1));
}
