// The brake of a movement by hand. INDIGO goes on moving the mount as long as nobody says that it is enough, and when a phone goes
// away with a finger on an arrow it sees that only after seconds: at full speed the telescope has made tens of degrees by then.
//
// So whoever moves the mount says, again and again, for how long it may still go: BRAKE.SECONDS. When that time is over and nobody
// has said it again, both axes are released, as if the finger had gone up; it goes on following the stars. 0: the movement is over.
//
// The time is counted by a thread of its own: it waits for nobody else in here.

#include <pthread.h>
#include <string.h>
#include <time.h>

#include <indigo/indigo_bus.h>
#include <indigo/indigo_driver.h>

#include "indigo_aux_brake.h"

#define DRIVER_VERSION 0x03000001
#define DEVICE "Brake"
#define MOUNT "Mount Agent"
#define LONGEST 2.0  // seconds

static indigo_property *brake;
static pthread_t thread;
static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t news;
static struct timespec until;  // CLOCK_MONOTONIC: the clock of the day is set by the phone
static bool on, over;

static indigo_client client = { .name = "Brake" };

static void release(void) {
	static const char *ra[] = { MOUNT_MOTION_WEST_ITEM_NAME, MOUNT_MOTION_EAST_ITEM_NAME }, *dec[] = { MOUNT_MOTION_NORTH_ITEM_NAME, MOUNT_MOTION_SOUTH_ITEM_NAME };
	static const bool none[] = { false, false };
	indigo_change_switch_property(&client, MOUNT, MOUNT_MOTION_RA_PROPERTY_NAME, 2, ra, none);
	indigo_change_switch_property(&client, MOUNT, MOUNT_MOTION_DEC_PROPERTY_NAME, 2, dec, none);
}

static void *count(void *unused) {
	pthread_mutex_lock(&mutex);
	while (!over) {
		if (!on) {
			pthread_cond_wait(&news, &mutex);
			continue;
		}
		struct timespec now;
		clock_gettime(CLOCK_MONOTONIC, &now);
		if (now.tv_sec < until.tv_sec || (now.tv_sec == until.tv_sec && now.tv_nsec < until.tv_nsec)) {
			pthread_cond_timedwait(&news, &mutex, &until);
			continue;
		}
		on = false;
		pthread_mutex_unlock(&mutex);
		INDIGO_LOG(indigo_log("%s: nobody holds the mount any more, it is released", DEVICE));
		release();
		pthread_mutex_lock(&mutex);
	}
	pthread_mutex_unlock(&mutex);
	return NULL;
}

static void hold(double seconds) {
	pthread_mutex_lock(&mutex);
	on = seconds > 0;
	clock_gettime(CLOCK_MONOTONIC, &until);
	long nanoseconds = until.tv_nsec + (long)((seconds - (int)seconds) * 1e9);
	until.tv_sec += (int)seconds + nanoseconds / 1000000000;
	until.tv_nsec = nanoseconds % 1000000000;
	pthread_cond_signal(&news);
	pthread_mutex_unlock(&mutex);
}

static indigo_result brake_enumerate(indigo_device *device, indigo_client *client, indigo_property *property) {
	if (indigo_property_match(brake, property)) indigo_define_property(device, brake, NULL);
	return INDIGO_OK;
}

static indigo_result brake_attach(indigo_device *device) {
	brake = indigo_init_number_property(NULL, DEVICE, "BRAKE", "Main", "The mount may move for", INDIGO_OK_STATE, INDIGO_RW_PERM, 1);
	if (brake == NULL) return INDIGO_FAILED;
	indigo_init_number_item(brake->items, "SECONDS", "Seconds from now (0: it is over)", 0, LONGEST, 0, 0);
	return brake_enumerate(device, NULL, NULL);
}

static indigo_result brake_change(indigo_device *device, indigo_client *client, indigo_property *property) {
	if (indigo_property_match(brake, property)) {
		indigo_property_copy_values(brake, property, false);
		hold(brake->items[0].number.value);
		indigo_update_property(device, brake, NULL);
	}
	return INDIGO_OK;
}

static indigo_result brake_detach(indigo_device *device) {
	indigo_delete_property(device, brake, NULL);
	indigo_release_property(brake);
	brake = NULL;
	return INDIGO_OK;
}

indigo_result indigo_aux_brake(indigo_driver_action action, indigo_driver_info *info) {
	static indigo_device device = INDIGO_DEVICE_INITIALIZER(DEVICE, brake_attach, brake_enumerate, brake_change, NULL, brake_detach);
	static indigo_driver_action last_action = INDIGO_DRIVER_SHUTDOWN;

	SET_DRIVER_INFO(info, "Brake of the movements by hand", __FUNCTION__, DRIVER_VERSION, false, last_action);
	if (action == last_action) return INDIGO_OK;
	switch (action) {
	case INDIGO_DRIVER_INIT: {
		pthread_condattr_t monotonic;
		pthread_condattr_init(&monotonic);
		pthread_condattr_setclock(&monotonic, CLOCK_MONOTONIC);
		pthread_cond_init(&news, &monotonic);
		pthread_condattr_destroy(&monotonic);
		on = over = false;
		if (pthread_create(&thread, NULL, count, NULL) != 0) return INDIGO_FAILED;
		last_action = action;
		indigo_attach_client(&client);
		return indigo_attach_device(&device);
	}
	case INDIGO_DRIVER_SHUTDOWN:
		last_action = action;
		indigo_detach_device(&device);
		pthread_mutex_lock(&mutex);
		over = true;
		pthread_cond_signal(&news);
		pthread_mutex_unlock(&mutex);
		pthread_join(thread, NULL);
		pthread_cond_destroy(&news);
		indigo_detach_client(&client);
		return INDIGO_OK;
	case INDIGO_DRIVER_INFO:
		break;
	}
	return INDIGO_OK;
}
