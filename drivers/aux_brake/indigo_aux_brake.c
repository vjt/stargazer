// The brake: the last word about a mount that moves, inside INDIGO, where nothing that hangs or dies outside can take it away.
//
// It knows nothing of the sky. It knows two times that run out, and one order.
//   - Somebody watches: the keeper (keeper/) looks where the mount is, and says for how many seconds from now it may go on: WATCH.SECONDS.
//     Without that nothing begins, neither by hand, nor by itself, nor after the stars. When the time is over while something moves or
//     follows, the keeper is dead or hangs, and nobody knows where the mount goes: STOP.
//   - Somebody holds: by hand (MOUNT_MOTION_*) INDIGO goes on as long as nobody says that it is enough, and sees only after seconds that a
//     phone is gone. So whoever has a finger on an arrow says it again and again: BRAKE.SECONDS. When that time is over, both axes are
//     released, as if the finger had gone up.
//   - STOP, from the page through INDIGO, or past everything else as POST /stop: the mount stands still, no guiding, no pictures.
//
// A mount that begins to follow the stars by itself, when it is switched on or out of the park, was asked by nobody: it is told to stand,
// and no more than that. Pictures of a mount that stands still (darks) go on without anybody who watches.
//
// After a STOP nothing may begin to move, or to follow, until somebody gives an order who knows of it: else it is stopped again. One abort is
// not enough. INDIGO's agent says that it works, and tells the mount only then: an abort between the two ends the work of the agent, and the
// mount goes all the way. And an order for a property that is still busy with the last one is dropped without a word, also an abort. So each
// time that the mount says where it is and still goes or follows, it is stopped once more.
//
// The time is counted by a thread of its own, which waits for nobody else in here, on a clock that does not jump: the clock of the day
// is set by the phone.
//
// STOP comes on two ways, so one of them may come late. Each STOP has a name (ID), the same on both. The second one does nothing when
// somebody who knew of the first has given an order since: STOPS.COUNT says how many there were, and whoever gives an order says before it
// how many he knows of (KNOWS.STOPS). BRAKE and WATCH say it too: from before the last STOP they let nothing move.
//
// Two things for the time when INDIGO itself is dead or hangs, because then nobody in here can stop anything. systemd is told that INDIGO
// lives only after the bus has answered; and the serial line of the mount is written down, for the program that stops it then
// (packaging/files/usr/lib/stargazer/stand).

#include <pthread.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#include <indigo/indigo_bus.h>
#include <indigo/indigo_driver.h>
#include <indigo/indigo_server_tcp.h>

#include "indigo_aux_brake.h"

#define DRIVER_VERSION 0x03000005
#define DEVICE "Brake"
#define MOUNT "Mount Agent"
#define SERIAL "Mount LX200"  // the one driver of a mount whose line we know how to use
#define LONGEST 2.0           // seconds that a finger may ask for
#define LONGEST_WATCH 60.0
#define SECOND 1000000000LL   // in nanoseconds
#define ID_SIZE 64

static indigo_property *brake, *watch, *stop_, *stops, *knows;
static pthread_t thread;
static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;  // never held while INDIGO is called: INDIGO calls us with its own lock held
static pthread_cond_t news;
static bool over;

static int64_t held, watched;               // until when, CLOCK_MONOTONIC in nanoseconds; 0: nobody says so
// What INDIGO says that the mount does: by hand; a process of the agent, to a place or to the park; past the agent, to the park or home.
static bool turns, slews, returns, parks, homes, parked;
static bool goes, follows;                  // the same, as the mount itself says it: its place changes by an order, it follows the stars
static bool guides, exposes;                // the other two agents
static bool let_go, unwatched, idles, begins;  // something moves that nobody holds, that nobody watches; it follows and nobody asked; it had been stopped
static int count;                          // STOPs since INDIGO has started
static bool known = true;                  // somebody has given an order since the last one, and knew of it
static char last[ID_SIZE], why[ID_SIZE];
// What a STOP can end, in bits, and what was ended since somebody last watched: whoever comes back wants to know all of it, not only the last STOP.
static const char *const WORKS[] = { "go", "park", "hand", "follow", "guide", "pictures" };
static unsigned ended;
static bool seen;                          // somebody has watched since the last STOP
static bool say;                           // the last STOP is not told yet
static char done[32][ID_SIZE];             // the names of the last ones. A name that is forgotten stops the mount once more
static int next;

static indigo_client client;
static indigo_device device;

static int64_t now(void) {
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * SECOND + t.tv_nsec;
}

static void release(void) {
	static const char *ra[] = { MOUNT_MOTION_WEST_ITEM_NAME, MOUNT_MOTION_EAST_ITEM_NAME }, *dec[] = { MOUNT_MOTION_NORTH_ITEM_NAME, MOUNT_MOTION_SOUTH_ITEM_NAME };
	static const bool none[] = { false, false };
	indigo_change_switch_property(&client, MOUNT, MOUNT_MOTION_RA_PROPERTY_NAME, 2, ra, none);
	indigo_change_switch_property(&client, MOUNT, MOUNT_MOTION_DEC_PROPERTY_NAME, 2, dec, none);
}

static void leave_stars(void) {
	indigo_change_switch_property_1(&client, MOUNT, MOUNT_TRACKING_PROPERTY_NAME, MOUNT_TRACKING_OFF_ITEM_NAME, true);
}

// Without the second one a mount that is stopped goes on after the stars.
static void stand(void) {
	indigo_change_switch_property_1(&client, MOUNT, AGENT_ABORT_PROCESS_PROPERTY_NAME, AGENT_ABORT_PROCESS_ITEM_NAME, true);
	leave_stars();
}

// The mount before all the rest.
static void halt(void) {
	stand();
	indigo_change_switch_property_1(&client, "Guider Agent", AGENT_ABORT_PROCESS_PROPERTY_NAME, AGENT_ABORT_PROCESS_ITEM_NAME, true);
	indigo_change_switch_property_1(&client, "Imager Agent", AGENT_ABORT_PROCESS_PROPERTY_NAME, AGENT_ABORT_PROCESS_ITEM_NAME, true);
}

// By itself, or after the stars. A mount that is parked may say that it follows.
static bool alone(void) {
	return slews || returns || parks || homes || (follows && !parked);
}

// Says how many STOPs there were.
static int stop(const char *id, const char *reason) {
	pthread_mutex_lock(&mutex);
	bool again = false;
	for (int i = 0; *id && i < 32; i++) again = again || !strcmp(done[i], id);
	if (!again) {
		count++;
		if (*id) strcpy(done[next++ % 32], id);
	}
	bool late = again && known;
	if (!late) {
		if (seen) ended = 0;
		seen = false;
		ended |= (slews || homes) | (returns || parks) << 1 | turns << 2 | (follows && !parked) << 3 | guides << 4 | exposes << 5;
		known = false;
		held = watched = 0;
		let_go = unwatched = idles = begins = false;
	}
	pthread_mutex_unlock(&mutex);
	if (!late) halt();
	INDIGO_LOG(indigo_log("%s: STOP '%s' (%s)%s", DEVICE, id, reason, late ? ", late: there was an order since" : ""));
	pthread_mutex_lock(&mutex);
	int all = count;
	if (!late) {
		strcpy(last, id);
		strcpy(why, reason);
	}
	say = true;  // also a late one: who gave it waits for an answer
	pthread_cond_signal(&news);
	pthread_mutex_unlock(&mutex);
	return all;
}

// What systemd waits for (Type=notify, WatchdogSec): sd_notify(3), which is some words on a socket.
static void say_alive(void) {
	const char *path = getenv("NOTIFY_SOCKET");
	struct sockaddr_un to = { .sun_family = AF_UNIX };
	if (!path || strlen(path) >= sizeof(to.sun_path)) return;
	strcpy(to.sun_path, path);
	if (*path == '@') *to.sun_path = 0;
	int s = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
	if (s < 0) return;
	if (sendto(s, "READY=1\nWATCHDOG=1", 18, MSG_NOSIGNAL, (struct sockaddr *)&to, offsetof(struct sockaddr_un, sun_path) + strlen(path)) < 0) INDIGO_ERROR(indigo_error("%s: systemd does not hear that INDIGO lives", DEVICE));
	close(s);
}

static void *guard(void *unused) {
	const char *patience = getenv("WATCHDOG_USEC");
	int64_t beat = patience ? atoll(patience) * 1000 / 3 : 0, next_beat = beat ? now() : 0;
	pthread_mutex_lock(&mutex);
	while (!over) {
		int64_t t = now(), first = next_beat;
		if (held && t >= held) { held = 0; let_go = let_go || turns; }
		if (watched && t >= watched) { watched = 0; unwatched = unwatched || turns || alone(); }
		if (beat && t >= next_beat) {
			next_beat = t + beat;
			pthread_mutex_unlock(&mutex);
			indigo_change_number_property_1(&client, DEVICE, "KNOWS", "STOPS", -1);  // the way of every order. It says nothing, and is back when the bus has carried it
			say_alive();
			pthread_mutex_lock(&mutex);
			continue;
		}
		if (let_go || unwatched || idles || begins || say) {
			bool hands = let_go, nobody = unwatched, stray = idles, again = begins, tell = say;
			let_go = unwatched = idles = begins = say = false;
			if (tell) {
				indigo_set_text_item_value(stop_->items, last);
				indigo_set_text_item_value(stop_->items + 1, why);
				char what[ID_SIZE] = "";
				for (int i = 0; i < 6; i++) if (ended & 1u << i) strcat(strcat(what, *what ? " " : ""), WORKS[i]);
				indigo_set_text_item_value(stop_->items + 2, what);
				stops->items[0].number.value = count;
			}
			pthread_mutex_unlock(&mutex);
			if (nobody) stop("", "unwatched");
			else if (again) {
				INDIGO_LOG(indigo_log("%s: it moves after the STOP, and nobody has ordered it: once more", DEVICE));
				stand();
			} else {
				if (hands) {
					INDIGO_LOG(indigo_log("%s: nobody holds the mount, it is released", DEVICE));
					release();
				}
				if (stray) {
					INDIGO_LOG(indigo_log("%s: it follows the stars, and nobody has asked for it", DEVICE));
					leave_stars();
				}
			}
			if (tell) {
				indigo_update_property(&device, stops, NULL);
				indigo_update_property(&device, stop_, NULL);
			}
			pthread_mutex_lock(&mutex);
			continue;
		}
		if (held && (!first || held < first)) first = held;
		if (watched && (!first || watched < first)) first = watched;
		struct timespec until = { first / SECOND, first % SECOND };
		if (first) pthread_cond_timedwait(&news, &mutex, &until);
		else pthread_cond_wait(&news, &mutex);
	}
	pthread_mutex_unlock(&mutex);
	return NULL;
}

// For so many seconds from now; 0 or less: no longer.
static int64_t lasts(double seconds) {
	return seconds > 0 ? now() + (int64_t)(seconds * SECOND) : 0;
}

// Whoever says how many STOPs he knows of (a program that does not, says nothing about it: -1).
static bool up_to_date(double stops) {
	return stops < 0 || stops == count;
}

// What INDIGO says of the mount.
static bool chosen(indigo_property *property, const char *item) {
	for (int i = 0; i < property->count; i++) if ((item == NULL || !strcmp(property->items[i].name, item)) && property->items[i].sw.value) return true;
	return false;
}

static bool is(indigo_property *property, const char *name) {
	return !strcmp(property->name, name);
}

// The line on which the mount hears, for the time when INDIGO is gone: the port, its speed, the kind of mount. It stays when the mount is
// disconnected: that is also how INDIGO ends.
static void line(indigo_property *property) {
	static char port[INDIGO_VALUE_SIZE], speed[INDIGO_VALUE_SIZE] = "9600";
	static bool connected, stargo;
	const char *folder = getenv("RUNTIME_DIRECTORY");
	if (!folder) return;
	if (is(property, CONNECTION_PROPERTY_NAME)) connected = property->state == INDIGO_OK_STATE && chosen(property, CONNECTION_CONNECTED_ITEM_NAME);
	else if (is(property, "X_MOUNT_TYPE")) stargo = chosen(property, "STARGO");
	else if (is(property, DEVICE_PORT_PROPERTY_NAME)) snprintf(port, sizeof(port), "%s", property->items->text.value);
	else if (is(property, DEVICE_BAUDRATE_PROPERTY_NAME)) snprintf(speed, sizeof(speed), "%s", property->items->text.value);
	else return;
	if (!connected) return;
	char path[PATH_MAX];
	snprintf(path, sizeof(path), "%s/line", folder);
	FILE *file = fopen(path, "w");
	if (!file || fprintf(file, "%s %d %s\n", port + (strncmp(port, "auto://", 7) ? 0 : 7), atoi(speed), stargo ? "STARGO" : "LX200") < 0) INDIGO_ERROR(indigo_error("%s: the line of the mount cannot be written down", DEVICE));
	if (file) fclose(file);
}

static void look(indigo_property *property, bool gone) {
	static bool ra, dec;
	bool busy = !gone && property->state == INDIGO_BUSY_STATE, all = gone && !*property->name, start = all || is(property, AGENT_START_PROCESS_PROPERTY_NAME);
	if (!strcmp(property->device, SERIAL) && !gone) line(property);
	// Whenever the mount starts, its agent has the other two forget their star: Busy for some milliseconds, and no work.
	bool works = busy && !chosen(property, "CLEAR_SELECTION");
	pthread_mutex_lock(&mutex);
	if (start && !strcmp(property->device, "Guider Agent")) guides = works;
	if (start && !strcmp(property->device, "Imager Agent")) exposes = works;
	if (!strcmp(property->device, MOUNT)) {
		bool turned = turns, followed = follows;
		if (all || is(property, MOUNT_MOTION_RA_PROPERTY_NAME)) ra = !gone && chosen(property, NULL);
		if (all || is(property, MOUNT_MOTION_DEC_PROPERTY_NAME)) dec = !gone && chosen(property, NULL);
		if (start) slews = busy && (chosen(property, AGENT_MOUNT_START_SLEW_ITEM_NAME) || chosen(property, AGENT_MOUNT_START_HOME_ITEM_NAME));
		if (start) returns = busy && chosen(property, AGENT_MOUNT_START_PARK_ITEM_NAME);
		if (all || is(property, MOUNT_PARK_PROPERTY_NAME)) {
			parked = !gone && chosen(property, MOUNT_PARK_PARKED_ITEM_NAME);
			parks = busy && parked;
		}
		if (all || is(property, MOUNT_HOME_PROPERTY_NAME)) homes = busy;
		if (all || is(property, MOUNT_EQUATORIAL_COORDINATES_PROPERTY_NAME)) goes = busy;
		if (all || is(property, MOUNT_TRACKING_PROPERTY_NAME)) follows = !busy && !gone && chosen(property, MOUNT_TRACKING_ON_ITEM_NAME);  // Alert: "following on" was refused, and it may follow all the same
		turns = ra || dec;
		// What the mount says by itself: the place, the time of the stars each second also when the place stays the same, the end of a parking
		// (while it parks it takes no "following off"). At each of them an order that was dropped is given again: only at these, and when it begins.
		// The rest is also the answer to our own orders, and it would go round and round.
		bool place = is(property, MOUNT_EQUATORIAL_COORDINATES_PROPERTY_NAME) || is(property, MOUNT_LST_TIME_PROPERTY_NAME) || is(property, MOUNT_PARK_PROPERTY_NAME);
		if (turns && !(held && watched) && (place || !turned)) let_go = true;
		if (known && !watched && (slews || returns || parks || homes)) unwatched = true;
		if (known && !watched && follows && !parked && (place || !followed)) idles = true;
		if (!known && ((place && (goes || follows)) || (follows && !followed))) begins = true;
		if (let_go || unwatched || idles || begins) pthread_cond_signal(&news);
	}
	pthread_mutex_unlock(&mutex);
}

// INDIGO can lose the last word about a property: when a driver changes it while the word before is still told to one client after the other,
// clear_previous_state() in indigo_bus.c takes the new state for told. Then the agent says Busy of a mount that stands still, for ever, and nobody lets
// it move (docs/findings.md). So once a second, with the time of the stars, what the mount is and what its agent says are compared, and what was lost
// is said again. INDIGO holds its lock while it calls this.
static void compare(indigo_device *device, indigo_property *property, bool gone) {
	static struct { const char *name; indigo_device *device; indigo_property *is; indigo_property_state said; } words[] = {
		{ MOUNT_EQUATORIAL_COORDINATES_PROPERTY_NAME }, { MOUNT_MOTION_RA_PROPERTY_NAME }, { MOUNT_MOTION_DEC_PROPERTY_NAME }, { MOUNT_PARK_PROPERTY_NAME }, { MOUNT_TRACKING_PROPERTY_NAME } };
	bool agent = !strcmp(property->device, MOUNT), tick = !gone && !agent && is(property, MOUNT_LST_TIME_PROPERTY_NAME);
	for (int i = 0; i < 5; i++) {
		if (tick && words[i].device == device && words[i].is->state != words[i].said) {
			words[i].is->do_update = true;
			indigo_update_property(device, words[i].is, NULL);
		} else if (gone && !*property->name) {
			if (words[i].device == device) words[i].device = NULL;
		} else if (is(property, words[i].name)) {
			if (agent) words[i].said = property->state;
			else {
				words[i].device = gone ? NULL : device;
				words[i].is = property;
			}
		}
	}
}

static indigo_result client_said(indigo_client *client, indigo_device *device, indigo_property *property, const char *message) {
	compare(device, property, false);
	look(property, false);
	return INDIGO_OK;
}

static indigo_result client_gone(indigo_client *client, indigo_device *device, indigo_property *property, const char *message) {
	compare(device, property, true);
	look(property, true);
	return INDIGO_OK;
}

static indigo_client client = { .name = "Brake", .define_property = client_said, .update_property = client_said, .delete_property = client_gone };

// POST /stop with the name in X-Stop. The answer is how many STOPs there were. GET says only that somebody would do it.
static bool post_stop(indigo_uni_handle *handle, char *method, char *path, char *params) {
	char line[1024], id[ID_SIZE] = "", answer[16] = "";
	bool post = !strcmp(method, "POST");
	if (post) {
		while (indigo_uni_read_line(handle, line, sizeof(line)) > 0) if (!strncasecmp(line, "X-Stop:", 7)) sscanf(line + 7, " %63s", id);
		sprintf(answer, "%d", stop(id, "order"));
	}
	indigo_uni_printf(handle, "HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s", (int)strlen(answer), answer);
	return false;
}

static indigo_property *number(const char *name, const char *label, indigo_property_perm perm, int count) {
	return indigo_init_number_property(NULL, DEVICE, name, "Main", label, INDIGO_OK_STATE, perm, count);
}

#define KNOWN(item) indigo_init_number_item(item, "STOPS", "STOPs that whoever says this knows of (-1: he does not say)", -1, 1e9, 0, -1)

static indigo_result brake_enumerate(indigo_device *device, indigo_client *client, indigo_property *property) {
	indigo_property *all[] = { brake, watch, stops, stop_, knows };
	for (int i = 0; i < 5; i++) if (indigo_property_match(all[i], property)) indigo_define_property(device, all[i], NULL);
	return INDIGO_OK;
}

static indigo_result brake_attach(indigo_device *device) {
	brake = number("BRAKE", "By hand the mount may move for", INDIGO_RW_PERM, 2);
	watch = number("WATCH", "Somebody watches it", INDIGO_RW_PERM, 2);
	stops = number("STOPS", "STOPs until now", INDIGO_RO_PERM, 1);
	knows = number("KNOWS", "Before an order", INDIGO_RW_PERM, 1);
	stop_ = indigo_init_text_property(NULL, DEVICE, "STOP", "Main", "STOP", INDIGO_OK_STATE, INDIGO_RW_PERM, 3);
	if (!brake || !watch || !stops || !knows || !stop_) return INDIGO_FAILED;
	indigo_init_number_item(brake->items, "SECONDS", "Seconds from now (0: it is over)", 0, LONGEST, 0, 0);
	KNOWN(brake->items + 1);
	indigo_init_number_item(watch->items, "SECONDS", "Seconds from now (0: nobody does)", 0, LONGEST_WATCH, 0, 0);
	KNOWN(watch->items + 1);
	KNOWN(knows->items);
	indigo_init_number_item(stops->items, "COUNT", "Since INDIGO has started", 0, 1e9, 0, count);
	indigo_init_text_item(stop_->items, "ID", "Its name", "");
	indigo_init_text_item(stop_->items + 1, "WHY", "Why", "");
	indigo_init_text_item(stop_->items + 2, "WHAT", "What was ended since somebody last watched", "");
	return brake_enumerate(device, NULL, NULL);
}

static indigo_result brake_change(indigo_device *device, indigo_client *client, indigo_property *property) {
	if (indigo_property_match(brake, property)) {
		brake->items[1].number.value = -1;
		indigo_property_copy_values(brake, property, false);
		pthread_mutex_lock(&mutex);
		held = up_to_date(brake->items[1].number.value) ? lasts(brake->items[0].number.value) : 0;
		if (turns && !held) let_go = true;
		pthread_cond_signal(&news);
		pthread_mutex_unlock(&mutex);
		indigo_update_property(device, brake, NULL);
	} else if (indigo_property_match(watch, property)) {
		// Nobody needs to hear of it, once a second.
		watch->items[1].number.value = -1;
		indigo_property_copy_values(watch, property, false);
		pthread_mutex_lock(&mutex);
		if (up_to_date(watch->items[1].number.value)) {
			watched = lasts(watch->items[0].number.value);
			seen = seen || watched;
			if (!watched && (turns || alone())) unwatched = true;
			pthread_cond_signal(&news);
		}
		pthread_mutex_unlock(&mutex);
	} else if (indigo_property_match(knows, property)) {
		indigo_property_copy_values(knows, property, false);
		pthread_mutex_lock(&mutex);
		if (knows->items[0].number.value == count) known = true;
		pthread_mutex_unlock(&mutex);
	} else if (indigo_property_match(stop_, property)) {
		char id[ID_SIZE] = "", reason[ID_SIZE] = "order";
		for (int i = 0; i < property->count; i++) if (strcmp(property->items[i].name, "WHAT")) snprintf(!strcmp(property->items[i].name, "WHY") ? reason : id, ID_SIZE, "%s", property->items[i].text.value);
		stop(id, reason);
	}
	return INDIGO_OK;
}

static indigo_result brake_detach(indigo_device *device) {
	indigo_property **all[] = { &brake, &watch, &stops, &stop_, &knows };
	for (int i = 0; i < 5; i++) {
		indigo_delete_property(device, *all[i], NULL);
		indigo_release_property(*all[i]);
		*all[i] = NULL;
	}
	return INDIGO_OK;
}

static indigo_device device = INDIGO_DEVICE_INITIALIZER(DEVICE, brake_attach, brake_enumerate, brake_change, NULL, brake_detach);

indigo_result indigo_aux_brake(indigo_driver_action action, indigo_driver_info *info) {
	static indigo_driver_action last_action = INDIGO_DRIVER_SHUTDOWN;

	SET_DRIVER_INFO(info, "Brake of the mount", __FUNCTION__, DRIVER_VERSION, false, last_action);
	if (action == last_action) return INDIGO_OK;
	switch (action) {
	case INDIGO_DRIVER_INIT: {
		pthread_condattr_t monotonic;
		pthread_condattr_init(&monotonic);
		pthread_condattr_setclock(&monotonic, CLOCK_MONOTONIC);
		pthread_cond_init(&news, &monotonic);
		pthread_condattr_destroy(&monotonic);
		over = false;
		indigo_result result = indigo_attach_device(&device);
		if (result != INDIGO_OK) return result;
		if (pthread_create(&thread, NULL, guard, NULL) != 0) return INDIGO_FAILED;
		last_action = action;
		indigo_attach_client(&client);
		indigo_enumerate_properties(&client, &INDIGO_ALL_PROPERTIES);
		indigo_server_add_handler("/stop", post_stop);
		return INDIGO_OK;
	}
	case INDIGO_DRIVER_SHUTDOWN:
		last_action = action;
		indigo_server_remove_resource("/stop");
		indigo_detach_client(&client);
		pthread_mutex_lock(&mutex);
		over = true;
		pthread_cond_signal(&news);
		pthread_mutex_unlock(&mutex);
		pthread_join(thread, NULL);
		pthread_cond_destroy(&news);
		indigo_detach_device(&device);
		return INDIGO_OK;
	case INDIGO_DRIVER_INFO:
		break;
	}
	return INDIGO_OK;
}
