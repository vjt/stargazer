// The brake: the last word about a mount that moves, inside INDIGO, where nothing that hangs or dies outside can take it away.
//
// It knows nothing of the sky. It knows three rules, and one order.
//   - By hand (MOUNT_MOTION_*): INDIGO goes on as long as nobody says that it is enough, and sees only after seconds that a phone is
//     gone. So whoever moves the mount says again and again for how long it may still go: BRAKE.SECONDS. When that time is over, both
//     axes are released, as if the finger had gone up.
//   - By itself (a goto, a park): somebody must look where it goes, and says it in the same way: WATCH.MOVES. When nobody does, STOP.
//   - After the stars: they sink. Who can work it out says in how many seconds the telescope is too low: WATCH.FOLLOWS. Then STOP, also
//     when he is no longer there.
//   - STOP, from the page through INDIGO, or past everything else as POST /stop: the mount stands still, no guiding, no pictures.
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

#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <time.h>

#include <indigo/indigo_bus.h>
#include <indigo/indigo_driver.h>
#include <indigo/indigo_server_tcp.h>

#include "indigo_aux_brake.h"

#define DRIVER_VERSION 0x03000004
#define DEVICE "Brake"
#define MOUNT "Mount Agent"
#define LONGEST 2.0           // seconds by hand
#define LONGEST_GOTO 5.0
#define DAY 86400.0
#define SECOND 1000000000LL   // in nanoseconds
#define ID_SIZE 64

static indigo_property *brake, *watch, *stop_, *stops, *knows;
static pthread_t thread;
static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;  // never held while INDIGO is called: INDIGO calls us with its own lock held
static pthread_cond_t news;
static bool over;

static int64_t held, watched, sinks;       // until when, CLOCK_MONOTONIC in nanoseconds; 0: nobody says so
static bool turns, runs, parks, homes, follows;  // what INDIGO says that the mount does: by hand, a process of the agent, by itself past the agent, after the stars
static bool goes, stars;                   // the same, as the mount itself says it: its place changes by an order, it follows
static bool let_go, unwatched, begins;     // something moves that nobody holds, that nobody looks at, or that had been stopped
static int count;                          // STOPs since INDIGO has started
static bool known = true;                  // somebody has given an order since the last one, and knew of it
static char last[ID_SIZE], why[ID_SIZE];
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

// Without the second one a mount that is stopped goes on after the stars.
static void stand(void) {
	indigo_change_switch_property_1(&client, MOUNT, AGENT_ABORT_PROCESS_PROPERTY_NAME, AGENT_ABORT_PROCESS_ITEM_NAME, true);
	indigo_change_switch_property_1(&client, MOUNT, MOUNT_TRACKING_PROPERTY_NAME, MOUNT_TRACKING_OFF_ITEM_NAME, true);
}

// The mount before all the rest.
static void halt(void) {
	stand();
	indigo_change_switch_property_1(&client, "Guider Agent", AGENT_ABORT_PROCESS_PROPERTY_NAME, AGENT_ABORT_PROCESS_ITEM_NAME, true);
	indigo_change_switch_property_1(&client, "Imager Agent", AGENT_ABORT_PROCESS_PROPERTY_NAME, AGENT_ABORT_PROCESS_ITEM_NAME, true);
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
		known = false;
		held = watched = sinks = 0;
		let_go = unwatched = begins = false;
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

static void *guard(void *unused) {
	pthread_mutex_lock(&mutex);
	while (!over) {
		int64_t t = now(), first = 0;
		if (held && t >= held) { held = 0; let_go = turns; }
		if (watched && t >= watched) { watched = 0; unwatched = runs || parks || homes; }
		bool low = sinks && t >= sinks;
		if (low) { sinks = 0; low = follows; }
		if (let_go || unwatched || begins || low || say) {
			bool hands = let_go, nobody = unwatched, again = begins, tell = say;
			let_go = unwatched = begins = say = false;
			if (tell) {
				indigo_set_text_item_value(stop_->items, last);
				indigo_set_text_item_value(stop_->items + 1, why);
				stops->items[0].number.value = count;
			}
			pthread_mutex_unlock(&mutex);
			if (hands) {
				INDIGO_LOG(indigo_log("%s: nobody holds the mount, it is released", DEVICE));
				release();
			}
			if (nobody || low) stop("", nobody ? "unwatched" : "sinks");
			else if (again) {
				INDIGO_LOG(indigo_log("%s: it moves after the STOP, and nobody has ordered it: once more", DEVICE));
				stand();
			}
			if (tell) {
				indigo_update_property(&device, stops, NULL);
				indigo_update_property(&device, stop_, NULL);
			}
			pthread_mutex_lock(&mutex);
			continue;
		}
		int64_t all[] = { held, watched, sinks };
		for (int i = 0; i < 3; i++) if (all[i] && (!first || all[i] < first)) first = all[i];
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

static void look(indigo_property *property, bool gone) {
	static bool ra, dec;
	if (strcmp(property->device, MOUNT)) return;
	bool busy = !gone && property->state == INDIGO_BUSY_STATE, all = gone && !*property->name;
	pthread_mutex_lock(&mutex);
	bool turned = turns, went = runs || parks || homes, followed = stars;
	if (all || !strcmp(property->name, MOUNT_MOTION_RA_PROPERTY_NAME)) ra = !gone && chosen(property, NULL);
	if (all || !strcmp(property->name, MOUNT_MOTION_DEC_PROPERTY_NAME)) dec = !gone && chosen(property, NULL);
	if (all || !strcmp(property->name, AGENT_START_PROCESS_PROPERTY_NAME)) runs = busy && (chosen(property, AGENT_MOUNT_START_SLEW_ITEM_NAME) || chosen(property, AGENT_MOUNT_START_PARK_ITEM_NAME) || chosen(property, AGENT_MOUNT_START_HOME_ITEM_NAME));
	if (all || !strcmp(property->name, MOUNT_PARK_PROPERTY_NAME)) parks = busy && chosen(property, MOUNT_PARK_PARKED_ITEM_NAME);
	if (all || !strcmp(property->name, MOUNT_HOME_PROPERTY_NAME)) homes = busy;
	if (all || !strcmp(property->name, MOUNT_TRACKING_PROPERTY_NAME)) follows = !gone && chosen(property, MOUNT_TRACKING_ON_ITEM_NAME);
	if (all || !strcmp(property->name, MOUNT_EQUATORIAL_COORDINATES_PROPERTY_NAME)) goes = busy;
	if (all || !strcmp(property->name, MOUNT_TRACKING_PROPERTY_NAME)) stars = follows && !busy;  // Alert: "following on" was refused, and it may follow all the same
	turns = ra || dec;
	// What the mount says by itself: the place, the time of the stars each second also when the place stays the same, the end of a parking
	// (while it parks it takes no "following off"). MOUNT_TRACKING is also the answer to our own order: only when it begins, or it goes round and round.
	static const char *looks[] = { MOUNT_EQUATORIAL_COORDINATES_PROPERTY_NAME, MOUNT_LST_TIME_PROPERTY_NAME, MOUNT_PARK_PROPERTY_NAME };
	for (int i = 0; i < 3; i++) if (!known && (goes || stars) && !strcmp(property->name, looks[i])) begins = true;
	if (!known && stars && !followed) begins = true;
	if (turns && !turned && !held) let_go = true;
	if ((runs || parks || homes) && !went && !watched) unwatched = true;
	if (let_go || unwatched || begins) pthread_cond_signal(&news);
	pthread_mutex_unlock(&mutex);
}

static indigo_result client_said(indigo_client *client, indigo_device *device, indigo_property *property, const char *message) {
	look(property, false);
	return INDIGO_OK;
}

static indigo_result client_gone(indigo_client *client, indigo_device *device, indigo_property *property, const char *message) {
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
	watch = number("WATCH", "Somebody looks where it goes", INDIGO_RW_PERM, 3);
	stops = number("STOPS", "STOPs until now", INDIGO_RO_PERM, 1);
	knows = number("KNOWS", "Before an order", INDIGO_RW_PERM, 1);
	stop_ = indigo_init_text_property(NULL, DEVICE, "STOP", "Main", "STOP", INDIGO_OK_STATE, INDIGO_RW_PERM, 2);
	if (!brake || !watch || !stops || !knows || !stop_) return INDIGO_FAILED;
	indigo_init_number_item(brake->items, "SECONDS", "Seconds from now (0: it is over)", 0, LONGEST, 0, 0);
	KNOWN(brake->items + 1);
	indigo_init_number_item(watch->items, "MOVES", "By itself: seconds from now", 0, LONGEST_GOTO, 0, 0);
	indigo_init_number_item(watch->items + 1, "FOLLOWS", "After the stars: seconds from now (0: nobody knows)", 0, DAY, 0, 0);
	KNOWN(watch->items + 2);
	KNOWN(knows->items);
	indigo_init_number_item(stops->items, "COUNT", "Since INDIGO has started", 0, 1e9, 0, count);
	indigo_init_text_item(stop_->items, "ID", "Its name", "");
	indigo_init_text_item(stop_->items + 1, "WHY", "Why", "");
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
		// Only what is said counts: MOVES alone leaves FOLLOWS as it is. Nobody needs to hear of it, once a second.
		watch->items[0].number.value = watch->items[1].number.value = watch->items[2].number.value = -1;
		indigo_property_copy_values(watch, property, false);
		double seconds = watch->items[0].number.value, follow = watch->items[1].number.value;
		pthread_mutex_lock(&mutex);
		if (up_to_date(watch->items[2].number.value)) {
			if (seconds >= 0) watched = lasts(seconds);
			if (follow >= 0) sinks = lasts(follow);
			if (seconds == 0) unwatched = runs || parks || homes;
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
		for (int i = 0; i < property->count; i++) snprintf(!strcmp(property->items[i].name, "WHY") ? reason : id, ID_SIZE, "%s", property->items[i].text.value);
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
